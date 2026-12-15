"""KrxOpenApiClient 단위 테스트 — 네트워크 없이 응답 파싱·요청 형태를 검증한다."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
import requests

from screener.data.collectors.krx_openapi_client import KrxOpenApiClient


def _row(code: str, name: str, mktcap: str, vol: str = "100", val: str = "5000") -> dict[str, str]:
    # KRX Open API는 숫자도 문자열로 내려준다
    return {
        "BAS_DD": "20261214",
        "ISU_CD": code,
        "ISU_NM": name,
        "TDD_CLSPRC": "1000",
        "ACC_TRDVOL": vol,
        "ACC_TRDVAL": val,
        "MKTCAP": mktcap,
        "LIST_SHRS": "10",
    }


def _response(rows: list[dict[str, str]], status: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status
    resp.json.return_value = {"OutBlock_1": rows}
    if status >= 400:
        resp.raise_for_status.side_effect = requests.HTTPError(f"{status}")
    return resp


@pytest.fixture
def client(tmp_path):
    c = KrxOpenApiClient(api_key="k", cache_dir=tmp_path)
    c._session = MagicMock()
    return c


def test_requests_documented_endpoint_with_get(client) -> None:
    client._session.get.return_value = _response([_row("005930", "삼성전자", "1000")])

    client._fetch_universe_sync("20261214")

    urls = [call.args[0] for call in client._session.get.call_args_list]
    assert urls == [
        "https://data-dbg.krx.co.kr/svc/apis/sto/stk_bydd_trd",
        "https://data-dbg.krx.co.kr/svc/apis/sto/ksq_bydd_trd",
    ]
    assert client._session.get.call_args.kwargs["params"] == {"basDd": "20261214"}


def test_parses_numeric_columns_and_trading_value(client) -> None:
    client._session.get.side_effect = [
        _response([_row("005930", "삼성전자", "1026021895704000", vol="15354220", val="2716722338450")]),
        _response([_row("247540", "에코프로비엠", "5000", vol="0", val="0")]),
    ]

    df = client._fetch_universe_sync("20261214")

    assert list(df["market"]) == ["KOSPI", "KOSDAQ"]
    samsung = df[df["ticker"] == "005930"].iloc[0]
    assert samsung["market_cap"] == 1026021895704000
    assert samsung["trading_value"] == 2716722338450
    assert samsung["volume"] == 15354220
    # 거래정지 필터(volume > 0)가 문자열 비교로 새지 않도록 숫자형이어야 한다
    assert (df["volume"] > 0).tolist() == [True, False]


def test_returns_empty_when_unauthorized(client) -> None:
    client._session.get.return_value = _response([], status=401)

    assert client._fetch_universe_sync("20261214").empty
