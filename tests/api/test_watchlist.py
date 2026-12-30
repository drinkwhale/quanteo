"""Control API /watchlist 엔드포인트 테스트 — StateStore의 watchlist 테이블 기반."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from core.api.app import create_app
from core.api.deps import AppContainer
from core.events.bus import EventBus
from core.risk.manager import RiskManager
from core.store.db import StateStore


@pytest.fixture
async def store(tmp_path):
    s = StateStore(db_path=str(tmp_path / "test.db"))
    await s.open()
    yield s
    await s.close()


@pytest.fixture
def container(store):
    bus = EventBus()
    risk = RiskManager(bus=bus)
    # 브로커 없이도 /watchlist는 동작해야 한다 — StateStore만 읽는다.
    return AppContainer(store=store, risk=risk, bus=bus, env="vps", market="domestic")


@pytest.fixture
def client(container):
    return TestClient(create_app(container))


def test_watchlist_empty_returns_200_with_empty_items(client):
    res = client.get("/watchlist")
    assert res.status_code == 200
    assert res.json() == {"items": []}


async def test_watchlist_returns_registered_entry(store, client):
    await store.upsert_watchlist(
        symbol="005930",
        name="삼성전자",
        score_snapshot={"growth": 4, "valuation": 2},
    )

    res = client.get("/watchlist")
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 1
    assert items[0]["symbol"] == "005930"
    assert items[0]["name"] == "삼성전자"
    assert items[0]["source"] == "screener"
    assert items[0]["score_snapshot"] == {"growth": 4, "valuation": 2}
    assert items[0]["added_at"]


async def test_watchlist_orders_by_added_at(store, client):
    await store.upsert_watchlist(symbol="000660", name="SK하이닉스", score_snapshot={})
    await store.upsert_watchlist(symbol="005930", name="삼성전자", score_snapshot={})

    res = client.get("/watchlist")
    symbols = [item["symbol"] for item in res.json()["items"]]
    assert symbols == ["000660", "005930"]


async def test_watchlist_upsert_updates_existing_entry(store, client):
    await store.upsert_watchlist(symbol="005930", name="삼성전자", score_snapshot={"growth": 1})
    await store.upsert_watchlist(symbol="005930", name="삼성전자", score_snapshot={"growth": 5})

    res = client.get("/watchlist")
    items = res.json()["items"]
    assert len(items) == 1
    assert items[0]["score_snapshot"] == {"growth": 5}


async def test_prune_watchlist_removes_only_entries_older_than_cutoff(store, client):
    from datetime import UTC, datetime, timedelta

    await store.upsert_watchlist(symbol="000660", name="SK하이닉스", score_snapshot={})
    await store.conn.execute(
        "UPDATE watchlist SET added_at = ? WHERE symbol = '000660'",
        ((datetime.now(UTC) - timedelta(days=10)).isoformat(),),
    )
    await store.conn.commit()
    await store.upsert_watchlist(symbol="005930", name="삼성전자", score_snapshot={})

    pruned = await store.prune_watchlist(older_than=datetime.now(UTC) - timedelta(days=7))

    assert pruned == 1
    symbols = [item["symbol"] for item in client.get("/watchlist").json()["items"]]
    assert symbols == ["005930"]


async def test_existing_db_gets_sell_signal_date_and_keeps_entries(tmp_path):
    """sell_signal_date가 없던 배포본의 DB를 열어도 등록 종목이 그대로 남아야 한다."""
    import sqlite3

    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE watchlist (id INTEGER PRIMARY KEY, symbol TEXT NOT NULL UNIQUE,"
            " name TEXT NOT NULL, added_at TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'screener',"
            " score_snapshot TEXT)"
        )
        conn.execute(
            "INSERT INTO watchlist (symbol, name, added_at) VALUES ('005930', '삼성전자', '2026-12-01')"
        )

    for _ in range(2):  # 다시 열어도 안전해야 한다
        async with StateStore(str(path)) as s:
            entries = await s.get_watchlist()
        assert [(e.symbol, e.sell_signal_date) for e in entries] == [("005930", None)]


async def test_watchlist_exposes_sell_signal_date_and_keeps_first(store, client):
    await store.upsert_watchlist(symbol="005930", name="삼성전자", score_snapshot={})
    await store.record_watchlist_sell_check("005930", date(2026, 12, 28), date(2026, 12, 28))
    await store.record_watchlist_sell_check("005930", date(2026, 12, 29), date(2026, 12, 29))

    assert client.get("/watchlist").json()["items"][0]["sell_signal_date"] == "2026-12-28"
