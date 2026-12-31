"""POST /backtest/run, GET /backtest/results/{run_id}, GET /backtest/status/{run_id}."""

from __future__ import annotations

import json
import logging
import math
import sqlite3
import uuid
from dataclasses import asdict
from datetime import UTC, date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from core.adapters.toss.rest import TossRestClient
from core.api.deps import ContainerDep
from core.api.routes.candles import _validate_symbol
from core.backtest.engine import BacktestEngine
from core.backtest.metrics import calculate_metrics
from core.backtest.toss_data_source import TossBacktestDataSource
from core.marketdata.symbol_search import resolve_symbol
from core.strategy.base import SignalSide
from core.strategy.plugins.ma_cross import MACrossStrategy

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/backtest", tags=["백테스트"])

# 백테스트 결과 저장 DB
_DB_PATH = Path.home() / ".quanteo" / "backtest_runs.db"
_KST = timezone(timedelta(hours=9))
_INITIAL_CAPITAL = 10_000_000


class BacktestError(Exception):
    """사용자에게 메시지를 그대로 보여줄 수 있는 백테스트 실패."""


# ============================================================================
# DB 초기화
# ============================================================================


def _get_conn() -> sqlite3.Connection:
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(_DB_PATH), check_same_thread=False)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS backtest_runs (
            run_id TEXT PRIMARY KEY,
            symbol TEXT NOT NULL,
            start_date TEXT,
            end_date TEXT,
            status TEXT NOT NULL DEFAULT 'running',
            created_at TEXT NOT NULL,
            completed_at TEXT,
            result_json TEXT,
            error_msg TEXT
        )
        """
    )
    conn.commit()
    return conn


# ============================================================================
# 요청/응답 모델
# ============================================================================


class MACrossParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fast_period: int = Field(5, ge=1)
    slow_period: int = Field(20, ge=2, le=200)


class BacktestRunRequest(BaseModel):
    symbol: str = Field(max_length=50)  # 종목코드 또는 종목명
    start_date: date | None = None  # 생략 시 종료일 1년 전
    end_date: date | None = None  # 생략 시 오늘
    strategy_params: MACrossParams = MACrossParams()


class BacktestRunResponse(BaseModel):
    run_id: str
    status: str
    symbol: str  # 실제로 조회한 종목코드
    name: str | None = None  # 이름을 확인하지 않고 코드로 조회했으면 null


class BacktestStatusResponse(BaseModel):
    run_id: str
    status: str  # "running" | "completed" | "failed"
    created_at: str
    completed_at: str | None = None
    error_msg: str | None = None


class BacktestResultResponse(BaseModel):
    run_id: str
    status: str
    metrics: dict[str, Any] | None = None
    trades_count: int = 0
    equity_curve: list[float] = []
    unfilled_signals_count: int = 0
    start_date: str | None = None  # 실제로 계산에 쓴 첫 봉·마지막 봉 날짜
    end_date: str | None = None
    open_position: bool = False


# ============================================================================
# 엔드포인트
# ============================================================================


@router.post("/run", response_model=BacktestRunResponse, status_code=202)
async def run_backtest(
    req: BacktestRunRequest,
    background_tasks: BackgroundTasks,
    container: ContainerDep,
) -> BacktestRunResponse:
    """이동평균 교차 전략 백테스트를 비동기로 실행한다.

    요청 즉시 run_id를 반환하고, 백그라운드에서 실행한다.
    결과는 GET /backtest/results/{run_id}로 조회한다.
    """
    if container.broker is None:
        raise HTTPException(status_code=503, detail="브로커 어댑터가 초기화되지 않았습니다.")
    req.end_date = req.end_date or datetime.now(_KST).date()
    req.start_date = req.start_date or req.end_date - timedelta(days=365)
    if req.start_date >= req.end_date:
        raise HTTPException(status_code=400, detail="시작일은 종료일보다 빨라야 합니다.")
    try:
        symbol, name = await resolve_symbol(req.symbol)
        req.symbol = _validate_symbol(symbol)
        strategy = MACrossStrategy(
            req.symbol,
            fast_period=req.strategy_params.fast_period,
            slow_period=req.strategy_params.slow_period,
            qty=_INITIAL_CAPITAL,  # 엔진이 살 수 있는 만큼으로 줄인다 → 전액 매수·전량 매도
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    run_id = str(uuid.uuid4())
    now = datetime.now(UTC).isoformat()

    conn = _get_conn()
    try:
        conn.execute(
            "INSERT INTO backtest_runs (run_id, symbol, start_date, end_date, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, req.symbol, req.start_date.isoformat(), req.end_date.isoformat(), "running", now),
        )
        conn.commit()
    finally:
        conn.close()

    background_tasks.add_task(_run_backtest_task, run_id, container.broker, req, strategy)

    return BacktestRunResponse(run_id=run_id, status="running", symbol=req.symbol, name=name)


def _unconfirmed_from(now: datetime) -> datetime:
    """아직 확정되지 않은 봉이 시작되는 날의 KST 자정.

    미국 정규장은 다음 날 06시(KST)까지 열리므로 07시 전에는 전날 봉도 미확정으로 본다.
    """
    return datetime.combine((now.astimezone(_KST) - timedelta(hours=7)).date(), time(), tzinfo=_KST)


async def _simulate(
    broker: TossRestClient, req: BacktestRunRequest, strategy: MACrossStrategy
) -> dict[str, Any]:
    """일봉을 받아 이동평균 교차 전략을 돌리고 결과를 JSON으로 저장할 수 있는 형태로 반환한다."""
    start = datetime.combine(req.start_date, time(), tzinfo=_KST)
    # 종료일을 포함하되, 아직 확정되지 않은 봉은 뺀다
    end = min(
        datetime.combine(req.end_date, time(), tzinfo=_KST) + timedelta(days=1),
        _unconfirmed_from(datetime.now(_KST)),
    )
    # 시작일부터 지표가 나오도록 이전 거래일을 더 받는다 (주말·연휴를 고려해 2배 + 15일)
    lookback = timedelta(days=req.strategy_params.slow_period * 2 + 15)

    source = TossBacktestDataSource(broker, cache_db_path=_DB_PATH.parent / "backtest_cache.db")
    try:
        # before가 해당 시각의 봉을 포함하므로 자정 직전까지만 요청한다
        candles = await source.fetch_range(
            req.symbol, "1d", start - lookback, end - timedelta(seconds=1)
        )
    except Exception as e:
        raise BacktestError("일봉 조회에 실패했습니다. 종목코드를 확인하거나 잠시 후 다시 시도해 주세요.") from e
    finally:
        source.close()

    # 거래정지일은 시가가 0원으로 올 수 있어 체결 가격으로 쓸 수 없다
    tradable = [c for c in candles if c.open > 0]
    if len(tradable) < len(candles):
        logger.warning(
            "시가 0원 봉 제외: symbol=%s %d/%d개", req.symbol, len(candles) - len(tradable), len(candles)
        )
    history = [c for c in tradable if c.timestamp < start]
    period = [c for c in tradable if c.timestamp >= start]
    if len(period) < 2 or len(tradable) <= req.strategy_params.slow_period:
        raise BacktestError("해당 기간의 일봉이 부족합니다. 종목코드와 기간을 확인해 주세요.")

    result = BacktestEngine(strategy, source, initial_capital=_INITIAL_CAPITAL).run(
        req.symbol, period, history=history
    )
    metrics = asdict(calculate_metrics(result))
    if not math.isfinite(metrics["profit_loss_ratio"]):
        metrics["profit_loss_ratio"] = None  # 손실 거래 없음 — JSON은 무한대를 담지 못한다
    if not any(t.side == SignalSide.SELL for t in result.trades):
        metrics["win_rate"] = None  # 청산된 거래가 없어 승패를 알 수 없다
    return {
        "metrics": metrics,
        "start_date": period[0].timestamp.astimezone(_KST).date().isoformat(),
        "end_date": period[-1].timestamp.astimezone(_KST).date().isoformat(),
        # 전액 매수·전량 매도라 마지막 체결이 매수면 보유 중이다
        "open_position": bool(result.trades) and result.trades[-1].side == SignalSide.BUY,
        "trades_count": len(result.trades),
        "equity_curve": result.equity_curve,
        "unfilled_signals_count": len(result.unfilled_signals),
    }


async def _run_backtest_task(
    run_id: str, broker: TossRestClient, req: BacktestRunRequest, strategy: MACrossStrategy
) -> None:
    """백그라운드 백테스트 실행."""
    result_json: str | None = None
    error_msg: str | None = None
    try:
        result_json = json.dumps(await _simulate(broker, req, strategy))
        logger.info("백테스트 완료: run_id=%s", run_id)
    except Exception as e:
        logger.exception("백테스트 실패: run_id=%s", run_id)
        error_msg = str(e) if isinstance(e, BacktestError) else "백테스트 실행 중 오류가 발생했습니다."

    conn = _get_conn()
    try:
        conn.execute(
            "UPDATE backtest_runs SET status=?, completed_at=?, result_json=?, error_msg=? WHERE run_id=?",
            (
                "failed" if error_msg else "completed",
                datetime.now(UTC).isoformat(),
                result_json,
                error_msg,
                run_id,
            ),
        )
        conn.commit()
    finally:
        conn.close()


@router.get("/status/{run_id}", response_model=BacktestStatusResponse)
async def get_backtest_status(run_id: str) -> BacktestStatusResponse:
    """백테스트 실행 상태를 조회한다."""
    conn = _get_conn()
    try:
        row = conn.execute(
            "SELECT run_id, status, created_at, completed_at, error_msg FROM backtest_runs WHERE run_id=?",
            (run_id,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        raise HTTPException(status_code=404, detail=f"run_id {run_id} 없음")

    return BacktestStatusResponse(
        run_id=row[0],
        status=row[1],
        created_at=row[2],
        completed_at=row[3],
        error_msg=row[4],
    )


@router.get("/results/{run_id}", response_model=BacktestResultResponse)
async def get_backtest_results(run_id: str) -> BacktestResultResponse:
    """백테스트 결과를 조회한다."""
    conn = _get_conn()
    try:
        row = conn.execute(
            "SELECT run_id, status, result_json, error_msg FROM backtest_runs WHERE run_id=?",
            (run_id,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        raise HTTPException(status_code=404, detail=f"run_id {run_id} 없음")

    run_id_val, status, result_json, error_msg = row

    if status == "running":
        return BacktestResultResponse(run_id=run_id_val, status="running")

    if status == "failed":
        raise HTTPException(status_code=500, detail=f"백테스트 실패: {error_msg}")

    if result_json is None:
        return BacktestResultResponse(run_id=run_id_val, status="completed")

    data = json.loads(result_json)
    return BacktestResultResponse(
        run_id=run_id_val,
        status="completed",
        metrics=data.get("metrics"),
        trades_count=data.get("trades_count", 0),
        equity_curve=data.get("equity_curve", []),
        unfilled_signals_count=data.get("unfilled_signals_count", 0),
        start_date=data.get("start_date"),
        end_date=data.get("end_date"),
        open_position=data.get("open_position", False),
    )
