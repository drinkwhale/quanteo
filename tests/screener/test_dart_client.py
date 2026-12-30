"""DartClient 단위 테스트."""

from __future__ import annotations

import os
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from screener.data.collectors.dart_client import KST, DartClient

THIS_YEAR = datetime.now(tz=KST).year


def _finstate_df(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows)


def _account_row(name: str, amount: str) -> dict:
    return {"account_nm": name, "thstrm_amount": amount}


class TestFetchFinancials:
    @pytest.mark.asyncio
    async def test_parses_core_accounts(self, tmp_path: Path) -> None:
        client = DartClient(api_key="test-key", cache_dir=tmp_path)
        df = _finstate_df(
            [
                _account_row("매출액", "1,000,000"),
                _account_row("영업이익", "200,000"),
                _account_row("당기순이익", "150,000"),
                _account_row("부채총계", "500,000"),
                _account_row("자본총계", "800,000"),
                _account_row("유동자산", "300,000"),
                _account_row("유동부채", "100,000"),
                _account_row("영업활동현금흐름", "250,000"),
            ]
        )
        mock_dart = MagicMock()
        mock_dart.finstate_all.return_value = df

        with patch("screener.data.collectors.dart_client.OpenDartReader", return_value=mock_dart):
            stmt = await client.fetch_financials("00164779", years=1)

        assert len(stmt.years) == 1
        yf = stmt.years[0]
        assert yf.revenue == 1_000_000
        assert yf.operating_income == 200_000
        assert yf.net_income == 150_000
        assert yf.total_equity == 800_000
        assert yf.operating_cash_flow == 250_000

    @pytest.mark.asyncio
    async def test_missing_account_returns_none(self, tmp_path: Path) -> None:
        client = DartClient(api_key="test-key", cache_dir=tmp_path)
        df = _finstate_df([_account_row("매출액", "1,000,000")])
        mock_dart = MagicMock()
        mock_dart.finstate_all.return_value = df

        with patch("screener.data.collectors.dart_client.OpenDartReader", return_value=mock_dart):
            stmt = await client.fetch_financials("00164779", years=1)

        assert stmt.years[0].operating_income is None

    @pytest.mark.asyncio
    async def test_api_exception_returns_empty_years(self, tmp_path: Path) -> None:
        client = DartClient(api_key="test-key", cache_dir=tmp_path)

        with patch(
            "screener.data.collectors.dart_client.OpenDartReader",
            side_effect=Exception("auth failed"),
        ):
            stmt = await client.fetch_financials("00164779", years=3)

        assert stmt.years == []

    @pytest.mark.asyncio
    async def test_per_year_failure_is_isolated(self, tmp_path: Path) -> None:
        client = DartClient(api_key="test-key", cache_dir=tmp_path)
        mock_dart = MagicMock()
        mock_dart.finstate_all.side_effect = [
            Exception("temporary error"),
            _finstate_df([_account_row("매출액", "1,000,000")]),
        ]

        with patch("screener.data.collectors.dart_client.OpenDartReader", return_value=mock_dart):
            stmt = await client.fetch_financials("00164779", years=2)

        assert len(stmt.years) == 1

    @pytest.mark.asyncio
    async def test_cache_hit_skips_api_call(self, tmp_path: Path) -> None:
        client = DartClient(api_key="test-key", cache_dir=tmp_path)
        df = _finstate_df([_account_row("매출액", "1,000,000")])
        mock_dart = MagicMock()
        mock_dart.finstate_all.return_value = df

        with patch("screener.data.collectors.dart_client.OpenDartReader", return_value=mock_dart):
            await client.fetch_financials("00164779", years=1)
            await client.fetch_financials("00164779", years=1)

        assert mock_dart.finstate_all.call_count == 1  # 두 번째 호출은 캐시 사용


