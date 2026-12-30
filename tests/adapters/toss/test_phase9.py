"""TossRestClient Phase 9 확장 기능 테스트.

T049 — 매수가능금액·판매가능수량·수수료
T050 — 주문 목록·단건·취소·정정
T051 — 체결 내역
T052 — 상하한가·마켓 캘린더·개장 여부
T053 — 종목 정보·유의사항
T054 — 환율
T055 — 과거 캔들
"""

from __future__ import annotations

import time
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from core.adapters.throttler import FixedIntervalThrottler, ThrottlerConfig
from core.adapters.toss.auth import OAuth2Token, TossAuth
from core.adapters.toss.rest import TossRestClient


# ---------------------------------------------------------------------------
# 픽스처
# ---------------------------------------------------------------------------

_FAST = ThrottlerConfig(calls_per_second=1000.0)


def _make_auth() -> TossAuth:
    auth = MagicMock(spec=TossAuth)
    token = OAuth2Token(
        access_token="tok",
        token_type="Bearer",
        expires_in=3600,
        issued_at=time.time(),
    )
    auth.get_access_token = AsyncMock(return_value=token)
    auth.refresh_on_401 = AsyncMock(return_value=token)
    return auth


def _resp(body: dict, status: int = 200) -> httpx.Response:
    resp = httpx.Response(status, json=body)
    resp.request = httpx.Request("GET", "https://openapi.tossinvest.com/")
    return resp


def _make_client(body: dict, status: int = 200) -> TossRestClient:
    """단일 응답 body를 반환하는 TossRestClient를 생성한다.

    _do_request는 self._http_client.request()를 await로 호출하므로
    http 객체의 .request 속성을 AsyncMock으로 설정해야 한다.
    """
    http = MagicMock()
    http.request = AsyncMock(return_value=_resp(body, status))
    fast = FixedIntervalThrottler(_FAST)
    client = TossRestClient(
        auth=_make_auth(),
        http_client=http,
        market_throttler=fast,
        order_throttler=fast,
    )
    client._account_seq = "12345"
    return client


def _make_client_multi(responses: list[dict]) -> TossRestClient:
    """순차적으로 다른 응답을 반환하는 TossRestClient를 생성한다."""
    http = MagicMock()
    http.request = AsyncMock(side_effect=[_resp(b) for b in responses])
    fast = FixedIntervalThrottler(_FAST)
    client = TossRestClient(
        auth=_make_auth(),
        http_client=http,
        market_throttler=fast,
        order_throttler=fast,
    )
    client._account_seq = "12345"
    return client


# ---------------------------------------------------------------------------
# T049 — 매수가능금액
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_buying_power_returns_decimal():
    client = _make_client({"result": {"currency": "KRW", "cashBuyingPower": "3500000"}})

    info = await client.get_buying_power("KRW")

    assert info.currency == "KRW"
    assert info.cash_buying_power == Decimal("3500000")


# ---------------------------------------------------------------------------
# T049 — 판매가능수량
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_sellable_quantity_returns_int():
    client = _make_client({"result": {"sellableQuantity": "42"}})

    qty = await client.get_sellable_quantity("005930")

    assert qty == 42


@pytest.mark.asyncio
async def test_get_sellable_quantity_fractional_truncates():
    client = _make_client({"result": {"sellableQuantity": "10.5"}})

    qty = await client.get_sellable_quantity("AAPL")

    assert qty == 10


# ---------------------------------------------------------------------------
# T049 — 수수료
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_commissions_parses_list():
    body = {
        "result": [
            {
                "marketCountry": "KR",
                "commissionRate": "0.015",
                "startDate": "2026-01-01",
                "endDate": None,
            },
            {"marketCountry": "US", "commissionRate": "0.020"},
        ]
    }
    client = _make_client(body)

    commissions = await client.get_commissions()

    assert len(commissions) == 2
    assert commissions[0].market_country == "KR"
    assert commissions[0].commission_rate == Decimal("0.015")
    assert commissions[0].start_date == "2026-01-01"
    assert commissions[1].market_country == "US"
    assert commissions[1].commission_rate == Decimal("0.020")


