"""수집기 공용 parquet 캐시 입출력.

캐시는 Docker 볼륨에 남아 재배포해도 지워지지 않으므로, 깨진 파일이 이후 실행을
계속 막지 않도록 여기서 처리한다.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)


def read_cache(path: Path) -> pd.DataFrame | None:
    """캐시를 읽는다. 없으면 None, 읽을 수 없으면 삭제하고 None을 반환한다."""
    if not path.exists():
        return None
    try:
        return pd.read_parquet(path)
    except Exception as exc:
        logger.warning("캐시 파일을 읽을 수 없어 삭제하고 다시 조회합니다(%s): %s", path, exc)
        path.unlink(missing_ok=True)
        return None


def write_cache(df: pd.DataFrame, path: Path) -> None:
    """임시 파일에 쓴 뒤 이름을 바꾼다 — 도중에 중단돼도 불완전한 캐시가 남지 않는다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp")
    df.to_parquet(tmp)
    os.replace(tmp, path)
