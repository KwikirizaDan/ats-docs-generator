"""Run the Telegram bot by long polling: no public URL, for local use.

python -m app.api.poll

The worker must be running too; it reads the CVs.
"""

import asyncio
import logging
import sys
from typing import Any

from arq import create_pool
from arq.connections import RedisSettings
from telegram import Update
from telegram.error import NetworkError

from app.api.telegram import build_application
from app.core.config import get_settings
from app.core.db import make_engine, make_sessionmaker
from app.core.logging import setup_logging
from app.services.onboarding import Onboarding
from app.services.storage import PrivateStorage

logger = logging.getLogger(__name__)


async def poll(application: Any) -> None:
    offset: int | None = None
    while True:
        try:
            updates = await application.bot.get_updates(
                offset=offset,
                timeout=30,
                allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY],
            )
        except NetworkError as exc:
            logger.warning("getUpdates failed: %s", type(exc).__name__)
            await asyncio.sleep(5)
            continue
        for update in updates:
            offset = update.update_id + 1
            await application.process_update(update)


async def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    if settings.telegram_bot_token is None:
        sys.exit("Set TELEGRAM_BOT_TOKEN in backend/.env first.")
    engine = make_engine(settings.database_url)
    redis = await create_pool(RedisSettings.from_dsn(settings.redis_url))

    async def enqueue(function: str, **kwargs: Any) -> None:
        await redis.enqueue_job(function, **kwargs)

    onboarding = Onboarding(
        settings, make_sessionmaker(engine), PrivateStorage(settings.storage_dir), enqueue=enqueue
    )
    try:
        async with build_application(
            settings.telegram_bot_token.get_secret_value(), onboarding
        ) as application:
            if (await application.bot.get_webhook_info()).url:
                sys.exit("This bot has a webhook set, so polling cannot work. Use a test bot.")
            logger.info("polling as @%s", application.bot.username)
            await poll(application)
    finally:
        await redis.aclose()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