# ---------------------------------------------------------------------------
# T050 — 주문 목록
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_orders_returns_toss_orders_and_cursor():
    order_raw = {
        "orderId": "ord001",
        "symbol": "005930",
        "side": "BUY",
        "orderType": "LIMIT",
        "timeInForce": "DAY",
        "status": "PENDING",
        "quantity": "10",
        "price": "72000",
        "currency": "KRW",
        "orderedAt": "2026-06-29T10:00:00+09:00",
        "execution": {"filledQuantity": "0"},
    }
    body = {"result": {"orders": [order_raw], "hasNext": True, "nextCursor": "cursor_abc"}}
    client = _make_client(body)

    orders, cursor = await client.list_orders("OPEN")

    assert len(orders) == 1
    assert orders[0].order_id == "ord001"
    assert orders[0].symbol == "005930"
    assert orders[0].side == "BUY"
    assert orders[0].quantity == 10
    assert orders[0].price == Decimal("72000")
    assert cursor == "cursor_abc"


@pytest.mark.asyncio
async def test_list_orders_parses_fractional_quantity_for_overseas_orders():
    """해외주식은 fractional investing으로 수량이 정수가 아닐 수 있다.

    실제 사고: quantity/filledQuantity를 int()로 강제 변환하다가 "0.000151"
    같은 값을 만나 list_orders() 전체가 RuntimeError로 죽었다 — 주문 이력
    동기화(OrderHistorySyncFeed)가 이 때문에 매 주기 실패했다.
    """
    order_raw = {
        "orderId": "ord-frac",
        "symbol": "AAPL",
        "side": "SELL",
        "orderType": "MARKET",
        "timeInForce": "DAY",
        "status": "FILLED",
        "quantity": "0.5",
        "price": None,
        "currency": "USD",
        "orderedAt": "2026-07-10T09:00:00+09:00",
        "execution": {"filledQuantity": "0.000151"},
    }
    body = {"result": {"orders": [order_raw], "hasNext": False, "nextCursor": None}}
    client = _make_client(body)

    orders, _ = await client.list_orders("CLOSED")

    assert orders[0].quantity == 0.5
    assert orders[0].execution.filled_quantity == 0.000151


@pytest.mark.asyncio
async def test_list_orders_no_next_page_returns_none_cursor():
    body = {"result": {"orders": [], "hasNext": False}}
    client = _make_client(body)

    _, cursor = await client.list_orders("CLOSED")

    assert cursor is None


# ---------------------------------------------------------------------------
# T050 — 주문 취소
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cancel_order_returns_operation_response():
    client = _make_client({"result": {"orderId": "cancel_ord_001"}})

    resp = await client.cancel_order("ord001")

    assert resp.order_id == "cancel_ord_001"


