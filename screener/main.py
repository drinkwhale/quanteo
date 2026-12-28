"""Stock Miner 독립 실행 엔트리포인트.

core/app.py(매매 코어)·info/main.py(정보 수집)와는 별도 프로세스로 기동한다.

사용법:
    uv run python -m screener.main
"""

from __future__ import annotations

import asyncio
import logging

import yaml
from aiogram import Bot, Dispatcher

from core.config.settings import load_settings
from core.notifier.telegram import TelegramNotifier
from core.store.db import StateStore
from screener.agents.analyst_agent import AnalystAgent
from screener.data.collectors.dart_client import DartClient
from screener.data.collectors.pykrx_client import PykrxClient
from screener.notify.callback_handler import CallbackHandler
from screener.notify.telegram_reporter import ScreenerNotifier
from screener.pipeline.screener import ScreenerConfig
from screener.scheduler.daily_job import DailyJob, DailyJobScheduler

logger = logging.getLogger(__name__)


def _load_pipeline_settings(
    config_path: str,
) -> tuple[dict[str, float], int, str, int, int]:
    """settings.yaml의 scoring_weights·report.top_n·llm·watchlist 설정을 읽는다."""
    with open(config_path, encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    weights = raw.get("scoring_weights") or None
    report_top_n = int((raw.get("report") or {}).get("top_n", 10))
    llm_raw = raw.get("llm") or {}
    llm_model = llm_raw.get("model", "claude-sonnet-4-6")
    llm_max_tokens = int(llm_raw.get("max_tokens_per_stock", 800))
    expire_days = int((raw.get("watchlist") or {}).get("expire_days", 7))
    return weights, report_top_n, llm_model, llm_max_tokens, expire_days


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    settings = load_settings()
    if not settings.screener.enabled:
        logger.warning("screener.enabled=false — Stock Miner를 시작하지 않고 종료합니다.")
        return

    screener_config = ScreenerConfig.from_yaml(settings.screener.config_path)
    scoring_weights, report_top_n, llm_model, llm_max_tokens, expire_days = _load_pipeline_settings(
        settings.screener.config_path
    )

    bot_token = settings.telegram.bot_token.get_secret_value()
    chat_id = settings.screener.telegram_chat_id or settings.telegram.chat_id
    # Telegram이 없어도 파이프라인·워치리스트 자동 등록은 돌아가야 한다.
    telegram = TelegramNotifier(bot_token=bot_token, chat_id=chat_id) if bot_token else None

    store = StateStore()
    await store.open()

    job = DailyJob(
        pykrx_client=PykrxClient(krx_id=settings.screener.krx_id, krx_pw=settings.screener.krx_pw),
        dart_client=DartClient(api_key=settings.screener.dart_api_key),
        analyst_agent=AnalystAgent(
            api_key=settings.screener.anthropic_api_key,
            model=llm_model,
            max_tokens=llm_max_tokens,
        ),
        notifier=ScreenerNotifier(telegram_notifier=telegram) if telegram else None,
        screener_config=screener_config,
        scoring_weights=scoring_weights,
        report_top_n=report_top_n,
        store=store,
        watchlist_expire_days=expire_days,
    )
    scheduler = DailyJobScheduler(job)
    scheduler.start()

    try:
        if telegram is None:
            logger.info(
                "Stock Miner 스케줄러 시작 (평일 18:30 KST) — Telegram 미설정, 워치리스트 자동 등록만"
            )
            await asyncio.Event().wait()
            return

        # 인라인 버튼 콜백 폴링. 봇 토큰당 폴링 연결은 하나뿐이어야 하므로(Telegram API
        # 제약), core/app.py·info/main.py는 폴링하지 않는다 — 이 프로세스가 유일한 폴링 주체다.
        polling_bot = Bot(token=bot_token)
        dp = Dispatcher()
        CallbackHandler(store=store, job=job).register(dp)
        logger.info("Stock Miner 스케줄러 시작 (평일 18:30 KST) + 워치리스트 콜백 폴링")
        try:
            await dp.start_polling(polling_bot)
        finally:
            await polling_bot.session.close()
    finally:
        scheduler.stop()
        await store.close()
        if telegram is not None:
            await telegram.close()


if __name__ == "__main__":
    asyncio.run(main())
