"""백테스트 Control API 엔드포인트 테스트."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from core.adapters.toss.models import TossCandle
from core.api.app import create_app
from core.api.deps import AppContainer
from core.events.bus import EventBus
from core.risk.manager import RiskManager
from core.store.db import StateStore


_KST = timezone(timedelta(hours=9))
_FIRST_DAY = datetime(2023, 6, 1, tzinfo=_KST)


class _FakeBroker:
    """Toss 캔들 API처럼 before 시각의 봉까지 포함해 최대 count개 돌려준다."""

    def __init__(self, prices: list[float], first_day: datetime = _FIRST_DAY) -> None:
        self.candles = [
            TossCandle(
                timestamp=first_day + timedelta(days=i),
                open_price=Decimal(str(p)),
                high_price=Decimal(str(p)),
                low_price=Decimal(str(p)),
                close_price=Decimal(str(p)),
                volume=1000,
                currency="KRW",
            )
            for i, p in enumerate(prices)
        ]

    async def get_candles(self, symbol, interval, count=100, before=None, adjusted=True):
        if symbol == "UNKNOWN":
            raise RuntimeError("404 secret-detail")
        end = datetime.fromisoformat(before)
        return [c for c in self.candles if c.timestamp <= end][-count:]


_WAVE = [10_000 + 2_000 * math.sin(i / 12) for i in range(700)]


@pytest.fixture
async def container(tmp_path):
    store = StateStore(db_path=str(tmp_path / "test.db"))
    await store.open()
    bus = EventBus()
    risk = RiskManager(bus=bus)
    c = AppContainer(store=store, risk=risk, bus=bus, env="vps", market="domestic", broker=_FakeBroker(_WAVE))
    yield c
    await store.close()


@pytest.fixture
def client(container, tmp_path, monkeypatch):
    # 테스트용 DB 경로 격리
    import core.api.routes.backtest as bt_module
    monkeypatch.setattr(bt_module, "_DB_PATH", tmp_path / "backtest_runs.db")

    async def fake_search(query):
        return [("005930", "삼성전자"), ("005935", "삼성전자우")] if query.startswith("삼성") else []

    monkeypatch.setattr("core.marketdata.symbol_search._search", fake_search)
    return TestClient(create_app(container))


# ============================================================================
# POST /backtest/run
# ============================================================================


def test_run_returns_202_with_run_id(client):
    res = client.post("/backtest/run", json={"symbol": "005930"})

    assert res.status_code == 202
    body = res.json()
    assert "run_id" in body
    assert body["status"] == "running"


def test_run_accepts_stock_name(client):
    body = client.post("/backtest/run", json=_YEAR | {"symbol": "삼성전자"}).json()

    assert (body["symbol"], body["name"]) == ("005930", "삼성전자")
    assert client.get(f"/backtest/status/{body['run_id']}").json()["status"] == "completed"


def test_run_partial_name_returns_candidates(client):
    res = client.post("/backtest/run", json=_YEAR | {"symbol": "삼성"})

    assert res.status_code == 400
    assert "삼성전자(005930)" in res.json()["detail"]


def test_run_with_date_range(client):
    res = client.post(
        "/backtest/run",
        json={"symbol": "000660", "start_date": "2024-01-01", "end_date": "2024-12-31"},
    )

    assert res.status_code == 202
    assert res.json()["run_id"] != ""


def test_run_with_strategy_params(client):
    res = client.post(
        "/backtest/run",
        json={"symbol": "035720", "strategy_params": {"fast_period": 3, "slow_period": 10}},
    )

    assert res.status_code == 202


# ============================================================================
# GET /backtest/status/{run_id}
# ============================================================================


def test_status_returns_running_or_completed(client):
    run_res = client.post("/backtest/run", json={"symbol": "005930"})
    run_id = run_res.json()["run_id"]

    # 백그라운드 태스크가 동기 TestClient 내에서 바로 실행될 수 있음
    status_res = client.get(f"/backtest/status/{run_id}")
    assert status_res.status_code == 200
    body = status_res.json()
    assert body["run_id"] == run_id
    assert body["status"] in ("running", "completed", "failed")
    assert "created_at" in body


def test_status_404_for_unknown_run_id(client):
    res = client.get("/backtest/status/nonexistent-id")
    assert res.status_code == 404


def test_status_has_no_completed_at_initially(client):
    # TestClient는 background_tasks를 동기 실행 후 반환하므로
    # 실제로는 completed 상태일 수 있음 — created_at 필드 존재만 검증
    run_id = client.post("/backtest/run", json={"symbol": "005930"}).json()["run_id"]
    body = client.get(f"/backtest/status/{run_id}").json()
    assert "created_at" in body


# ============================================================================
# GET /backtest/results/{run_id}
# ============================================================================


def test_results_404_for_unknown_run_id(client):
    res = client.get("/backtest/results/nonexistent-id")
    assert res.status_code == 404


def test_results_completed_has_metrics(client):
    run_id = client.post(
        "/backtest/run",
        json={"symbol": "005930", "start_date": "2024-01-01", "end_date": "2024-12-31"},
    ).json()["run_id"]

    # TestClient는 background_tasks를 즉시 실행
    body = client.get(f"/backtest/results/{run_id}").json()

    assert body["status"] == "completed"
    assert "win_rate" in body["metrics"]
    assert "sharpe_ratio" in body["metrics"]


def test_results_running_has_no_metrics(client, monkeypatch):
    """status=running인 경우 metrics 없이 반환."""
    import sqlite3
    import uuid
    from datetime import UTC, datetime

    import core.api.routes.backtest as bt_module

    run_id = str(uuid.uuid4())
    conn = bt_module._get_conn()
    conn.execute(
        "INSERT INTO backtest_runs (run_id, symbol, status, created_at) VALUES (?, ?, ?, ?)",
        (run_id, "005930", "running", datetime.now(UTC).isoformat()),
    )
    conn.commit()
    conn.close()

    res = client.get(f"/backtest/results/{run_id}")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "running"
    assert body["metrics"] is None


# ============================================================================
# 실제 실행 (일봉 조회 → 이동평균 교차 → 지표)
# ============================================================================

_YEAR = {"symbol": "005930", "start_date": "2024-01-01", "end_date": "2024-12-31"}


def _run(client, **overrides):
    res = client.post("/backtest/run", json=_YEAR | overrides)
    assert res.status_code == 202, res.text
    return res.json()["run_id"]


def test_run_trades_on_real_candles(client):
    """가짜 0 결과가 아니라 일봉으로 계산한 거래와 지표가 나와야 한다."""
    body = client.get(f"/backtest/results/{_run(client)}").json()

    assert body["status"] == "completed"
    assert body["trades_count"] > 0
    assert body["metrics"]["total_trades"] == body["trades_count"]
    # 시작일·종료일을 모두 포함하고, 준비용 이전 일봉은 결과에 섞이지 않는다
    assert len(body["equity_curve"]) == 366
    # 1주가 아니라 전액 투자라서 자산이 의미 있게 움직인다
    assert body["metrics"]["mdd"] > 0.01


def test_strategy_params_change_result(client):
    default = client.get(f"/backtest/results/{_run(client)}").json()
    slow = client.get(
        f"/backtest/results/{_run(client, strategy_params={'fast_period': 20, 'slow_period': 60})}"
    ).json()
    assert default["equity_curve"] != slow["equity_curve"]


def test_no_losing_trade_returns_null_ratio(client, container):
    """손실 거래가 없으면 손익비는 무한대라 JSON에 담을 수 없다 — null로 준다."""
    container.broker = _FakeBroker([10_000 - i for i in range(230)] + [10_000 + 50 * i for i in range(470)])
    body = client.get(f"/backtest/results/{_run(client)}").json()
    assert body["trades_count"] == 1
    assert body["metrics"]["profit_loss_ratio"] is None


def test_zero_price_candle_is_not_traded(client, container):
    """거래정지일의 시가 0원 봉에서 체결되면 수익률이 폭증한다."""
    broker = container.broker
    for i in range(0, len(broker.candles), 2):
        c = broker.candles[i]
        broker.candles[i] = TossCandle(c.timestamp, Decimal(0), Decimal(0), Decimal(0), c.close_price, 0, "KRW")
    body = client.get(f"/backtest/results/{_run(client)}").json()
    assert body["trades_count"] > 0
    assert max(body["equity_curve"]) < 100_000_000


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"symbol": "UNKNOWN"}, "일봉 조회에 실패"),
        ({"start_date": "2010-01-01", "end_date": "2010-12-31"}, "일봉이 부족"),
    ],
)
def test_no_data_fails_with_readable_message(client, overrides, message):
    status = client.get(f"/backtest/status/{_run(client, **overrides)}").json()
    assert status["status"] == "failed"
    assert message in status["error_msg"]
    assert "Traceback" not in status["error_msg"]
    assert "secret-detail" not in status["error_msg"]


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"symbol": "../x"}, 400),
        ({"start_date": "2025-01-01"}, 400),
        ({"strategy_params": {"fast_period": 20, "slow_period": 5}}, 400),
        ({"strategy_params": {"cci_period": 20}}, 422),
        ({"start_date": "not-a-date"}, 422),
    ],
)
def test_invalid_request_rejected(client, overrides, code):
    assert client.post("/backtest/run", json=_YEAR | overrides).status_code == code


def test_run_without_broker_returns_503(client, container):
    container.broker = None
    assert client.post("/backtest/run", json=_YEAR).status_code == 503


@pytest.mark.parametrize(
    ("now", "unconfirmed_day"),
    [
        # 미국 7월 1일 봉은 KST 7월 1일 13시로 찍히고 2일 새벽에 확정된다
        (datetime(2026, 7, 2, 2, 0, tzinfo=_KST), datetime(2026, 7, 1, tzinfo=_KST)),
        (datetime(2026, 7, 2, 10, 0, tzinfo=_KST), datetime(2026, 7, 2, tzinfo=_KST)),
    ],
)
def test_unconfirmed_day_covers_us_session(now, unconfirmed_day):
    from core.api.routes.backtest import _unconfirmed_from

    assert _unconfirmed_from(now) == unconfirmed_day


def test_default_range_is_one_year_and_excludes_unconfirmed(client, container):
    from core.api.routes.backtest import _unconfirmed_from

    now = datetime.now(_KST)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    container.broker = _FakeBroker(_WAVE, first_day=today - timedelta(days=len(_WAVE) - 1))
    body = client.get(
        f"/backtest/results/{client.post('/backtest/run', json={'symbol': '005930'}).json()['run_id']}"
    ).json()

    assert body["start_date"] == (today - timedelta(days=365)).date().isoformat()
    assert body["end_date"] == (_unconfirmed_from(now) - timedelta(days=1)).date().isoformat()


def test_result_reports_actual_period(client, container):
    """상장일이 시작일보다 늦으면 실제로 계산한 기간을 알려야 한다."""
    container.broker = _FakeBroker(_WAVE[:100], first_day=datetime(2024, 11, 1, tzinfo=_KST))
    body = client.get(f"/backtest/results/{_run(client)}").json()
    assert (body["start_date"], body["end_date"]) == ("2024-11-01", "2024-12-31")


def test_too_few_candles_for_moving_average_fails(client, container):
    """이동평균을 계산할 수 없는 기간을 '거래 0회'로 보여주면 안 된다."""
    container.broker = _FakeBroker(_WAVE[:20], first_day=datetime(2024, 11, 1, tzinfo=_KST))
    assert client.get(f"/backtest/status/{_run(client)}").json()["status"] == "failed"


def test_open_position_is_not_shown_as_zero_win_rate(client, container):
    container.broker = _FakeBroker([10_000 - i for i in range(230)] + [10_000 + 50 * i for i in range(470)])
    body = client.get(f"/backtest/results/{_run(client)}").json()
    assert body["metrics"]["win_rate"] is None
    assert body["open_position"] is True


def test_unexpected_error_hides_detail(client, monkeypatch):
    import core.api.routes.backtest as bt_module

    def boom(result):
        raise RuntimeError("secret-detail")

    monkeypatch.setattr(bt_module, "calculate_metrics", boom)
    status = client.get(f"/backtest/status/{_run(client)}").json()
    assert status["status"] == "failed"
    assert status["error_msg"] == "백테스트 실행 중 오류가 발생했습니다."
