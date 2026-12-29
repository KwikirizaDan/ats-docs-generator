"""ARQ worker. Run with: arq app.workers.settings.WorkerSettings"""

import logging
from typing import Any, ClassVar

from arq import cron, func
from arq.connections import RedisSettings
from telegram import Bot

from app.agents.profile import OpenAIProfileExtractor
from app.core.config import get_settings
from app.core.db import make_engine, make_sessionmaker
from app.core.logging import setup_logging
from app.crawler.http import PoliteClient
from app.schemas.bot import Reply
from app.services.crawl import crawl_all
from app.services.onboarding import Onboarding
from app.services.storage import PrivateStorage
from app.services.telegram_ui import send_reply

settings = get_settings()
logger = logging.getLogger(__name__)
SORRY = Reply("Sorry, something went wrong on my side. Please try again in a few minutes.")


async def startup(ctx: dict[str, Any]) -> None:
    setup_logging(settings.log_level)
    ctx["engine"] = make_engine(settings.database_url)
    ctx["sessions"] = make_sessionmaker(ctx["engine"])
    ctx["bot"] = None
    if settings.telegram_bot_token is not None:
        bot = Bot(settings.telegram_bot_token.get_secret_value())
        await bot.initialize()
        ctx["bot"] = bot

    async def download(file_id: str) -> bytes:
        telegram_file = await ctx["bot"].get_file(file_id)
        return bytes(await telegram_file.download_as_bytearray())

    ctx["onboarding"] = Onboarding(
        settings,
        ctx["sessions"],
        PrivateStorage(settings.storage_dir),
        download=download,
        extractor=OpenAIProfileExtractor(settings) if settings.openai_api_key else None,
    )


async def shutdown(ctx: dict[str, Any]) -> None:
    if ctx.get("bot") is not None:
        await ctx["bot"].shutdown()
    await ctx["engine"].dispose()


async def crawl_jobs(ctx: dict[str, Any]) -> list[dict[str, object]]:
    async with PoliteClient(
        settings.crawler_user_agent,
        delay_seconds=settings.crawl_request_delay_seconds,
        timeout=settings.crawl_timeout_seconds,
    ) as client:
        results = await crawl_all(settings, ctx["sessions"], client)
    return [r.as_dict() for r in results]


async def _reply_to_chat(ctx: dict[str, Any], chat_id: int, reply: Reply | None) -> None:
    if reply is not None and ctx["bot"] is not None:
        await send_reply(ctx["bot"], chat_id, reply)


async def process_cv(ctx: dict[str, Any], chat_id: int, file_id: str, filename: str | None) -> None:
    try:
        reply = await ctx["onboarding"].process_cv(chat_id, file_id, filename)
    except Exception:
        logger.exception("process_cv failed")
        reply = SORRY
    await _reply_to_chat(ctx, chat_id, reply)


async def revise_profile(ctx: dict[str, Any], chat_id: int, correction: str) -> None:
    try:
        reply = await ctx["onboarding"].revise_profile(chat_id, correction)
    except Exception:
        logger.exception("revise_profile failed")
        reply = SORRY
    await _reply_to_chat(ctx, chat_id, reply)


def _crawl_hours(interval: int) -> set[int]:
    return set(range(0, 24, interval))


class WorkerSettings:
    functions: ClassVar[list[Any]] = [
        crawl_jobs,
        # One try each: a retry would pay for the model call again.
        func(process_cv, max_tries=1, timeout=300),
        func(revise_profile, max_tries=1, timeout=300),
    ]
    cron_jobs: ClassVar[list[Any]] = [
        # unique=True: a slow run is never doubled up by the next tick.
        cron(
            crawl_jobs,
            hour=_crawl_hours(settings.crawl_interval_hours),
            minute=0,
            unique=True,
            timeout=3600,
            run_at_startup=True,
        ),
    ]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    on_startup = startup
    on_shutdown = shutdown
    timezone = None  # cron hours are UTC
