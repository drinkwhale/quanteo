"""전체 파이프라인 오케스트레이션 + 크론 등록.

Collector → Screener → Scorer → Ranker → BBC매수원칙판정 → AnalystAgent → Reporter
순서로 매 거래일 18:30 KST에 실행한다 (T067 InfoScheduler와 동일한 타임존 원칙).

18:30 실행 이유: pykrx 투자자별 순매수 데이터(외인/기관)는 장 마감 직후가 아니라
저녁 무렵 확정되므로, 15:40처럼 확정 전에 조회하면 foreign_institution_streak() 등
당일 수급 필드가 비어있거나 부정확할 수 있다. 확정 이후로 늦춰 정확한 값을 사용한다.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import pandas as pd
import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from screener.agents.analyst_agent import RankedStock, StockSummary
from screener.pipeline.bbc_timing import (
    assess_buy_principle,
    assess_sell_principle,
    candles_from_history,
)
from screener.pipeline.ranker import (
    earnings_surprise_flag,
    foreign_institution_streak,
    has_recent_disclosure,
    rank_top_n,
    volume_surge_ratio,
)
from screener.pipeline.scorer import (
    build_financial_features,
    calculate_weighted_score,
    score_cashflow,
    score_growth,
    score_profitability,
    score_stability,
    score_valuation,
)
from screener.pipeline.screener import (
    ScreenerConfig,
    compute_avg_trading_value_20d,
    filter_universe,
)

if TYPE_CHECKING:
    from core.store.db import StateStore
    from screener.agents.analyst_agent import AnalystAgent
    from screener.data.collectors.dart_client import DartClient
    from screener.data.collectors.pykrx_client import PykrxClient
    from screener.notify.telegram_reporter import ScreenerNotifier

logger = logging.getLogger(__name__)

KST = pytz.timezone("Asia/Seoul")

_MAX_RETRIES = 3
_INITIAL_RETRY_DELAY = 5.0  # 초

# 재무제표가 없는 종목이 이 비율을 넘으면 추천을 중단한다. 우선주·신규상장 등 일부 결측은 정상이다.
_MAX_MISSING_FINANCIALS = 0.3

# 매도 2원칙 발생 후 워치리스트에서 삭제하기까지의 거래일 수
_SELL_EXPIRE_TRADING_DAYS = 3


class DailyJob:
    """Stock Miner 일일 파이프라인.

    Args:
        pykrx_client: 시세·시총·수급 데이터 소스.
        dart_client: 재무제표·공시 데이터 소스.
        analyst_agent: LLM 요약 생성기.
        notifier: 리포트 발송기. None이면 Telegram 없이 실행(리포트·에러 알림 생략).
        screener_config: 유니버스 필터 설정 (T100).
        scoring_weights: 5축 가중치 (기본: 균등 20%).
        universe_top_n: 스코어링 후 유지할 랭킹 풀 크기 (스펙 5절, 30~50).
        report_top_n: 실제 발송·LLM 요약 대상 상위 종목 수 (기본 10, 비용 통제).
        store: 지정하면 상위 report_top_n 종목을 워치리스트에 자동 등록한다.
        watchlist_expire_days: 이 일수 동안 다시 추천되지 않은 종목은 워치리스트에서 제외 (1 이상).
    """

    def __init__(
        self,
        pykrx_client: PykrxClient,
        dart_client: DartClient,
        analyst_agent: AnalystAgent,
        notifier: ScreenerNotifier | None,
        screener_config: ScreenerConfig,
        scoring_weights: dict[str, float] | None = None,
        universe_top_n: int = 50,
        report_top_n: int = 10,
        store: StateStore | None = None,
        watchlist_expire_days: int = 7,
    ) -> None:
        if watchlist_expire_days < 1:
            # 0 이하면 방금 등록한 종목까지 전부 삭제된다.
            raise ValueError(
                f"watchlist_expire_days는 1 이상이어야 합니다: {watchlist_expire_days}"
            )
        self._pykrx = pykrx_client
        self._dart = dart_client
        self._analyst = analyst_agent
        self._notifier = notifier
        self._config = screener_config
        self._weights = scoring_weights
        self._universe_top_n = universe_top_n
        self._report_top_n = report_top_n
        self._store = store
        self._watchlist_expire_days = watchlist_expire_days
        # 가장 최근 실행에서 생성된 티커별 LLM 요약 — CallbackHandler "상세보기"가 참조.
        # 프로세스 메모리에만 유지되므로 재시작 후에는 당일 리포트를 다시 실행해야 채워진다.
        self.last_summaries: dict[str, StockSummary] = {}

    async def run(self, date: str | None = None) -> None:
        """파이프라인을 실행한다. 전체 실패 시 지수 백오프 3회 재시도 후 에러 알림."""
        date = date or datetime.now(tz=KST).strftime("%Y%m%d")
        delay = _INITIAL_RETRY_DELAY

        for attempt in range(_MAX_RETRIES):
            try:
                await self._run_once(date)
                return
            except Exception as exc:
                if attempt < _MAX_RETRIES - 1:
                    logger.warning(
                        "DailyJob 실행 실패, %.0fs 후 재시도 (%d/%d): %s",
                        delay,
                        attempt + 1,
                        _MAX_RETRIES,
                        exc,
                    )
                    await asyncio.sleep(delay)
                    delay *= 2
                else:
                    logger.error("DailyJob 파이프라인 3회 소진: %s", exc, exc_info=True)
                    if self._notifier is None:
                        return
                    await self._notifier.send_error_alert(
                        f"파이프라인 실패\n\n{date} Stock Miner 파이프라인이 "
                        f"3회 재시도 후 실패했습니다: {exc}"
                    )

    async def _run_once(self, date: str) -> None:
        logger.info("Stock Miner 파이프라인 시작: %s", date)

        # 1) Screener — 유니버스 필터
        # fetch_universe는 내부적으로 최대 7영업일 폴백을 이미 시도하므로, 그 뒤에도
        # 비어 있다면 실제 휴장일일 가능성은 사실상 없다(주중 7영업일 연속 휴장은
        # 없음) — KRX 응답 실패(로그인 차단 등)로 보고 예외로 올려 알림이 가도록 한다.
        universe = await self._pykrx.fetch_universe(date)
        if universe.empty:
            raise RuntimeError(
                f"유니버스 조회 결과가 비어 있습니다({date}) — KRX 응답 실패(로그인 차단 등) 의심, "
                "휴장일 폴백(최대 7영업일)까지 시도했으나 데이터 없음"
            )

        avg_trading_value = await compute_avg_trading_value_20d(self._pykrx, date)
        filtered = filter_universe(universe, self._config, avg_trading_value_20d=avg_trading_value)
        if filtered.empty:
            raise RuntimeError(
                f"필터 통과 종목이 없습니다({date}) — 필터 조건 또는 데이터 이상 의심"
            )

        tickers: list[str] = filtered["ticker"].tolist()

        # 2) Scorer — 재무제표 수집 + 5축 스코어
        statements = {}
        for ticker in tickers:
            statements[ticker] = await self._dart.fetch_financials(ticker)
        # 재무 점수 없이 뽑은 종목이 추천·워치리스트에 오르지 않도록 여기서 멈춘다 (run()이 재시도 후 알림).
        missing = sum(not s.years for s in statements.values())
        if missing > len(statements) * _MAX_MISSING_FINANCIALS:
            raise RuntimeError(
                f"DART 재무 데이터 누락 {missing}/{len(statements)}종목 — 추천·워치리스트 등록 중단"
            )
        features = build_financial_features(statements)
        merged = filtered.merge(features, on="ticker", how="left")

        scores = pd.DataFrame(
            {
                "growth": score_growth(merged),
                "profitability": score_profitability(merged),
                "cashflow": score_cashflow(merged),
                "stability": score_stability(merged),
                "valuation": score_valuation(merged),
            }
        )
        merged = pd.concat([merged, scores], axis=1)
        merged["weighted_score"] = calculate_weighted_score(scores, self._weights)

        # 3) Ranker — 필터 레이어(수급/기술/모멘텀) + 순위
        disclosures = {}
        for ticker in tickers:
            disclosures[ticker] = await self._dart.fetch_recent_disclosures(ticker)

        streak = await foreign_institution_streak(self._pykrx, tickers, date)
        surge = await volume_surge_ratio(self._pykrx, universe, date)
        merged = merged.merge(
            streak.rename("foreign_institution_streak"),
            left_on="ticker",
            right_index=True,
            how="left",
        )
        merged = merged.merge(
            surge.rename("volume_surge_ratio"), left_on="ticker", right_index=True, how="left"
        )
        merged["earnings_surprise_flag"] = merged["ticker"].map(earnings_surprise_flag(disclosures))
        merged["has_recent_disclosure"] = merged["ticker"].map(has_recent_disclosure(disclosures))

        ranked = rank_top_n(merged, top_n=self._universe_top_n)

        # 4) 박병창 매수 3원칙 판정 — 상위 report_top_n개만(비용/호출 통제).
        #    라이브 트레이딩과 동일한 core.strategy.plugins.bbc_buy.evaluate_buy()를
        #    일봉 히스토리에 재사용한다 (screener/pipeline/bbc_timing.py 참고).
        top_tickers = ranked.head(self._report_top_n)["ticker"].tolist()
        bbc_signals = {}
        for ticker in top_tickers:
            history = await self._pykrx.fetch_ohlcv_history(ticker, date)
            candles = candles_from_history(history, ticker)
            bbc_signals[ticker] = assess_buy_principle(candles)

        # 5) AnalystAgent — 상위 report_top_n개만 LLM 요약 (비용 통제 + Batches API 50% 할인)
        batch_items = [
            (
                RankedStock.from_row(row),
                disclosures.get(row["ticker"], []),
                bbc_signals.get(row["ticker"]),
            )
            for _, row in ranked.head(self._report_top_n).iterrows()
        ]
        summaries: dict[str, StockSummary] = await self._analyst.summarize_batch(batch_items)
        self.last_summaries = summaries

        # 6) 워치리스트 자동 등록 — Telegram 발송보다 먼저 해서 발송 실패와 무관하게 남긴다.
        #    이름·스코어는 랭킹 결과에서 가져와 LLM 요약 누락과도 무관하게 한다.
        if self._store is not None:
            await self._store.clear_watchlist_bbc()
            for stock, _, bbc_signal in batch_items:
                # BBC는 탈락 기준이 아니라 대시보드 표시·정렬용 — 충족 시에만 키를 넣는다.
                snapshot = dict(stock.score_breakdown)
                if bbc_signal is not None:
                    snapshot["bbc_principle"] = bbc_signal.principle
                await self._store.upsert_watchlist(
                    symbol=stock.ticker, name=stock.name, score_snapshot=snapshot
                )
            # upsert가 added_at을 갱신하므로, 오래된 added_at = 그 기간 동안 다시 추천되지 않음.
            pruned = await self._store.prune_watchlist(
                older_than=datetime.now(tz=KST) - timedelta(days=self._watchlist_expire_days)
            )
            logger.info(
                "워치리스트 자동 등록: %d종목, %d일 미추천 제외: %d종목",
                len(batch_items),
                self._watchlist_expire_days,
                pruned,
            )
            await self._expire_sold_watchlist(self._store, date)

        # 7) Reporter
        if self._notifier is not None:
            await self._notifier.send_daily_report_with_summaries(
                ranked, summaries, top_n=self._report_top_n
            )
        logger.info(
            "Stock Miner 파이프라인 완료: %s (필터 %d개 → 랭킹 %d개)",
            date,
            len(filtered),
            len(ranked),
        )

    async def _expire_sold_watchlist(self, store: StateStore, date: str) -> None:
        """매도 2원칙이 발생한 종목을 기록하고, 3거래일이 지나면 워치리스트에서 삭제한다.

        거래일은 발생일 이후 일봉 개수로 센다 — 주말·공휴일은 일봉이 없어 자연히 빠진다.
        발생 후 다시 추천되어도 기록은 유지되며, 삭제된 뒤 추천되면 새로 등록된다.
        """
        for entry in await store.get_watchlist():
            # 한 종목의 시세 조회 실패가 나머지 종목과 리포트를 막지 않게 한다. 다음 실행 때 다시 본다.
            try:
                history = await self._pykrx.fetch_ohlcv_history(entry.symbol, date)
                candles = candles_from_history(history, entry.symbol)
                if entry.sell_signal_date is None:
                    signal = assess_sell_principle(candles)
                    if signal is not None and signal.principle == 2:
                        day = candles[-1].timestamp.date().isoformat()
                        await store.set_watchlist_sell_signal(entry.symbol, day)
                        logger.info("워치리스트 매도 2원칙 발생: %s (%s)", entry.symbol, day)
                    continue

                elapsed = sum(
                    c.timestamp.date().isoformat() > entry.sell_signal_date for c in candles
                )
                if elapsed >= _SELL_EXPIRE_TRADING_DAYS:
                    await store.delete_watchlist(entry.symbol)
                    logger.info(
                        "워치리스트 삭제: %s (매도 2원칙 %s 이후 %d거래일)",
                        entry.symbol,
                        entry.sell_signal_date,
                        elapsed,
                    )
            except Exception as exc:
                logger.warning("워치리스트 매도 원칙 확인 실패(%s): %s", entry.symbol, exc)


class DailyJobScheduler:
    """평일 18:30 KST 크론 등록 (T067 InfoScheduler와 동일한 타임존/misfire 원칙).

    15:40이 아닌 18:30인 이유는 daily_job 모듈 docstring 참고 — pykrx 투자자별
    순매수 데이터의 당일 확정 시점을 확보하기 위함.
    """

    def __init__(self, job: DailyJob) -> None:
        self._job = job
        self._scheduler = AsyncIOScheduler(timezone="Asia/Seoul")
        self._scheduler.add_job(
            self._run_job,
            CronTrigger(hour=18, minute=30, day_of_week="mon-fri", timezone="Asia/Seoul"),
            id="stock_miner_daily_job",
            misfire_grace_time=300,
            coalesce=True,
        )

    async def _run_job(self) -> None:
        try:
            await self._job.run()
        except Exception as exc:  # pragma: no cover - run()이 이미 재시도·알림 처리
            logger.error("DailyJobScheduler: 예기치 못한 예외: %s", exc, exc_info=True)

    def start(self) -> None:
        self._scheduler.start()
        logger.info("DailyJobScheduler 시작 (평일 18:30 KST)")

    def stop(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)
            logger.info("DailyJobScheduler 종료")

    @property
    def scheduler(self) -> AsyncIOScheduler:
        return self._scheduler
