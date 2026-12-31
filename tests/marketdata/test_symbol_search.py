"""종목명·종목코드 → 종목코드 변환 테스트."""

import httpx
import pytest

from core.marketdata import symbol_search
from core.marketdata.symbol_search import resolve_symbol

_real_search = symbol_search._search
_STOCKS = [
    ("030200", "KT"),
    ("KT", "KT ADR"),
    ("000660", "SK하이닉스"),
    ("AAPL", "애플"),
    ("BRK.B", "버크셔 해서웨이 Class B"),
]


@pytest.fixture(autouse=True)
def fake_search(monkeypatch):
    async def search(query):
        return [] if query == "ZZZZ" else _STOCKS

    monkeypatch.setattr(symbol_search, "_search", search)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("005930", ("005930", None)),
        (" sk 하이닉스 ", ("000660", "SK하이닉스")),
        ("aapl", ("AAPL", "애플")),
        ("애플", ("AAPL", "애플")),
        ("KT ADR", ("KT", "KT ADR")),
        ("BRK B", ("BRK.B", "버크셔 해서웨이 Class B")),
        ("brk.b", ("BRK.B", "버크셔 해서웨이 Class B")),
        ("ZZZZ", ("ZZZZ", None)),
    ],
)
async def test_resolves_name_or_code(text, expected):
    assert await resolve_symbol(text) == expected


async def test_ambiguous_input_lists_candidates():
    """KT는 국내 종목명이자 미국 티커라 임의로 고르면 안 된다."""
    with pytest.raises(ValueError, match=r"KT\(030200\), KT ADR\(KT\)"):
        await resolve_symbol("KT")


async def test_english_name_lists_candidates_instead_of_becoming_ticker():
    with pytest.raises(ValueError, match=r"애플\(AAPL\)"):
        await resolve_symbol("apple")


async def test_search_keeps_only_korean_and_us_stocks(monkeypatch):
    def handler(request):
        assert request.url.params["q"] == "삼성"
        items = [("005930", "삼성전자", "KOR"), ("BRK B", "버크셔", "USA"), ("7203", "도요타", "JPN")]
        return httpx.Response(
            200, json={"items": [{"code": c, "name": n, "nationCode": x} for c, n, x in items]}
        )

    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(handler), **kw)
    )
    assert await _real_search("삼성") == [("005930", "삼성전자"), ("BRK.B", "버크셔")]


async def test_search_outage_keeps_codes_working(monkeypatch):
    async def down(query):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(symbol_search, "_search", down)
    assert await resolve_symbol("AAPL") == ("AAPL", None)
    assert await resolve_symbol("BRK.B") == ("BRK.B", None)
    with pytest.raises(ValueError, match="종목코드로 입력"):
        await resolve_symbol("애플")
