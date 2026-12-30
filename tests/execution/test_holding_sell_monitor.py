"""HoldingSellMonitor 테스트 — 보유 종목 매도 시그널이 실제 주문까지 이어지는지 확인한다.

RiskManager·OrderExecutor·StateStore는 실제 구현을 쓰고 브로커만 가짜로 바꾼다.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import httpx
import pytest

from core.adapters.models import BalanceInfo, BalanceItem
from core.adapters.toss.models import (
    KrMarketCalendar,
    KrMarketDay,
    TossCandle,
    UsMarketCalendar,
    UsMarketDay,
)
from core.config.settings import Market
from core.events.bus import EventBus
from core.events.types import EventType
from core.execution.executor import OrderAck, OrderExecutor
from core.execution.holding_sell_monitor import HoldingSellMonitor
from core.risk.manager import RiskConfig, RiskManager
from core.risk.models import HaltLevel
from core.store.db import StateStore

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 30, 14, 0, tzinfo=KST)
SYM = "005930"


def _candles(last: tuple[float, float, int], today: datetime = NOW) -> list[TossCandle]:
    """100에서 129로 오르는 30일 + 당일 봉(시가, 종가, 거래량). 평소 거래량은 1,000."""
    midnight = today.replace(hour=0, minute=0)
    rows = [(100.0 + i, 100.0 + i, 1000) for i in range(30)] + [last]
    return [
        TossCandle(
            timestamp=midnight - timedelta(days=len(rows) - 1 - i),
            open_price=Decimal(str(o)),
            high_price=Decimal(str(max(o, c))),
            low_price=Decimal(str(min(o, c))),
            close_price=Decimal(str(c)),
            volume=v,
            currency="KRW",
        )
        for i, (o, c, v) in enumerate(rows)
    ]


PARTIAL_40 = (135.0, 131.0, 5000)  # 5일선 위 + 거래량 급증 + 음봉
FULL_EXIT = (120.0, 100.0, 1000)  # 5일선·20일선 동시 이탈
HOLD = (129.0, 130.0, 1000)


class FakeBroker:
    def __init__(self, last=PARTIAL_40, qty: float = 100, market: Market = Market.DOMESTIC) -> None:
        self.holdings = {SYM: qty}
        self.market = market
        self.markets: dict[str, Market] = {}
        self.candles = _candles(last)
        self.sellable: int | None = None
        self.open_orders: list = []
        self.orders: list = []
        self.submit_error: Exception | None = None
        self.broken_symbols: set[str] = set()

    async def get_balance(self, symbol=None) -> BalanceInfo:
        items = [
            BalanceItem(
                symbol=s, symbol_name=s, qty=q, avg_price=100.0, current_price=0.0,
                eval_amount=0.0, profit_loss=0.0, profit_loss_rate=0.0,
                market=self.markets.get(s, self.market),
            )
            for s, q in self.holdings.items()
        ]
        return BalanceInfo(items=items, total_eval_amount_krw=0, total_profit_loss_krw=0, deposit=0)

    async def get_candles(self, symbol, interval, count=100):
        assert interval == "1d"
        if symbol in self.broken_symbols:
            raise RuntimeError("일봉 조회 실패")
        return self.candles

    async def get_sellable_quantity(self, symbol) -> int:
        return int(self.holdings[symbol]) if self.sellable is None else self.sellable

    async def list_orders(self, status, symbol=None):
        assert status == "OPEN"
        return self.open_orders, None

    async def get_market_calendar_kr(self):
        day = KrMarketDay(
            "2026-12-30", True, "2026-12-30T09:00:00.000+09:00", "2026-12-30T15:30:00.000+09:00"
        )
        return KrMarketCalendar(day, KrMarketDay("2026-12-29", False), KrMarketDay("2026-12-31", False))

    async def get_market_calendar_us(self):
        prev = UsMarketDay(
            "2026-12-30", True, "2026-12-30T23:30:00.000+09:00", "2026-12-31T06:00:00.000+09:00"
        )
        today = UsMarketDay(
            "2026-12-31", True, "2026-12-31T23:30:00.000+09:00", "2027-01-01T06:00:00.000+09:00"
        )
        return UsMarketCalendar(today, prev, today)

    async def place_order(self, order) -> OrderAck:
        self.orders.append(order)
        if self.submit_error:
            raise self.submit_error
        return OrderAck(order.client_order_id, f"B{len(self.orders)}", order.symbol, "submitted", {})


@pytest.fixture
async def store():
    async with StateStore(":memory:") as s:
        yield s


def _monitor(broker, store, symbols="all", risk=None):
    bus = EventBus()
    events: list = []
    bus.publish_nowait = lambda e: events.append(e) or True  # type: ignore[method-assign]
    executor = OrderExecutor(rest_client=broker, store=store, bus=bus)
    monitor = HoldingSellMonitor(
        broker, risk or RiskManager(), executor, store, bus, symbols=symbols, retry_interval=0
    )
    return monitor, events


def _types(events) -> list[EventType]:
    return [e.type for e in events]


def _http_error(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://broker.test/orders")
    return httpx.HTTPStatusError("err", request=request, response=httpx.Response(status, request=request))


async def test_partial_sell_signal_becomes_order(store):
    broker = FakeBroker(PARTIAL_40, qty=100)
    monitor, events = _monitor(broker, store)

    await monitor.check_once(NOW)

    (order,) = broker.orders
    assert (order.symbol, order.side, order.qty, order.price) == (SYM, "sell", 40, 131.0)
    assert _types(events) == [EventType.SIGNAL, EventType.ORDER_SUBMITTED]
    async with store.conn.execute("SELECT side, qty, status FROM orders") as cur:
        assert tuple(await cur.fetchone()) == ("sell", 40.0, "submitted")


async def test_no_order_without_sell_condition(store):
    broker = FakeBroker(HOLD)
    monitor, events = _monitor(broker, store)
    await monitor.check_once(NOW)
    assert broker.orders == [] and events == []


async def test_partial_sell_once_a_day_survives_restart(store):
    broker = FakeBroker(PARTIAL_40)
    await _monitor(broker, store)[0].check_once(NOW)
    restarted, _ = _monitor(broker, store)
    await restarted.check_once(NOW)
    assert len(broker.orders) == 1

    tomorrow = NOW + timedelta(days=1)
    assert await store.get_partial_sell_date(SYM) == "2026-12-30"
    broker.candles = _candles(PARTIAL_40, tomorrow)
    restarted._is_open = lambda *_: _true()  # type: ignore[method-assign]
    await restarted.check_once(tomorrow)
    assert len(broker.orders) == 2


async def _true() -> bool:
    return True


async def test_full_exit_allowed_after_partial_sell(store):
    broker = FakeBroker(PARTIAL_40)
    monitor, _ = _monitor(broker, store)
    await monitor.check_once(NOW)
    broker.holdings[SYM] = 60
    broker.candles = _candles(FULL_EXIT)
    await monitor.check_once(NOW)
    assert [o.qty for o in broker.orders] == [40, 60]


async def test_no_second_sell_while_sell_is_open(store):
    broker = FakeBroker(FULL_EXIT)
    monitor, events = _monitor(broker, store)
    broker.open_orders = [SimpleNamespace(symbol=SYM, side="SELL")]
    await monitor.check_once(NOW)
    assert broker.orders == [] and events == []

    broker.open_orders = [SimpleNamespace(symbol=SYM, side="BUY")]
    await monitor.check_once(NOW)
    assert len(broker.orders) == 1


async def test_retry_interval_prevents_repeated_orders(store):
    broker = FakeBroker(FULL_EXIT)
    monitor, _ = _monitor(broker, store)
    monitor._retry_interval = 600
    await monitor.check_once(NOW)
    await monitor.check_once(NOW)
    assert len(broker.orders) == 1


async def test_qty_limited_to_sellable(store):
    broker = FakeBroker(FULL_EXIT, qty=100)
    broker.sellable = 30
    monitor, _ = _monitor(broker, store)
    await monitor.check_once(NOW)
    assert broker.orders[0].qty == 30


async def test_risk_rejection_is_reported_and_day_not_consumed(store):
    broker = FakeBroker(PARTIAL_40)
    broker.sellable = 0
    monitor, events = _monitor(broker, store)
    await monitor.check_once(NOW)
    assert broker.orders == []
    assert _types(events) == [EventType.SIGNAL, EventType.ORDER_REJECTED]
    assert events[1].payload["symbol"] == SYM
    assert await store.get_partial_sell_date(SYM) is None


async def test_definite_rejection_allows_retry_same_day(store):
    broker = FakeBroker(PARTIAL_40)
    broker.submit_error = _http_error(422)
    monitor, events = _monitor(broker, store)
    await monitor.check_once(NOW)
    assert _types(events) == [EventType.SIGNAL, EventType.ORDER_REJECTED]

    broker.submit_error = None
    await monitor.check_once(NOW)
    assert len(broker.orders) == 2


@pytest.mark.parametrize("error", [httpx.ReadTimeout(""), _http_error(408), _http_error(503), RuntimeError("orderId 없음")])
async def test_unknown_result_is_not_retried_and_alerts(store, error):
    """접수됐을 수도 있는 분할 매도를 다시 내면 두 번 팔린다."""
    broker = FakeBroker(PARTIAL_40)
    broker.submit_error = error
    monitor, events = _monitor(broker, store)
    await monitor.check_once(NOW)
    broker.submit_error = None
    await monitor.check_once(NOW)
    assert len(broker.orders) == 1
    assert _types(events) == [EventType.SIGNAL, EventType.ERROR]


async def test_full_exit_with_unknown_result_is_not_resent_by_default(store):
    """전량 매도는 거래일 기록이 없어 기본 재시도 간격만이 재전송을 막는다."""
    broker = FakeBroker(FULL_EXIT)
    broker.submit_error = httpx.ReadTimeout("")
    bus = EventBus()
    executor = OrderExecutor(rest_client=broker, store=store, bus=bus)
    monitor = HoldingSellMonitor(broker, RiskManager(), executor, store, bus, symbols="all")
    await monitor.check_once(NOW)
    await monitor.check_once(NOW)
    assert len(broker.orders) == 1


@pytest.mark.parametrize(
    "now,orders",
    [
        (datetime(2026, 12, 31, 7, 0, tzinfo=KST), 0),  # 전 영업일 세션 마감 후
        (datetime(2026, 12, 31, 23, 45, tzinfo=KST), 1),  # KST 자정 전의 당일 세션
    ],
)
async def test_us_orders_only_in_regular_session(store, now, orders):
    broker = FakeBroker(market=Market.OVERSEAS)
    us_date = now - timedelta(hours=14)
    # Toss 미국 일봉은 뉴욕 자정(14:00 KST)으로 찍힌다.
    broker.candles = [
        replace(c, timestamp=c.timestamp + timedelta(hours=14))
        for c in _candles(FULL_EXIT, today=us_date)
    ]
    monitor, _ = _monitor(broker, store)
    await monitor.check_once(now)
    assert len(broker.orders) == orders


async def test_run_checks_holdings(store):
    monitor, _ = _monitor(FakeBroker(), store)
    calls = []

    async def check_once():
        calls.append(1)
        raise asyncio.CancelledError

    monitor.check_once = check_once  # type: ignore[method-assign]
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(monitor.run(), timeout=1)
    assert calls == [1]


async def test_daily_limit_and_kill_switch_do_not_block_exit(store):
    risk = RiskManager(RiskConfig(max_daily_orders=0))
    await risk.graduated_halt(HaltLevel.KILL)
    broker = FakeBroker(FULL_EXIT)
    monitor, _ = _monitor(broker, store, risk=risk)
    await monitor.check_once(NOW)
    assert len(broker.orders) == 1


async def test_order_record_failure_is_not_sent_and_allows_retry(store):
    broker = FakeBroker(PARTIAL_40)
    monitor, events = _monitor(broker, store)
    await store.conn.execute("ALTER TABLE orders RENAME TO orders_x")
    monitor._executor._fetch_existing = _none  # type: ignore[method-assign]
    await monitor.check_once(NOW)
    assert broker.orders == []
    assert _types(events) == [EventType.SIGNAL, EventType.ORDER_REJECTED]
    assert await store.get_partial_sell_date(SYM) is None


async def _none(*_):
    return None


async def test_calendar_failure_only_blocks_its_own_market(store):
    broker = FakeBroker(FULL_EXIT)
    broker.holdings["AAPL"] = 10
    broker.markets = {"AAPL": Market.OVERSEAS}

    async def broken():
        raise RuntimeError("캘린더 조회 실패")

    broker.get_market_calendar_us = broken  # type: ignore[method-assign]
    monitor, events = _monitor(broker, store)
    for _ in range(3):
        await monitor.check_once(NOW)
    assert {o.symbol for o in broker.orders} == {SYM}
    assert _types(events).count(EventType.ERROR) == 1


async def test_only_allowed_symbols_are_sold(store):
    broker = FakeBroker(FULL_EXIT)
    broker.holdings["000660"] = 10
    monitor, _ = _monitor(broker, store, symbols=["000660"])
    await monitor.check_once(NOW)
    assert [o.symbol for o in broker.orders] == ["000660"]


async def test_empty_symbol_list_never_sells(store):
    broker = FakeBroker(FULL_EXIT)
    monitor, _ = _monitor(broker, store, symbols=[])
    await monitor.run()  # 대상이 없으면 바로 끝난다
    assert broker.orders == []


@pytest.mark.parametrize("hour,minute", [(8, 59), (15, 30)])
async def test_no_order_outside_regular_session(store, hour, minute):
    broker = FakeBroker(FULL_EXIT)
    monitor, _ = _monitor(broker, store)
    await monitor.check_once(NOW.replace(hour=hour, minute=minute))
    assert broker.orders == []


async def test_stale_candle_is_not_traded(store):
    """거래정지 등으로 당일 봉이 없으면 어제 봉으로 판단하지 않는다."""
    broker = FakeBroker()
    broker.candles = _candles(FULL_EXIT, NOW - timedelta(days=1))
    monitor, _ = _monitor(broker, store)
    await monitor.check_once(NOW)
    assert broker.orders == []


async def test_us_session_after_kst_midnight(store):
    """KST 자정 이후의 미국 장은 전 영업일 세션이며 거래일은 현지 날짜다."""
    broker = FakeBroker(PARTIAL_40, market=Market.OVERSEAS)
    broker.candles = _candles(PARTIAL_40, NOW.replace(hour=0) + timedelta(hours=14))
    for i, c in enumerate(broker.candles):  # Toss 미국 일봉은 현지 자정 = 14:00 KST
        broker.candles[i] = TossCandle(**{**c.__dict__, "timestamp": c.timestamp + timedelta(hours=14)})
    monitor, _ = _monitor(broker, store)
    await monitor.check_once(datetime(2026, 12, 31, 1, 0, tzinfo=KST))
    assert broker.orders[0].market == Market.OVERSEAS
    assert await store.get_partial_sell_date(SYM) == "2026-12-30"


async def test_one_failing_symbol_does_not_block_others_and_alerts_once(store):
    broker = FakeBroker(HOLD)
    broker.holdings = {"BROKEN": 1, SYM: 100}
    broker.broken_symbols = {"BROKEN"}
    monitor, events = _monitor(broker, store)
    for _ in range(4):
        await monitor.check_once(NOW)
    assert _types(events) == [EventType.ERROR]

    broker.candles = _candles(FULL_EXIT)
    await monitor.check_once(NOW)
    assert [o.symbol for o in broker.orders] == [SYM]
