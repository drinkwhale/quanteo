"""PykrxClient 단위 테스트."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from screener.data.collectors.parquet_cache import read_cache, write_cache
from screener.data.collectors.pykrx_client import PykrxClient, universe_gaps


def _ohlcv_df(tickers: list[str]) -> pd.DataFrame:
    # 실제 KRX 응답은 get_market_ohlcv에도 시가총액을 포함한다(실거래 조회로
    # 확인) — cap과 겹치는 이 컬럼을 mock에서 빼먹으면 병합 버그를 놓친다.
    return pd.DataFrame(
        {
            "종가": [10000] * len(tickers),
            "거래량": [1000] * len(tickers),
            "등락률": [1.0] * len(tickers),
            "시가총액": [50_000_000_000] * len(tickers),
        },
        index=pd.Index(tickers, name="티커"),
    )


def _cap_df(tickers: list[str]) -> pd.DataFrame:
    return pd.DataFrame(
        {"시가총액": [100_000_000_000] * len(tickers), "상장주식수": [10_000_000] * len(tickers)},
        index=pd.Index(tickers, name="티커"),
    )


def _fund_df(tickers: list[str]) -> pd.DataFrame:
    return pd.DataFrame(
        {"PER": [10.0] * len(tickers), "PBR": [1.0] * len(tickers), "DIV": [2.0] * len(tickers)},
        index=pd.Index(tickers, name="티커"),
    )


@pytest.mark.asyncio
async def test_fetch_universe_merges_ohlcv_cap_fundamental(tmp_path: Path) -> None:
    client = PykrxClient(cache_dir=tmp_path)

    def ohlcv_side_effect(date, market):
        return _ohlcv_df(["005930"]) if market == "KOSPI" else _ohlcv_df(["247540"])

    def cap_side_effect(date, market):
        return _cap_df(["005930"] if market == "KOSPI" else ["247540"])

    def fund_side_effect(date, market):
        return _fund_df(["005930"] if market == "KOSPI" else ["247540"])

    with (
        patch("pykrx.stock.get_market_ohlcv", side_effect=ohlcv_side_effect),
        patch("pykrx.stock.get_market_cap", side_effect=cap_side_effect),
        patch("pykrx.stock.get_market_fundamental", side_effect=fund_side_effect),
        patch("pykrx.stock.get_market_ticker_name", return_value="테스트종목"),
    ):
        df = await client.fetch_universe("20260721")

    assert set(df["ticker"]) == {"005930", "247540"}
    assert "market_cap" in df.columns
    assert "shares_outstanding" in df.columns
    assert "per" in df.columns
    assert set(df["market"]) == {"KOSPI", "KOSDAQ"}
    # ohlcv가 이미 시가총액을 갖고 있으면 그 값을 그대로 쓴다(cap과 겹쳐도
    # join이 죽지 않아야 하고, cap 쪽 값으로 덮어쓰지 않아야 함).
    assert (df["market_cap"] == 50_000_000_000).all()
    assert (df["shares_outstanding"] == 10_000_000).all()


@pytest.mark.asyncio
async def test_fetch_universe_maps_sector(tmp_path: Path) -> None:
    client = PykrxClient(cache_dir=tmp_path)

    def ohlcv_side_effect(date, market):
        return _ohlcv_df(["005930"]) if market == "KOSPI" else pd.DataFrame()

    sector_df = pd.DataFrame({"업종명": ["반도체"]}, index=pd.Index(["005930"], name="티커"))

    with (
        patch("pykrx.stock.get_market_ohlcv", side_effect=ohlcv_side_effect),
        patch("pykrx.stock.get_market_cap", return_value=_cap_df(["005930"])),
        patch("pykrx.stock.get_market_fundamental", return_value=_fund_df(["005930"])),
        patch("pykrx.stock.get_market_ticker_name", return_value="삼성전자"),
        patch(
            "pykrx.stock.get_market_sector_classifications",
            side_effect=lambda date, market: sector_df if market == "KOSPI" else pd.DataFrame(),
        ),
    ):
        df = await client.fetch_universe("20260721")

    assert df.iloc[0]["sector"] == "반도체"


@pytest.mark.asyncio
async def test_fetch_universe_sector_failure_falls_back_to_unknown(tmp_path: Path) -> None:
    client = PykrxClient(cache_dir=tmp_path)

    def ohlcv_side_effect(date, market):
        return _ohlcv_df(["005930"]) if market == "KOSPI" else pd.DataFrame()

    with (
        patch("pykrx.stock.get_market_ohlcv", side_effect=ohlcv_side_effect),
        patch("pykrx.stock.get_market_cap", return_value=_cap_df(["005930"])),
        patch("pykrx.stock.get_market_fundamental", return_value=_fund_df(["005930"])),
        patch("pykrx.stock.get_market_ticker_name", return_value="삼성전자"),
        patch(
            "pykrx.stock.get_market_sector_classifications",
            side_effect=Exception("network error"),
        ),
    ):
        df = await client.fetch_universe("20260721")

    assert df.iloc[0]["sector"] == "UNKNOWN"


@pytest.mark.asyncio
async def test_fetch_universe_falls_back_to_previous_business_day(tmp_path: Path) -> None:
    client = PykrxClient(cache_dir=tmp_path)
    call_dates: list[str] = []

    def ohlcv_side_effect(date, market):
        call_dates.append(date)
        if date == "20260721":
            return pd.DataFrame()
        return _ohlcv_df(["005930"]) if market == "KOSPI" else pd.DataFrame()

    with (
        patch("pykrx.stock.get_market_ohlcv", side_effect=ohlcv_side_effect),
        patch("pykrx.stock.get_market_cap", return_value=_cap_df(["005930"])),
        patch("pykrx.stock.get_market_fundamental", return_value=_fund_df(["005930"])),
        patch("pykrx.stock.get_market_ticker_name", return_value="테스트종목"),
    ):
        df = await client.fetch_universe("20260721")

    assert "20260720" in call_dates
    assert not df.empty


@pytest.mark.asyncio
async def test_fetch_universe_cache_hit_skips_pykrx_call(tmp_path: Path) -> None:
    client = PykrxClient(cache_dir=tmp_path)
    cache_path = tmp_path / "20260721_ohlcv.parquet"
    tmp_path.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(
        {
            "ticker": ["005930", "247540"],
            "market": ["KOSPI", "KOSDAQ"],
            "market_cap": [1.0, 1.0],
            "per": [10.0, 10.0],
        }
    ).to_parquet(cache_path)

    with patch("pykrx.stock.get_market_ohlcv") as mock_ohlcv:
        df = await client.fetch_universe("20260721")

    mock_ohlcv.assert_not_called()
    assert df["ticker"].tolist() == ["005930", "247540"]


@pytest.mark.asyncio
async def test_fetch_investor_trading_merges_foreign_and_institution(tmp_path: Path) -> None:
    client = PykrxClient(cache_dir=tmp_path)

    def net_purchases_side_effect(fromdate, todate, market, investor):
        col = "순매수거래대금"
        ticker = "005930" if market == "KOSPI" else "247540"
        value = 1000 if investor == "외국인" else 2000
        return pd.DataFrame({col: [value]}, index=pd.Index([ticker], name="티커"))

    with patch(
        "pykrx.stock.get_market_net_purchases_of_equities", side_effect=net_purchases_side_effect
    ):
        df = await client.fetch_investor_trading("20260721")

    kospi_row = df[df["ticker"] == "005930"].iloc[0]
    kosdaq_row = df[df["ticker"] == "247540"].iloc[0]
    assert kospi_row["foreign_net"] == 1000
    assert kospi_row["institution_net"] == 2000
    assert kosdaq_row["foreign_net"] == 1000


@pytest.mark.asyncio
async def test_fetch_investor_trading_sums_overlapping_ticker(tmp_path: Path) -> None:
    """비정상 상황(동일 티커가 KOSPI/KOSDAQ 양쪽에서 반환)에도 합산되어야 한다."""
    client = PykrxClient(cache_dir=tmp_path)

    def net_purchases_side_effect(fromdate, todate, market, investor):
        col = "순매수거래대금"
        if investor != "외국인":
            return pd.DataFrame({col: []}, index=pd.Index([], name="티커"))
        return pd.DataFrame({col: [1000]}, index=pd.Index(["005930"], name="티커"))

    with patch(
        "pykrx.stock.get_market_net_purchases_of_equities", side_effect=net_purchases_side_effect
    ):
        df = await client.fetch_investor_trading("20260721")

    row = df[df["ticker"] == "005930"].iloc[0]
    assert row["foreign_net"] == 2000  # KOSPI + KOSDAQ 양쪽에서 1000씩 합산


@pytest.mark.asyncio
async def test_fetch_short_balance(tmp_path: Path) -> None:
    client = PykrxClient(cache_dir=tmp_path)
    short_df = pd.DataFrame(
        {"공매도잔고": [1000], "비중": [0.5]}, index=pd.Index(["005930"], name="티커")
    )

    with patch("pykrx.stock.get_shorting_balance", return_value=short_df):
        df = await client.fetch_short_balance("20260721")

    assert df.iloc[0]["short_balance"] == 1000


def test_krx_credentials_set_env_when_both_provided(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("KRX_ID", raising=False)
    monkeypatch.delenv("KRX_PW", raising=False)

    PykrxClient(cache_dir=tmp_path, krx_id="user", krx_pw="pass")

    assert os.environ["KRX_ID"] == "user"
    assert os.environ["KRX_PW"] == "pass"


def test_krx_credentials_untouched_when_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("KRX_ID", raising=False)
    monkeypatch.delenv("KRX_PW", raising=False)

    PykrxClient(cache_dir=tmp_path)

    assert "KRX_ID" not in os.environ
    assert "KRX_PW" not in os.environ


@pytest.mark.asyncio
async def test_fetch_ohlcv_history_returns_and_caches(tmp_path: Path) -> None:
    client = PykrxClient(cache_dir=tmp_path)
    history_df = pd.DataFrame(
        {"시가": [100, 101], "고가": [102, 103], "저가": [99, 100], "종가": [101, 102], "거래량": [1000, 1100]},
        index=pd.date_range("2026-07-01", periods=2, freq="B"),
    )

    with patch("pykrx.stock.get_market_ohlcv", return_value=history_df) as mock_call:
        df = await client.fetch_ohlcv_history("005930", "20260721")
        assert len(df) == 2
        assert mock_call.call_count == 1

        # 캐시 히트 — 같은 (end_date, ticker)로 재호출 시 pykrx 재호출 없음
        df2 = await client.fetch_ohlcv_history("005930", "20260721")
        assert len(df2) == 2
        assert mock_call.call_count == 1


@pytest.mark.asyncio
async def test_fetch_ohlcv_history_cache_key_includes_lookback_days(tmp_path: Path) -> None:
    # 같은 (ticker, end_date)라도 lookback_days가 다르면 별도 캐시를 써야 한다
    # — 안 그러면 다른 기간의 캐시 결과를 잘못 반환하게 된다.
    client = PykrxClient(cache_dir=tmp_path)
    short_df = pd.DataFrame(
        {"시가": [100], "고가": [102], "저가": [99], "종가": [101], "거래량": [1000]},
        index=pd.date_range("2026-07-01", periods=1, freq="B"),
    )
    long_df = pd.DataFrame(
        {"시가": [100, 101], "고가": [102, 103], "저가": [99, 100], "종가": [101, 102], "거래량": [1000, 1100]},
        index=pd.date_range("2026-06-01", periods=2, freq="B"),
    )

    with patch(
        "pykrx.stock.get_market_ohlcv", side_effect=[short_df, long_df]
    ) as mock_call:
        df_short = await client.fetch_ohlcv_history("005930", "20260721", lookback_days=10)
        df_long = await client.fetch_ohlcv_history("005930", "20260721", lookback_days=40)

    assert len(df_short) == 1
    assert len(df_long) == 2
    assert mock_call.call_count == 2


@pytest.mark.asyncio
async def test_fetch_ohlcv_history_returns_empty_on_failure(tmp_path: Path) -> None:
    client = PykrxClient(cache_dir=tmp_path)

    with patch("pykrx.stock.get_market_ohlcv", side_effect=Exception("network error")):
        df = await client.fetch_ohlcv_history("005930", "20260721")

    assert df.empty


@pytest.mark.asyncio
async def test_partial_universe_is_not_cached(tmp_path: Path) -> None:
    client = PykrxClient(cache_dir=tmp_path)
    kosdaq_down = True

    def ohlcv(date, market):
        if market == "KOSPI":
            return _ohlcv_df(["005930"])
        if kosdaq_down:
            raise ConnectionError("KRX down")
        return _ohlcv_df(["247540"])

    def by_market(make):
        return lambda date, market: make(["005930"] if market == "KOSPI" else ["247540"])

    with (
        patch("pykrx.stock.get_market_ohlcv", side_effect=ohlcv),
        patch("pykrx.stock.get_market_cap", side_effect=by_market(_cap_df)),
        patch("pykrx.stock.get_market_fundamental", side_effect=by_market(_fund_df)),
        patch("pykrx.stock.get_market_ticker_name", return_value="테스트종목"),
        patch("pykrx.stock.get_market_sector_classifications", return_value=pd.DataFrame()),
    ):
        assert universe_gaps(await client.fetch_universe("20260721")) == ["KOSDAQ"]
        assert list(tmp_path.iterdir()) == []

        # 이전 버전이 저장한 불완전한 캐시가 있어도 다시 조회한다
        pd.DataFrame({"ticker": ["005930"], "market": ["KOSPI"]}).to_parquet(
            tmp_path / "20260721_ohlcv.parquet"
        )
        kosdaq_down = False
        assert universe_gaps(await client.fetch_universe("20260721")) == []
        assert [f.name for f in tmp_path.iterdir()] == ["20260721_ohlcv.parquet"]


def test_universe_gaps_reports_missing_indicator() -> None:
    df = pd.DataFrame(
        {"market": ["KOSPI", "KOSDAQ"], "market_cap": [1.0, 2.0], "per": [None, 10.0]}
    )
    assert universe_gaps(df) == ["KOSPI per"]
    assert universe_gaps(df.drop(columns="market_cap")) == [
        "KOSPI market_cap",
        "KOSPI per",
        "KOSDAQ market_cap",
    ]


@pytest.mark.asyncio
async def test_corrupt_cache_is_deleted_and_refetched(tmp_path: Path) -> None:
    client = PykrxClient(cache_dir=tmp_path)
    path = tmp_path / "20260721_005930_40d_hist.parquet"
    path.write_bytes(b"PAR1 truncated")
    history = pd.DataFrame({"종가": [100]}, index=pd.date_range("2026-07-21", periods=1))

    with patch("pykrx.stock.get_market_ohlcv", return_value=history):
        assert len(await client.fetch_ohlcv_history("005930", "20260721")) == 1

    assert len(pd.read_parquet(path)) == 1


def test_interrupted_write_keeps_previous_cache(tmp_path: Path) -> None:
    path = tmp_path / "a.parquet"
    write_cache(pd.DataFrame({"a": [1]}), path)

    def interrupted(self, target):
        Path(target).write_bytes(b"PAR1")
        raise OSError("disk full")

    with patch.object(pd.DataFrame, "to_parquet", interrupted), pytest.raises(OSError):
        write_cache(pd.DataFrame({"a": [2]}), path)

    assert read_cache(path)["a"].tolist() == [1]