class TestFinancialsCache:
    """years=2 조회. available에 있는 연도만 응답하고, 나머지는 빈 응답이다."""

    @staticmethod
    async def _fetch(tmp_path: Path, available: dict[int, str]) -> tuple[dict, int]:
        def finstate_all(_code, year):
            amount = available.get(int(year))
            return _finstate_df([_account_row("매출액", amount)] if amount else [])

        mock_dart = MagicMock()
        mock_dart.finstate_all.side_effect = finstate_all
        client = DartClient(api_key="test-key", cache_dir=tmp_path)
        with patch("screener.data.collectors.dart_client.OpenDartReader", return_value=mock_dart):
            stmt = await client.fetch_financials("00164779", years=2)
        return {y.year: y.revenue for y in stmt.years}, mock_dart.finstate_all.call_count

    @staticmethod
    def _age(tmp_path: Path, days: int) -> None:
        (path,) = tmp_path.iterdir()
        old = time.time() - days * 86400
        os.utime(path, (old, old))

    @pytest.mark.asyncio
    async def test_incomplete_years_are_refetched_after_a_week(self, tmp_path: Path) -> None:
        last, prior = THIS_YEAR - 1, THIS_YEAR - 2
        assert await self._fetch(tmp_path, {prior: "10"}) == ({prior: 10}, 2)

        self._age(tmp_path, 6)
        assert await self._fetch(tmp_path, {last: "20", prior: "10"}) == ({prior: 10}, 0)

        self._age(tmp_path, 8)
        # 이번에는 최신 연도만 응답 — 이전에 받은 연도는 유지한다
        assert await self._fetch(tmp_path, {last: "20"}) == ({last: 20, prior: 10}, 2)

        self._age(tmp_path, 60)  # 모든 연도가 있으면 분기 내내 재사용한다
        assert await self._fetch(tmp_path, {}) == ({last: 20, prior: 10}, 0)

    @pytest.mark.asyncio
    async def test_failed_refetch_keeps_cached_years(self, tmp_path: Path) -> None:
        prior = THIS_YEAR - 2
        await self._fetch(tmp_path, {prior: "10"})
        self._age(tmp_path, 8)
        assert await self._fetch(tmp_path, {}) == ({prior: 10}, 2)

    @pytest.mark.asyncio
    async def test_unusable_response_is_not_cached(self, tmp_path: Path) -> None:
        await self._fetch(tmp_path, {THIS_YEAR - 1: "-"})
        assert list(tmp_path.iterdir()) == []

    @pytest.mark.asyncio
    @pytest.mark.parametrize("schema_changed", [False, True])
    async def test_unreadable_cache_is_refetched(
        self, tmp_path: Path, schema_changed: bool
    ) -> None:
        last, prior = THIS_YEAR - 1, THIS_YEAR - 2
        await self._fetch(tmp_path, {last: "20", prior: "10"})
        (path,) = tmp_path.iterdir()
        if schema_changed:
            pd.read_parquet(path).rename(columns={"revenue": "old_name"}).to_parquet(path)
        else:
            path.write_bytes(b"PAR1 truncated")

        assert await self._fetch(tmp_path, {last: "20", prior: "10"}) == (
            {last: 20, prior: 10},
            2,
        )


class TestFetchRecentDisclosures:
    @pytest.mark.asyncio
    async def test_important_disclosure_included(self) -> None:
        client = DartClient(api_key="test-key")
        raw = pd.DataFrame(
            [{"report_nm": "유상증자결정", "rcept_dt": "20260701", "rcept_no": "1"}]
        )
        mock_dart = MagicMock()
        mock_dart.list.return_value = raw

        with patch("screener.data.collectors.dart_client.OpenDartReader", return_value=mock_dart):
            items = await client.fetch_recent_disclosures("00164779")

        assert len(items) == 1
        assert items[0].report_type == "유상증자결정"

    @pytest.mark.asyncio
    async def test_calls_list_with_correct_kwargs(self) -> None:
        """OpenDartReader.list()의 실제 파라미터명은 start/end다 (bgn_de/end_de 아님)."""
        client = DartClient(api_key="test-key")
        mock_dart = MagicMock()
        mock_dart.list.return_value = pd.DataFrame()

        with patch("screener.data.collectors.dart_client.OpenDartReader", return_value=mock_dart):
            await client.fetch_recent_disclosures("00164779")

        _, kwargs = mock_dart.list.call_args
        assert "start" in kwargs
        assert "end" in kwargs
        assert "bgn_de" not in kwargs
        assert "end_de" not in kwargs

    @pytest.mark.asyncio
    async def test_unimportant_disclosure_excluded(self) -> None:
        client = DartClient(api_key="test-key")
        raw = pd.DataFrame([{"report_nm": "분기보고서", "rcept_dt": "20260701", "rcept_no": "1"}])
        mock_dart = MagicMock()
        mock_dart.list.return_value = raw

        with patch("screener.data.collectors.dart_client.OpenDartReader", return_value=mock_dart):
            items = await client.fetch_recent_disclosures("00164779")

        assert items == []

    @pytest.mark.asyncio
    async def test_api_exception_returns_empty_list(self) -> None:
        client = DartClient(api_key="test-key")

        with patch(
            "screener.data.collectors.dart_client.OpenDartReader",
            side_effect=Exception("network error"),
        ):
            items = await client.fetch_recent_disclosures("00164779")

        assert items == []
