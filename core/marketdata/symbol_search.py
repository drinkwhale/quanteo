"""종목명 또는 종목코드 입력을 종목코드로 바꾼다.

Toss Open API에는 이름 검색이 없어 네이버 증권 자동완성(비공식, 인증 불필요)을 쓴다.
"""

from __future__ import annotations

import logging
import re

import httpx

logger = logging.getLogger(__name__)

_SEARCH_URL = "https://ac.stock.naver.com/ac"
_KR_CODE = re.compile(r"[0-9][0-9A-Z]{5}")
_TICKER = re.compile(r"[A-Z0-9\-]{1,20}")


async def _search(query: str) -> list[tuple[str, str]]:
    """검색어에 맞는 국내·미국 종목을 (코드, 이름) 목록으로 반환한다."""
    async with httpx.AsyncClient(timeout=5) as client:
        res = await client.get(_SEARCH_URL, params={"q": query, "target": "stock"})
        res.raise_for_status()
        return [
            (i["code"], i["name"]) for i in res.json()["items"] if i["nationCode"] in ("KOR", "USA")
        ]


def _key(text: str) -> str:
    return "".join(text.split()).upper()


async def resolve_symbol(text: str) -> tuple[str, str | None]:
    """종목명 또는 종목코드를 (코드, 이름)으로 바꾼다. 이름을 모르면 None.

    Raises:
        ValueError: 종목을 찾지 못했거나 여러 종목에 해당할 때 (메시지를 그대로 보여줄 수 있다).
    """
    key = _key(text)
    if not key:
        raise ValueError("종목명 또는 종목코드를 입력해 주세요.")
    if _KR_CODE.fullmatch(key):
        return key, None

    try:
        found = await _search(text.strip())
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        logger.warning("종목 검색 실패: %r", e)
        if _TICKER.fullmatch(key):
            return key, None
        raise ValueError("종목명 검색에 실패했습니다. 종목코드로 입력해 주세요.") from e

    matches = [(code, name) for code, name in found if key in (_key(code), _key(name))]
    if len(matches) == 1:
        return matches[0]
    if not matches and _TICKER.fullmatch(key):
        return key, None  # 검색에 없는 티커는 그대로 조회해 본다

    candidates = ", ".join(f"{name}({code})" for code, name in (matches or found)[:5])
    if not candidates:
        raise ValueError(f"'{text.strip()}' 종목을 찾을 수 없습니다.")
    raise ValueError(f"종목을 하나로 정할 수 없습니다. 다음 중에서 이름이나 코드를 정확히 입력해 주세요: {candidates}")