@pytest.mark.asyncio
async def test_cancel_order_409_falls_back_to_get_order():
    """409 TossConflictError 시 get_order로 재조회해 orderId를 반환한다."""
    from core.adapters.toss.rest import TossConflictError

    client = _make_client({})

    with patch.object(client, "_request_order", side_effect=TossConflictError("409 충돌")):
        with patch.object(client, "get_order", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = type("O", (), {"order_id": "fallback_id"})()
            resp = await client.cancel_order("ord001")
            assert resp.order_id == "fallback_id"
            mock_get.assert_awaited_once_with("ord001")


# ---------------------------------------------------------------------------
# T050 — 주문 정정
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_modify_order_sends_correct_body():
    captured: list[dict] = []

    async def _fake_request_order(method: str, path: str, *, params=None, json=None) -> dict:
        captured.append({"method": method, "path": path, "json": json})
        return {"result": {"orderId": "mod_ord_001"}}

    client = _make_client({})
    client._request_order = _fake_request_order  # type: ignore

    resp = await client.modify_order(
        "ord001", order_type="LIMIT", quantity=5, price=Decimal("71000")
    )

    assert resp.order_id == "mod_ord_001"
    assert captured[0]["json"]["orderType"] == "LIMIT"
    assert captured[0]["json"]["quantity"] == 5
    assert captured[0]["json"]["price"] == "71000"


# ---------------------------------------------------------------------------
# T051 — 체결 내역
# ---------------------------------------------------------------------------


def _closed_order_raw(
    order_id: str,
    symbol: str = "005930",
    side: str = "BUY",
    filled_quantity: str = "10",
    avg_fill_price: str = "72000",
    filled_at: str = "2026-06-29T10:30:00+09:00",
) -> dict:
    return {
        "orderId": order_id,
        "symbol": symbol,
        "side": side,
        "orderType": "LIMIT",
        "timeInForce": "DAY",
        "status": "FILLED",
        "quantity": filled_quantity,
        "price": avg_fill_price,
        "currency": "KRW",
        "orderedAt": "2026-06-29T10:29:00+09:00",
        "execution": {
            "filledQuantity": filled_quantity,
            "averageFilledPrice": avg_fill_price,
            "filledAt": filled_at,
        },
    }


@pytest.mark.asyncio
async def test_get_trades_derives_fills_from_closed_orders():
    """get_trades()는 /api/v1/trades(symbol 필수인 공개 tape)가 아니라

    /api/v1/orders?status=CLOSED 를 체결 내역 소스로 사용해야 한다 — 계좌
    단위 체결 내역 전용 엔드포인트가 Toss에는 없기 때문이다.
    """
    body = {
        "result": {
            "orders": [
                _closed_order_raw("ord001", filled_quantity="10", avg_fill_price="72000"),
                _closed_order_raw("ord002", side="SELL", filled_quantity="5", avg_fill_price="72100"),
            ],
            "hasNext": False,
            "nextCursor": None,
        }
    }
    client = _make_client(body)

    fills = await client.get_trades(count=10)

    assert len(fills) == 2
    assert fills[0].symbol == "005930"
    assert fills[0].price == Decimal("72000")
    assert fills[0].volume == 10
    assert fills[0].side == "BUY"
    assert fills[1].volume == 5
    assert fills[1].side == "SELL"


@pytest.mark.asyncio
async def test_get_trades_skips_orders_without_fill():
    """CLOSED 그룹에는 CANCELED/REJECTED 등 체결이 없는 주문도 섞여 있다."""
    unfilled = _closed_order_raw("ord003", filled_quantity="0", avg_fill_price="0")
    unfilled["status"] = "CANCELED"
    body = {
        "result": {
            "orders": [
                _closed_order_raw("ord001"),
                unfilled,
            ],
            "hasNext": False,
            "nextCursor": None,
        }
    }
    client = _make_client(body)

    fills = await client.get_trades(count=10)

    assert len(fills) == 1
    assert fills[0].symbol == "005930"


@pytest.mark.asyncio
async def test_get_trades_paginates_until_count_reached():
    page1 = {
        "result": {
            "orders": [_closed_order_raw(f"ord{i}") for i in range(100)],
            "hasNext": True,
            "nextCursor": "cursor_1",
        }
    }
    page2 = {
        "result": {
            "orders": [_closed_order_raw("ord_extra")],
            "hasNext": False,
            "nextCursor": None,
        }
    }
    client = _make_client_multi([page1, page2])

    fills = await client.get_trades(count=101)

    assert len(fills) == 101


@pytest.mark.asyncio
async def test_get_trades_threads_cursor_to_next_page_request():
    """cursor를 두 번째 list_orders 호출에 실제로 넘기는지 요청 파라미터로 검증한다.

    _make_client_multi는 호출 순서대로만 응답을 매핑하므로, cursor를 무시하거나
    잘못된 값을 넘기는 버그가 있어도 순서만 맞으면 이전 테스트는 통과했다.
    """
    page1 = {
        "result": {
            "orders": [_closed_order_raw(f"ord{i}") for i in range(100)],
            "hasNext": True,
            "nextCursor": "cursor_1",
        }
    }
    page2 = {"result": {"orders": [], "hasNext": False, "nextCursor": None}}
    client = _make_client_multi([page1, page2])

    await client.get_trades(count=101)

    second_call = client._http_client.request.call_args_list[1]
    assert second_call.kwargs["params"]["cursor"] == "cursor_1"


@pytest.mark.asyncio
async def test_get_trades_truncates_when_count_smaller_than_page():
    """count가 한 페이지 크기보다 작으면 fills[:count]로 잘라야 한다."""
    body = {
        "result": {
            "orders": [_closed_order_raw(f"ord{i}") for i in range(100)],
            "hasNext": True,
            "nextCursor": "cursor_1",
        }
    }
    client = _make_client(body)

    fills = await client.get_trades(count=5)

    assert len(fills) == 5


@pytest.mark.asyncio
async def test_get_trades_returns_empty_list_when_no_closed_orders():
    """CLOSED 주문이 하나도 없으면(신규 계좌 등) 빈 리스트를 반환해야 한다."""
    body = {"result": {"orders": [], "hasNext": False, "nextCursor": None}}
    client = _make_client(body)

    fills = await client.get_trades(count=10)

    assert fills == []


@pytest.mark.asyncio
async def test_get_trades_sorts_by_timestamp_descending_regardless_of_page_order():
    """Toss CLOSED 목록은 정렬 순서를 문서화하지 않으므로, API가 오래된 순으로

    내려줘도 get_trades()가 직접 최신 체결 순으로 정렬해서 반환해야 한다.
    """
    older = _closed_order_raw("ord_old", filled_at="2026-06-29T09:00:00+09:00")
    newer = _closed_order_raw("ord_new", filled_at="2026-06-29T11:00:00+09:00")
    body = {"result": {"orders": [older, newer], "hasNext": False, "nextCursor": None}}
    client = _make_client(body)

    fills = await client.get_trades(count=10)

    assert [f.timestamp.hour for f in fills] == [11, 9]


@pytest.mark.asyncio
async def test_get_trades_preserves_fractional_volume_for_overseas_fills():
    """해외주식 fractional 체결(예: 0.5주)이 int() 절삭으로 0이 되면 안 된다."""
    order = _closed_order_raw(
        "ord_frac", symbol="AAPL", filled_quantity="0.5", avg_fill_price="150.25"
    )
    body = {"result": {"orders": [order], "hasNext": False, "nextCursor": None}}
    client = _make_client(body)

    fills = await client.get_trades(count=10)

    assert fills[0].volume == 0.5


# ---------------------------------------------------------------------------
# T052 — 상하한가
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_price_limits_parses_correctly():
    body = {
        "result": {
            "timestamp": "2026-06-29T09:00:00+09:00",
            "upperLimitPrice": "93000",
            "lowerLimitPrice": "50400",
            "currency": "KRW",
        }
    }
    client = _make_client(body)

    limits = await client.get_price_limits("005930")

    assert limits.symbol == "005930"
    assert limits.upper_limit_price == Decimal("93000")
    assert limits.lower_limit_price == Decimal("50400")
    assert limits.currency == "KRW"


@pytest.mark.asyncio
async def test_get_price_limits_no_limit_market_returns_none():
    """미국 주식처럼 가격제한이 없는 시장은 None을 반환한다."""
    client = _make_client({"result": {"timestamp": "2026-06-29T09:00:00Z", "currency": "USD"}})

    limits = await client.get_price_limits("AAPL")

    assert limits.upper_limit_price is None
    assert limits.lower_limit_price is None


# ---------------------------------------------------------------------------
# T052 — 마켓 캘린더 & 개장 여부
# ---------------------------------------------------------------------------

_KR_SESSIONS = {
    "preMarket": {
        "startTime": "2026-06-29T08:00:00.000+09:00",
        "endTime": "2026-06-29T09:00:00.000+09:00",
    },
    "regularMarket": {
        "startTime": "2026-06-29T09:00:00.000+09:00",
        "endTime": "2026-06-29T15:30:00.000+09:00",
    },
}


@pytest.mark.asyncio
async def test_get_market_calendar_us_reads_regular_market():
    session = {
        "startTime": "2026-12-30T23:30:00.000+09:00",
        "endTime": "2026-12-31T06:00:00.000+09:00",
    }
    day = {"date": "2026-12-30", "dayMarket": None, "regularMarket": session}
    holiday = {"date": "2026-12-25", "dayMarket": None, "regularMarket": None}
    client = _make_client(
        {"result": {"today": day, "previousBusinessDay": holiday, "nextBusinessDay": day}}
    )

    cal = await client.get_market_calendar_us()

    assert cal.today.is_open is True
    assert cal.today.regular_open == session["startTime"]
    assert cal.today.regular_close == session["endTime"]
    assert cal.previous_business_day.is_open is False


@pytest.mark.asyncio
async def test_get_candles_returns_oldest_first():
    """Toss는 최신 순으로 응답하지만 지표 계산은 오래된 순을 전제한다."""
    rows = [
        {"timestamp": f"2026-06-{d}T00:00:00+09:00", "closePrice": str(d), "volume": "1"}
        for d in (30, 29, 26)
    ]
    client = _make_client({"result": {"candles": rows}})

    candles = await client.get_candles("005930", "1d", count=3)

    assert [int(c.close_price) for c in candles] == [26, 29, 30]


@pytest.mark.asyncio
async def test_get_candles_skips_row_with_bad_timestamp():
    rows = [
        {"timestamp": "2026-06-30T00:00:00+09:00", "closePrice": "30", "volume": "1"},
        {"timestamp": "", "closePrice": "1", "volume": "1"},
    ]
    client = _make_client({"result": {"candles": rows}})

    candles = await client.get_candles("005930", "1d", count=2)

    assert [int(c.close_price) for c in candles] == [30]


@pytest.mark.asyncio
async def test_get_candles_raises_when_no_timestamp_is_readable():
    rows = [{"timestamp": "", "closePrice": "1", "volume": "1"}]
    client = _make_client({"result": {"candles": rows}})

    with pytest.raises(RuntimeError, match="타임스탬프"):
        await client.get_candles("005930", "1d", count=1)


@pytest.mark.asyncio
async def test_get_market_calendar_kr_is_open():
    body = {
        "result": {
            "today": {"date": "2026-06-29", "integrated": _KR_SESSIONS},
            "previousBusinessDay": {
                "date": "2026-06-26",
                "integrated": _KR_SESSIONS,
            },
            "nextBusinessDay": {"date": "2026-06-30", "integrated": None},
        }
    }
    client = _make_client(body)

    cal = await client.get_market_calendar_kr()

    assert cal.today.is_open is True
    assert cal.today.date == "2026-06-29"
    assert cal.today.open_time == "2026-06-29T09:00:00.000+09:00"
    assert cal.today.close_time == "2026-06-29T15:30:00.000+09:00"


@pytest.mark.asyncio
async def test_get_market_calendar_kr_closed_day():
    body = {
        "result": {
            "today": {"date": "2026-06-28", "integrated": None},
            "previousBusinessDay": {"date": "2026-06-26", "integrated": None},
            "nextBusinessDay": {"date": "2026-06-29", "integrated": None},
        }
    }
    client = _make_client(body)

    cal = await client.get_market_calendar_kr()

    assert cal.today.is_open is False


@pytest.mark.asyncio
async def test_is_market_open_kr_returns_bool():
    body = {
        "result": {
            "today": {"date": "2026-06-29", "integrated": _KR_SESSIONS},
            "previousBusinessDay": {"date": "2026-06-26", "integrated": None},
            "nextBusinessDay": {"date": "2026-06-30", "integrated": None},
        }
    }
    client = _make_client(body)

    result = await client.is_market_open("KR")

    assert result is True


# ---------------------------------------------------------------------------
# T053 — 종목 정보
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_stocks_parses_stock_info():
    body = {
        "result": [
            {
                "symbol": "005930",
                "name": "삼성전자",
                "englishName": "SamsungElec",
                "isinCode": "KR7005930003",
                "market": "KOSPI",
                "securityType": "STOCK",
                "isCommonShare": True,
                "status": "NORMAL",
                "currency": "KRW",
                "sharesOutstanding": "5969782550",
            }
        ]
    }
    client = _make_client(body)

    stocks = await client.get_stocks(["005930"])

    assert len(stocks) == 1
    assert stocks[0].symbol == "005930"
    assert stocks[0].name == "삼성전자"
    assert stocks[0].market == "KOSPI"
    assert stocks[0].currency == "KRW"
    assert stocks[0].is_common_share is True


@pytest.mark.asyncio
async def test_get_stock_warnings_returns_warning_list():
    body = {
        "result": [
            {"warningType": "INVESTMENT_WARNING", "startDate": "2026-06-01", "endDate": None},
        ]
    }
    client = _make_client(body)

    warnings = await client.get_stock_warnings("005930")

    assert len(warnings) == 1
    assert warnings[0].warning_type == "INVESTMENT_WARNING"
    assert warnings[0].start_date == "2026-06-01"


@pytest.mark.asyncio
async def test_get_stock_warnings_empty_when_no_warnings():
    client = _make_client({"result": []})

    warnings = await client.get_stock_warnings("005930")

    assert warnings == []


# ---------------------------------------------------------------------------
# T054 — 환율
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_exchange_rate_parses_correctly():
    body = {
        "result": {
            "baseCurrency": "USD",
            "quoteCurrency": "KRW",
            "rate": "1380.5",
            "midRate": "1375.0",
            "basisPoint": "5.5",
            "rateChangeType": "RISE",
            "validFrom": "2026-06-29T09:00:00+09:00",
            "validUntil": "2026-06-29T18:00:00+09:00",
        }
    }
    client = _make_client(body)
    client.__class__._exchange_rate_cache = {}

    rate = await client.get_exchange_rate("USD", "KRW")

    assert rate.base_currency == "USD"
    assert rate.quote_currency == "KRW"
    assert rate.rate == Decimal("1380.5")
    assert rate.mid_rate == Decimal("1375.0")
    assert rate.rate_change_type == "RISE"


@pytest.mark.asyncio
async def test_get_exchange_rate_uses_cache_on_second_call():
    """두 번째 호출은 캐시에서 반환하며 HTTP 요청을 1회만 발생시킨다."""
    body = {
        "result": {
            "baseCurrency": "USD",
            "quoteCurrency": "KRW",
            "rate": "1380.5",
            "midRate": "1375.0",
            "basisPoint": "5.5",
            "rateChangeType": "RISE",
            "validFrom": "2026-06-29T09:00:00+09:00",
            "validUntil": "2026-06-29T18:00:00+09:00",
        }
    }
    client = _make_client(body)
    client.__class__._exchange_rate_cache = {}

    await client.get_exchange_rate("USD", "KRW")
    await client.get_exchange_rate("USD", "KRW")

    # http.request는 캐시 덕분에 1회만 호출
    assert client._http_client.request.call_count == 1  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# T055 — 과거 캔들
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_candles_parses_candle_list():
    body = {
        "result": {
            "candles": [
                {
                    "timestamp": "2026-06-28T09:00:00+09:00",
                    "openPrice": "71600",
                    "highPrice": "72300",
                    "lowPrice": "71500",
                    "closePrice": "72100",
                    "volume": "1000000",
                    "currency": "KRW",
                },
                {
                    "timestamp": "2026-06-29T09:00:00+09:00",
                    "openPrice": "72100",
                    "highPrice": "72800",
                    "lowPrice": "71900",
                    "closePrice": "72500",
                    "volume": "1200000",
                    "currency": "KRW",
                },
            ]
        }
    }
    client = _make_client(body)

    candles = await client.get_candles("005930", "1d", count=2)

    assert len(candles) == 2
    assert candles[0].open_price == Decimal("71600")
    assert candles[0].close_price == Decimal("72100")
    assert candles[0].volume == 1_000_000
    assert candles[1].close_price == Decimal("72500")


# ---------------------------------------------------------------------------
# normalizer — normalize_toss_trade / normalize_toss_candle
# ---------------------------------------------------------------------------


def test_normalize_toss_trade():
    from core.marketdata.normalizer import normalize_toss_trade

    result = {
        "price": "72000",
        "volume": "10",
        "timestamp": "2026-06-29T10:30:00+09:00",
        "currency": "KRW",
        "symbol": "005930",
    }
    fill = normalize_toss_trade("005930", result)
    assert fill.symbol == "005930"
    assert fill.price == Decimal("72000")
    assert fill.volume == 10
    assert fill.currency == "KRW"


def test_normalize_toss_candle_domestic():
    from core.marketdata.normalizer import normalize_toss_candle

    result = {
        "timestamp": "2026-06-29T09:00:00+09:00",
        "openPrice": "71600",
        "highPrice": "72300",
        "lowPrice": "71500",
        "closePrice": "72100",
        "volume": "1000000",
        "currency": "KRW",
    }
    candle = normalize_toss_candle("005930", result, interval="1d")
    assert candle.symbol == "005930"
    assert candle.open == 71600.0
    assert candle.close == 72100.0
    assert candle.market == "domestic"
    assert candle.interval == "1d"


def test_normalize_toss_candle_overseas():
    from core.marketdata.normalizer import normalize_toss_candle

    result = {
        "timestamp": "2026-06-29T09:00:00Z",
        "openPrice": "180.5",
        "highPrice": "182.0",
        "lowPrice": "180.0",
        "closePrice": "181.5",
        "volume": "5000",
        "currency": "USD",
    }
    candle = normalize_toss_candle("AAPL", result, interval="1m")
    assert candle.market == "overseas"
    assert candle.interval == "1m"


# ---------------------------------------------------------------------------
# T050 — place_order 추가 커버리지
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_place_order_limit_buy():
    """LIMIT 매수 주문을 Toss에 전송하고 OrderAck을 반환한다."""
    from core.risk.models import OrderSide, OrderType

    order = MagicMock()
    order.client_order_id = "cl-001"
    order.symbol = "005930"
    order.qty = 10
    order.price = Decimal("72000")
    order.side = OrderSide.BUY
    order.order_type = OrderType.LIMIT

    body = {"result": {"orderId": "toss-order-001"}}
    client = _make_client(body)
    ack = await client.place_order(order)

    assert ack.broker_order_id == "toss-order-001"
    assert ack.client_order_id == "cl-001"
    assert ack.symbol == "005930"
    assert ack.status == "submitted"


@pytest.mark.asyncio
async def test_place_order_missing_order_id_raises():
    """Toss 응답에 orderId가 없으면 RuntimeError가 발생한다."""
    from core.risk.models import OrderSide, OrderType

    order = MagicMock()
    order.client_order_id = "cl-002"
    order.symbol = "005930"
    order.qty = 5
    order.price = Decimal("0")
    order.side = OrderSide.BUY
    order.order_type = OrderType.MARKET

    body = {"result": {}}  # orderId 없음
    client = _make_client(body)
    with pytest.raises(RuntimeError, match="orderId"):
        await client.place_order(order)


@pytest.mark.asyncio
async def test_cancel_order_409_fallback():
    """409 TossConflictError 발생 시 get_order로 재조회해 OrderOperationResponse를 반환한다."""
    from core.adapters.toss.rest import TossConflictError  # noqa: F401

    conflict_resp = httpx.Response(409, json={"error": {"code": "request-in-progress"}})
    conflict_resp.request = httpx.Request("POST", "https://openapi.tossinvest.com/")

    order_body = {
        "result": {
            "orderId": "toss-001",
            "status": "PENDING",
            "symbol": "005930",
            "side": "BUY",
            "orderType": "LIMIT",
            "quantity": 10,
            "price": "72000",
            "orderedAt": "2026-06-29T09:00:00Z",
            "execution": {},
        }
    }
    order_resp = _resp(order_body)

    http = MagicMock()
    http.request = AsyncMock(side_effect=[conflict_resp, order_resp])
    fast = FixedIntervalThrottler(_FAST)
    client = TossRestClient(
        auth=_make_auth(),
        http_client=http,
        market_throttler=fast,
        order_throttler=fast,
    )
    client._account_seq = "12345"

    result = await client.cancel_order("toss-001")
    assert result.order_id == "toss-001"
