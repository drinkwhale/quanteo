"""DailyJob / DailyJobScheduler 단위 테스트."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pandas as pd
import pytest

from core.store.db import StateStore
from core.strategy.plugins.bbc_sell import BbcSellSignal, SellAction
from screener.agents.analyst_agent import StockSummary
from screener.data.collectors.dart_client import FinancialStatement, YearlyFinancials
from screener.pipeline.screener import ScreenerConfig
from screener.scheduler.daily_job import DailyJob, DailyJobScheduler
from tests.screener.test_bbc_timing import sell_2_history


def _universe_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "ticker": ["005930"],
            "name": ["삼성전자"],
            "sector": ["반도체"],
            "market": ["KOSPI"],
            "close": [70000],
            "volume": [1_000_000],
            "trading_value": [70_000_000_000],
            "market_cap": [400_000_000_000_000],
            "per": [12.0],
            "pbr": [1.2],
        }
    )


def _full_universe(df: pd.DataFrame | None = None) -> pd.DataFrame:
    """필터에서 빠지는 KOSDAQ 소형주를 더해, 두 시장이 모두 조회된 상태를 만든다."""
    small = _universe_df().assign(ticker="900000", market="KOSDAQ", market_cap=1)
    return pd.concat([_universe_df() if df is None else df, small], ignore_index=True)


def _statement(has_data: bool = True) -> FinancialStatement:
    year = YearlyFinancials(year=2025, revenue=100.0 if has_data else None)
    return FinancialStatement(corp_code="005930", years=[year])


def _make_job(**overrides) -> tuple[DailyJob, dict]:
    pykrx = AsyncMock()
    pykrx.fetch_universe = AsyncMock(return_value=_full_universe())
    pykrx.fetch_investor_trading = AsyncMock(
        return_value=pd.DataFrame(
            {"ticker": ["005930"], "foreign_net": [100], "institution_net": [100]}
        )
    )
    # 히스토리 없음(빈 DataFrame) → assess_buy_principle이 캔들 부족으로 None 반환
    pykrx.fetch_ohlcv_history = AsyncMock(return_value=pd.DataFrame())

    dart = AsyncMock()
    dart.fetch_financials = AsyncMock(return_value=_statement())
    dart.fetch_recent_disclosures = AsyncMock(return_value=[])

    analyst = AsyncMock()
    analyst.summarize_batch = AsyncMock(
        return_value={
            "005930": StockSummary(
                ticker="005930",
                name="삼성전자",
                one_line_thesis="테스트",
                protips=[],
                risk_flags=[],
                score_breakdown={},
            )
        }
    )

    notifier = AsyncMock()
    notifier.send_daily_report_with_summaries = AsyncMock()
    notifier.send_error_alert = AsyncMock()

    config = ScreenerConfig(
        min_market_cap=100, min_avg_trading_value_20d=0, exclude_administrative=False
    )

    mocks = {"pykrx": pykrx, "dart": dart, "analyst": analyst, "notifier": notifier}
    job = DailyJob(
        pykrx_client=pykrx,
        dart_client=dart,
        analyst_agent=analyst,
        notifier=notifier,
        screener_config=config,
        **overrides,
    )
    return job, mocks


SIGNAL_DAY = sell_2_history().index[-1].date().isoformat()


async def _run_with_history(job: DailyJob, mocks: dict, history: pd.DataFrame) -> dict:
    """000660은 주어진 일봉으로, 나머지는 신호 없는 일봉으로 실행하고 {종목: 매도 신호일}을 반환한다."""

    async def fetch(ticker, _date):
        return history if ticker == "000660" else sell_2_history().head(24)

    mocks["pykrx"].fetch_ohlcv_history = fetch
    await job.run(date="20260520")
    return {e.symbol: e.sell_signal_date for e in await job._store.get_watchlist()}


class TestDailyJobRun:
    @pytest.mark.asyncio
    async def test_full_pipeline_sends_report(self) -> None:
        job, mocks = _make_job()

        await job.run("20260721")

        mocks["notifier"].send_daily_report_with_summaries.assert_called_once()
        mocks["analyst"].summarize_batch.assert_called_once()

    @pytest.mark.asyncio
    async def test_batch_items_built_correctly_per_ticker(self) -> None:
        job, mocks = _make_job()

        await job.run("20260721")

        mocks["analyst"].summarize_batch.assert_called_once()
        batch_items = mocks["analyst"].summarize_batch.call_args.args[0]
        assert len(batch_items) == 1
        stock, disclosures, bbc_signal = batch_items[0]
        assert stock.ticker == "005930"
        assert stock.name == "삼성전자"
        assert disclosures == []  # dart.fetch_recent_disclosures가 [] 반환
        assert bbc_signal is None  # 히스토리 없음 → assess_buy_principle이 None 반환

    @pytest.mark.asyncio
    async def test_registers_top_tickers_to_watchlist(self) -> None:
        store = AsyncMock()
        job, mocks = _make_job(store=store)
        await job.run(date="20260520")

        store.upsert_watchlist.assert_awaited_once()
        kwargs = store.upsert_watchlist.call_args.kwargs
        assert kwargs["symbol"] == "005930"
        assert kwargs["name"] == "삼성전자"

    @pytest.mark.asyncio
    async def test_watchlist_snapshot_carries_bbc_principle_when_met(self, monkeypatch) -> None:
        from core.strategy.plugins.bbc_buy import BbcBuySignal, EntryTime

        signal = BbcBuySignal(principle=2, entry_time=EntryTime.AFTERNOON, reason="test")
        monkeypatch.setattr(
            "screener.scheduler.daily_job.assess_buy_principle", lambda _candles: signal
        )
        store = AsyncMock()
        job, _ = _make_job(store=store)
        await job.run(date="20260520")

        assert store.upsert_watchlist.call_args.kwargs["score_snapshot"]["bbc_principle"] == 2

    @pytest.mark.asyncio
    async def test_watchlist_snapshot_has_no_bbc_key_when_not_met(self) -> None:
        store = AsyncMock()
        job, _ = _make_job(store=store)
        await job.run(date="20260520")

        assert "bbc_principle" not in store.upsert_watchlist.call_args.kwargs["score_snapshot"]

    @pytest.mark.asyncio
    async def test_drops_stale_bbc_from_stocks_not_recommended_again(self) -> None:
        async with StateStore(":memory:") as store:
            await store.upsert_watchlist("000660", "SK하이닉스", {"growth": 3, "bbc_principle": 1})
            job, _ = _make_job(store=store)
            await job.run(date="20260520")
            entries = {e.symbol: e for e in await store.get_watchlist()}

        assert entries["000660"].score_snapshot == {"growth": 3}
        assert "005930" in entries

    @pytest.mark.asyncio
    async def test_sell_principle_2_removes_after_three_trading_days(self) -> None:
        async with StateStore(":memory:") as store:
            await store.upsert_watchlist("000660", "SK하이닉스", {})
            job, mocks = _make_job(store=store)

            assert (await _run_with_history(job, mocks, sell_2_history())) == {
                "000660": SIGNAL_DAY,
                "005930": None,
            }
            # 발생 후 다시 추천되어도 삭제 예정은 유지된다
            await store.upsert_watchlist("000660", "SK하이닉스", {})
            # 3거래일째가 되기 전에는 남아 있다 (사이의 주말은 세지 않는다)
            entries = await _run_with_history(job, mocks, sell_2_history(2))
            assert entries["000660"] == SIGNAL_DAY
            # 평일 공휴일로 일봉이 하루 빠지면 그만큼 늦춰진다
            holiday = sell_2_history(3)
            holiday = holiday.drop(holiday.index[25])
            assert "000660" in await _run_with_history(job, mocks, holiday)

            assert await _run_with_history(job, mocks, sell_2_history(3)) == {"005930": None}

    @pytest.mark.asyncio
    @pytest.mark.parametrize(("principle", "expected"), [(1, None), (2, SIGNAL_DAY)])
    async def test_only_principle_2_schedules_removal(
        self, monkeypatch, principle, expected
    ) -> None:
        signal = BbcSellSignal(principle=principle, action=SellAction.FULL_EXIT, reason="test")
        monkeypatch.setattr(
            "screener.scheduler.daily_job.assess_sell_principle", lambda _candles: signal
        )
        async with StateStore(":memory:") as store:
            await store.upsert_watchlist("000660", "SK하이닉스", {})
            job, mocks = _make_job(store=store)
            entries = await _run_with_history(job, mocks, sell_2_history())

        assert entries["000660"] == expected

    @pytest.mark.asyncio
    async def test_signal_on_missed_day_is_found_on_next_run(self) -> None:
        async with StateStore(":memory:") as store:
            await store.upsert_watchlist("000660", "SK하이닉스", {})
            job, mocks = _make_job(store=store)
            await _run_with_history(job, mocks, sell_2_history().head(24))
            # 신호가 난 25번째 거래일에는 실행하지 못했다
            entries = await _run_with_history(job, mocks, sell_2_history(1))

        assert entries["000660"] == SIGNAL_DAY

    @pytest.mark.asyncio
    async def test_signal_before_registration_is_ignored(self) -> None:
        async with StateStore(":memory:") as store:
            await store.upsert_watchlist("000660", "SK하이닉스", {})
            job, mocks = _make_job(store=store)
            entries = await _run_with_history(job, mocks, sell_2_history(1))

        assert entries["000660"] is None

    @pytest.mark.asyncio
    async def test_expires_even_when_recommendation_is_stopped(self, monkeypatch) -> None:
        monkeypatch.setattr(asyncio, "sleep", AsyncMock())
        async with StateStore(":memory:") as store:
            await store.upsert_watchlist("000660", "SK하이닉스", {})
            job, mocks = _make_job(store=store)
            await _run_with_history(job, mocks, sell_2_history())
            await store.delete_watchlist("005930")
            mocks["dart"].fetch_financials = AsyncMock(return_value=_statement(has_data=False))
            entries = await _run_with_history(job, mocks, sell_2_history(3))

        assert entries == {}
        assert "재무 데이터 누락" in mocks["notifier"].send_error_alert.call_args_list[-1].args[0]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("raises", [False, True])
    async def test_price_failure_is_reported_and_does_not_block_others(self, raises) -> None:
        async with StateStore(":memory:") as store:
            await store.upsert_watchlist("111111", "조회실패", {})
            await store.upsert_watchlist("000660", "SK하이닉스", {})
            job, mocks = _make_job(store=store)

            async def history(ticker, _date):
                if ticker == "111111":
                    if raises:
                        raise RuntimeError("KRX down")
                    return pd.DataFrame()  # 실제 PykrxClient의 조회 실패
                return sell_2_history()

            mocks["pykrx"].fetch_ohlcv_history = history
            await job.run(date="20260520")
            entries = {e.symbol: e.sell_signal_date for e in await store.get_watchlist()}

        assert entries["111111"] is None
        assert entries["000660"] == SIGNAL_DAY
        mocks["notifier"].send_error_alert.assert_awaited_once()
        assert "1종목: 조회실패" in mocks["notifier"].send_error_alert.call_args.args[0]
        mocks["notifier"].send_daily_report_with_summaries.assert_awaited_once()

    def test_rejects_expire_days_that_would_wipe_watchlist(self) -> None:
        with pytest.raises(ValueError):
            _make_job(watchlist_expire_days=0)

    @pytest.mark.asyncio
    async def test_prunes_watchlist_after_registration(self) -> None:
        from datetime import datetime, timedelta

        store = AsyncMock()
        store.prune_watchlist = AsyncMock(return_value=0)
        job, _ = _make_job(store=store, watchlist_expire_days=5)
        await job.run(date="20260520")

        cutoff = store.prune_watchlist.call_args.kwargs["older_than"]
        expected = datetime.now(tz=cutoff.tzinfo) - timedelta(days=5)
        assert abs((cutoff - expected).total_seconds()) < 60

    @pytest.mark.asyncio
    async def test_watchlist_uses_ranking_name_when_llm_summary_missing(self) -> None:
        store = AsyncMock()
        job, mocks = _make_job(store=store)
        mocks["analyst"].summarize_batch.return_value = {}
        await job.run(date="20260520")

        assert store.upsert_watchlist.call_args.kwargs["name"] == "삼성전자"

    @pytest.mark.asyncio
    async def test_runs_without_notifier(self) -> None:
        store = AsyncMock()
        job, _ = _make_job(store=store)
        job._notifier = None
        await job.run(date="20260520")

        store.upsert_watchlist.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_empty_universe_alerts_instead_of_silent_skip(self, monkeypatch) -> None:
        # fetch_universe는 내부적으로 최대 7영업일 폴백을 이미 시도한 뒤에도 비어
        # 있다면 실제 휴장일이 아니라 KRX 응답 실패(로그인 차단 등)일 가능성이 높다
        # — 조용히 스킵하면 리포트 누락이 사용자에게 전혀 알려지지 않으므로, 예외로
        # 올려 기존 재시도+알림 경로를 타도록 한다.
        monkeypatch.setattr(asyncio, "sleep", AsyncMock())
        job, mocks = _make_job()
        mocks["pykrx"].fetch_universe = AsyncMock(return_value=pd.DataFrame())

        await job.run("20260721")

        mocks["notifier"].send_daily_report_with_summaries.assert_not_called()
        mocks["notifier"].send_error_alert.assert_called_once()

    @pytest.mark.asyncio
    async def test_stops_and_alerts_when_one_market_missing(self, monkeypatch) -> None:
        monkeypatch.setattr(asyncio, "sleep", AsyncMock())
        store = AsyncMock()
        store.get_watchlist = AsyncMock(return_value=[])
        job, mocks = _make_job(store=store)
        mocks["pykrx"].fetch_universe = AsyncMock(return_value=_universe_df())

        await job.run("20260721")

        store.upsert_watchlist.assert_not_awaited()
        mocks["notifier"].send_daily_report_with_summaries.assert_not_called()
        mocks["notifier"].send_error_alert.assert_awaited_once()
        assert "KOSDAQ" in mocks["notifier"].send_error_alert.call_args.args[0]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(("missing", "stops"), [(3, False), (4, True)])
    async def test_stops_and_alerts_when_over_30pct_financials_missing(
        self, monkeypatch, missing: int, stops: bool
    ) -> None:
        monkeypatch.setattr(asyncio, "sleep", AsyncMock())
        store = AsyncMock()
        job, mocks = _make_job(store=store)
        tickers = [f"{i:06d}" for i in range(10)]
        universe = pd.concat([_universe_df()] * 10, ignore_index=True).assign(ticker=tickers)
        mocks["pykrx"].fetch_universe = AsyncMock(return_value=_full_universe(universe))

        async def financials(ticker):
            index = tickers.index(ticker)
            if index == 0:  # 응답 자체가 없는 경우. 나머지 결측은 항목이 모두 빈 경우다.
                return FinancialStatement(corp_code=ticker, years=[])
            return _statement(has_data=index >= missing)

        mocks["dart"].fetch_financials = financials
        await job.run("20260721")

        notifier = mocks["notifier"]
        if stops:
            store.upsert_watchlist.assert_not_awaited()
            notifier.send_daily_report_with_summaries.assert_not_awaited()
            assert "재무 데이터 누락 4/10" in notifier.send_error_alert.call_args.args[0]
        else:
            assert store.upsert_watchlist.await_count == 10
            notifier.send_error_alert.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_empty_after_filter_alerts_instead_of_silent_skip(self, monkeypatch) -> None:
        monkeypatch.setattr(asyncio, "sleep", AsyncMock())
        _, mocks = _make_job()
        job = DailyJob(
            pykrx_client=mocks["pykrx"],
            dart_client=mocks["dart"],
            analyst_agent=mocks["analyst"],
            notifier=mocks["notifier"],
            screener_config=ScreenerConfig(
                min_market_cap=10**20, min_avg_trading_value_20d=0, exclude_administrative=False
            ),
        )

        await job.run("20260721")

        mocks["notifier"].send_daily_report_with_summaries.assert_not_called()
        mocks["notifier"].send_error_alert.assert_called_once()

    @pytest.mark.asyncio
    async def test_retries_on_failure_then_alerts(self, monkeypatch) -> None:
        monkeypatch.setattr(asyncio, "sleep", AsyncMock())
        job, mocks = _make_job()
        mocks["pykrx"].fetch_universe = AsyncMock(side_effect=Exception("KRX down"))

        await job.run("20260721")

        assert mocks["pykrx"].fetch_universe.call_count == 3
        mocks["notifier"].send_error_alert.assert_called_once()
        alert_text = mocks["notifier"].send_error_alert.call_args.args[0]
        assert "파이프라인 실패" in alert_text

    @pytest.mark.asyncio
    async def test_recovers_after_transient_failure(self, monkeypatch) -> None:
        monkeypatch.setattr(asyncio, "sleep", AsyncMock())
        job, mocks = _make_job()

        call_count = 0

        async def flaky_fetch_universe(date):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise Exception("transient")
            return _full_universe()

        mocks["pykrx"].fetch_universe = flaky_fetch_universe

        await job.run("20260721")

        mocks["notifier"].send_error_alert.assert_not_called()
        mocks["notifier"].send_daily_report_with_summaries.assert_called_once()

    @pytest.mark.asyncio
    async def test_defaults_date_to_today_kst(self) -> None:
        job, mocks = _make_job()

        await job.run()

        # fetch_universe는 20일 평균 거래대금 계산에도 재사용되어 여러 번 호출된다 —
        # 첫 호출(메인 조회)이 today(YYYYMMDD) 포맷인지만 확인한다.
        first_call_date = mocks["pykrx"].fetch_universe.call_args_list[0].args[0]
        assert len(first_call_date) == 8
        assert first_call_date.isdigit()


class TestDailyJobScheduler:
    def test_registers_cron_job_with_kst_timezone(self) -> None:
        job, _ = _make_job()
        scheduler = DailyJobScheduler(job)

        jobs = scheduler.scheduler.get_jobs()
        assert len(jobs) == 1
        trigger = jobs[0].trigger
        assert str(trigger.timezone) == "Asia/Seoul"

    def test_cron_fields_match_1830_weekdays(self) -> None:
        job, _ = _make_job()
        scheduler = DailyJobScheduler(job)

        trigger = scheduler.scheduler.get_jobs()[0].trigger
        field_map = {f.name: str(f) for f in trigger.fields}
        assert field_map["hour"] == "18"
        assert field_map["minute"] == "30"
        assert field_map["day_of_week"] == "mon-fri"

    def test_misfire_and_coalesce_configured(self) -> None:
        job, _ = _make_job()
        scheduler = DailyJobScheduler(job)

        j = scheduler.scheduler.get_jobs()[0]
        assert j.misfire_grace_time == 300
        assert j.coalesce is True

    @pytest.mark.asyncio
    async def test_run_job_exception_does_not_propagate(self, monkeypatch) -> None:
        job, mocks = _make_job()
        job.run = AsyncMock(side_effect=Exception("boom"))
        scheduler = DailyJobScheduler(job)

        await scheduler._run_job()  # 예외가 전파되지 않아야 함 (스케줄러 중단 방지)
