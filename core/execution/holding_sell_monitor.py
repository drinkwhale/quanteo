"""
HoldingSellMonitor — 보유 종목의 매도 시그널을 실제 주문으로 연결한다.

흐름: 보유 잔고 → 일봉 → 매도 판단 → Signal → RiskManager.evaluate() → OrderExecutor.submit()

--with-trading일 때만 시작하며, 설정(trading.auto_sell_symbols)에서 허용한 종목만 다룬다.
매수 주문은 만들지 않는다. SIGNAL 이벤트는 알림·대시보드용이고 주문은 이 모듈이 직접
제출하므로, SIGNAL을 구독해 주문을 내는 코드를 추가하면 같은 매도가 두 번 나간다.

같은 주식을 두 번 팔지 않기 위한 장치:
- 종목을 한 번에 하나씩 순서대로 처리한다.
- 주문 직전에 브로커의 미체결 매도와 매도 가능 수량을 확인한다. 로컬 orders는 타임아웃된
  주문을 rejected로 적기 때문에 기준으로 쓰지 않는다.
- 분할 매도는 제출 전에 거래일을 DB에 기록하고, 브로커가 명확히 거절했을 때만 지운다.
  결과를 알 수 없으면(타임아웃 등) 접수된 것으로 본다.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Literal, Protocol
from zoneinfo import ZoneInfo

from core.adapters.models import BalanceInfo, BalanceItem
from core.adapters.toss.models import KrMarketCalendar, TossCandle, TossOrder, UsMarketCalendar
from core.config.settings import Market
from core.events.bus import EventBus
from core.events.types import Event, EventType
from core.execution.executor import OrderExecutor, is_definite_rejection
from core.marketdata.models import Candle
from core.risk.manager import RiskManager
from core.risk.models import Portfolio, Position, Rejection
from core.store.db import StateStore
from core.strategy.base import Signal, SignalSide
from core.strategy.plugins.bbc_sell import DailySellDecision, evaluate_daily_sell

logger = logging.getLogger(__name__)

_SOURCE = "holding-sell"
_KST = timezone(timedelta(hours=9))
_US_EASTERN = ZoneInfo("America/New_York")
_CANDLE_COUNT = 60  # 20일 이동평균에 충분한 일봉 수
_FAILURE_ALERT_THRESHOLD = 3


class _RestClient(Protocol):
    async def get_balance(self, symbol: str | None = None) -> BalanceInfo: ...
    async def get_candles(
        self, symbol: str, interval: Literal["1m", "1d"], count: int = 100
    ) -> list[TossCandle]: ...
    async def get_sellable_quantity(self, symbol: str) -> int: ...
    async def list_orders(
        self, status: Literal["OPEN", "CLOSED"], symbol: str | None = None
    ) -> tuple[list[TossOrder], str | None]: ...
    async def get_market_calendar_kr(self) -> KrMarketCalendar: ...
    async def get_market_calendar_us(self) -> UsMarketCalendar: ...


def _exchange_date(moment: datetime, market: Market) -> str:
    """거래소 현지 날짜. 미국 장은 KST 자정을 넘기므로 현지 시각으로 센다."""
    tz = _US_EASTERN if market == Market.OVERSEAS else _KST
    return moment.astimezone(tz).date().isoformat()


class HoldingSellMonitor:
    """보유 종목을 주기적으로 확인해 매도 주문을 낸다.

    Args:
        rest_client: 잔고·일봉·미체결 주문·장 운영시간을 조회하는 브로커 클라이언트.
        risk: 모든 주문이 거치는 RiskManager.
        executor: 주문을 제출하는 OrderExecutor.
        store: 분할 매도 거래일을 저장하는 StateStore.
        bus: 시그널·거부·오류를 알리는 EventBus.
        symbols: 자동 매도를 허용할 종목. "all"이면 보유 종목 전체.
        poll_interval: 확인 주기(초).
        retry_interval: 주문을 시도한 종목을 다시 평가하기까지의 시간(초).
            조건이 유지되는 동안 주기마다 주문과 알림이 반복되지 않게 한다.
    """

    def __init__(
        self,
        rest_client: _RestClient,
        risk: RiskManager,
        executor: OrderExecutor,
        store: StateStore,
        bus: EventBus,
        symbols: list[str] | Literal["all"],
        poll_interval: float = 60.0,
        retry_interval: float = 600.0,
    ) -> None:
        self._rest = rest_client
        self._risk = risk
        self._executor = executor
        self._store = store
        self._bus = bus
        self._symbols = symbols
        self._poll_interval = poll_interval
        self._retry_interval = retry_interval
        self._retry_at: dict[str, float] = {}
        self._failures: dict[str, int] = {}

    async def run(self) -> None:
        """취소될 때까지 주기적으로 확인한다."""
        logger.info("보유 종목 매도 감시 시작 (대상=%s)", self._symbols or "없음")
        if not self._symbols:
            logger.warning("trading.auto_sell_symbols가 비어 있어 자동 매도를 하지 않습니다")
            return

        while True:
            try:
                await self.check_once()
                self._failures.pop("", None)
            except Exception as exc:
                self._record_failure("", exc)
            await asyncio.sleep(self._poll_interval)

    async def check_once(self, now: datetime | None = None) -> None:
        """정규장이 열린 시장의 보유 종목을 한 번씩 평가한다."""
        now = now or datetime.now(_KST)
        balance = await self._rest.get_balance()
        holdings = [
            item
            for item in balance.items
            if item.qty >= 1 and (self._symbols == "all" or item.symbol in self._symbols)
        ]
        open_markets: set[Market] = set()
        for market in {item.market for item in holdings}:
            try:
                if await self._is_open(market, now):
                    open_markets.add(market)
                self._failures.pop(market.value, None)
            except Exception as exc:
                # 한 시장의 조회 실패가 다른 시장의 청산을 막지 않게 한다.
                self._record_failure(market.value, exc)

        for item in holdings:
            if item.market not in open_markets:
                continue
            if time.monotonic() < self._retry_at.get(item.symbol, 0.0):
                continue
            try:
                await self._check_holding(item, now)
                self._failures.pop(item.symbol, None)
            except Exception as exc:
                # 한 종목의 실패가 다른 종목의 청산을 막지 않게 한다.
                self._record_failure(item.symbol, exc)

    # ------------------------------------------------------------------
    # 내부
    # ------------------------------------------------------------------

    async def _is_open(self, market: Market, now: datetime) -> bool:
        """정규장 시간인지 확인한다."""
        if market == Market.OVERSEAS:
            us = await self._rest.get_market_calendar_us()
            # KST 자정 이후의 미국 장은 전 영업일 세션에 속한다.
            sessions = [
                (d.regular_open, d.regular_close) for d in (us.previous_business_day, us.today)
            ]
        else:
            kr = await self._rest.get_market_calendar_kr()
            sessions = [(kr.today.open_time, kr.today.close_time)]
        return any(
            datetime.fromisoformat(start) <= now < datetime.fromisoformat(end)
            for start, end in sessions
            if start and end
        )

    async def _check_holding(self, item: BalanceItem, now: datetime) -> None:
        candles = await self._load_daily_candles(item)
        trade_date = _exchange_date(now, item.market)
        if not candles or _exchange_date(candles[-1].timestamp, item.market) != trade_date:
            logger.debug("당일 일봉 없음 — 매도 판단 생략 (symbol=%s)", item.symbol)
            return

        decision = evaluate_daily_sell(candles)
        if decision is None:
            return
        is_partial = decision.sell_ratio < 1.0
        if is_partial and await self._store.get_partial_sell_date(item.symbol) == trade_date:
            return

        await self._sell(item, decision, candles[-1].close, trade_date if is_partial else None)

    async def _load_daily_candles(self, item: BalanceItem) -> list[Candle]:
        rows = await self._rest.get_candles(item.symbol, "1d", count=_CANDLE_COUNT)
        return [
            Candle(
                symbol=item.symbol,
                open=float(row.open_price),
                high=float(row.high_price),
                low=float(row.low_price),
                close=float(row.close_price),
                volume=row.volume,
                timestamp=row.timestamp,
                market=item.market.value,
            )
            for row in rows
        ]

    async def _sell(
        self,
        item: BalanceItem,
        decision: DailySellDecision,
        price: float,
        partial_date: str | None,
    ) -> None:
        """매도 시그널을 검증하고 주문한다. partial_date는 분할 매도일 때만 지정한다."""
        symbol = item.symbol
        open_orders, _ = await self._rest.list_orders(status="OPEN", symbol=symbol)
        if any(order.symbol == symbol and order.side == "SELL" for order in open_orders):
            logger.info("미체결 매도가 있어 추가 매도하지 않음 (symbol=%s)", symbol)
            return
        sellable = await self._rest.get_sellable_quantity(symbol)

        self._retry_at[symbol] = time.monotonic() + self._retry_interval
        signal = Signal(
            strategy=_SOURCE,
            symbol=symbol,
            side=SignalSide.SELL,
            qty=1,
            sell_ratio=decision.sell_ratio,
            price=price,
            reason=decision.reason,
            market=item.market.value,
        )
        self._publish(EventType.SIGNAL, signal)

        position = Position(symbol, item.market, int(item.qty), item.avg_price)
        result = self._risk.evaluate(signal, Portfolio({symbol: position}), sellable_qty=sellable)
        if isinstance(result, Rejection):
            logger.warning("매도 시그널 거부 (symbol=%s): %s", symbol, result.reason)
            self._publish(
                EventType.ORDER_REJECTED,
                {"symbol": symbol, "side": "sell", "reason": result.reason},
            )
            return

        if partial_date:
            await self._store.record_partial_sell(symbol, partial_date)
        try:
            await self._executor.submit(result)
        except Exception as exc:
            logger.exception("매도 주문 실패 (symbol=%s)", symbol)
            if is_definite_rejection(exc):
                # ORDER_REJECTED 알림은 executor가 보낸다.
                if partial_date:
                    await self._store.clear_partial_sell(symbol)
                return
            self._publish(
                EventType.ERROR,
                {
                    "source": _SOURCE,
                    "message": f"{symbol} 매도 주문의 접수 여부를 알 수 없습니다. "
                    f"Toss 앱에서 확인하세요 ({type(exc).__name__})",
                },
            )

    def _record_failure(self, symbol: str, exc: Exception) -> None:
        """연속 실패를 세고 기준에 도달하면 한 번 알린다.

        symbol에는 종목 코드나 시장 이름이 오며, 비면 전체 확인 실패다.
        """
        count = self._failures.get(symbol, 0) + 1
        self._failures[symbol] = count
        target = symbol or "보유 종목 전체"
        logger.error("매도 확인 실패 (%s, %d회 연속): %s", target, count, exc, exc_info=True)
        if count == _FAILURE_ALERT_THRESHOLD:
            self._publish(
                EventType.ERROR,
                {
                    "source": _SOURCE,
                    "message": f"{target}의 매도 조건을 {count}회 연속 확인하지 못했습니다: "
                    f"{exc or type(exc).__name__}",
                },
            )

    def _publish(self, event_type: EventType, payload: object) -> None:
        self._bus.publish_nowait(Event(type=event_type, payload=payload, source=_SOURCE))
