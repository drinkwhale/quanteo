"""종목명·종목코드 → 종목코드 변환 테스트."""

import httpx
import pytest

from core.marketdata import symbol_search
from core.marketdata.symbol_search import resolve_symbol

_STOCKS = [("030200", "KT"), ("KT", "KT ADR"), ("000660", "SK하이닉스"), ("AAPL", "애플")]


@pytest.fixture(autouse=True)
def fake_search(monkeypatch):
    async def search(query):
        return _STOCKS

    monkeypatch.setattr(symbol_search, "_search", search)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("005930", ("005930", None)),
        (" sk 하이닉스 ", ("000660", "SK하이닉스")),
        ("aapl", ("AAPL", "애플")),
        ("애플", ("AAPL", "애플")),
        ("KT ADR", ("KT", "KT ADR")),
        ("ZZZZ", ("ZZZZ", None)),
    ],
)
async def test_resolves_name_or_code(text, expected):
    assert await resolve_symbol(text) == expected


async def test_ambiguous_input_lists_candidates():
    """KT는 국내 종목명이자 미국 티커라 임의로 고르면 안 된다."""
    with pytest.raises(ValueError, match=r"KT\(030200\), KT ADR\(KT\)"):
        await resolve_symbol("KT")


async def test_search_outage_keeps_codes_working(monkeypatch):
    async def down(query):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(symbol_search, "_search", down)
    assert await resolve_symbol("AAPL") == ("AAPL", None)
    with pytest.raises(ValueError, match="종목코드로 입력"):
        await resolve_symbol("애플")
