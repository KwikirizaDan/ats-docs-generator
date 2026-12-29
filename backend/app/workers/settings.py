"""ARQ worker. Run with: arq app.workers.settings.WorkerSettings"""

from typing import Any, ClassVar

from arq import cron
from arq.connections import RedisSettings

from app.core.config import get_settings
from app.core.db import make_engine, make_sessionmaker
from app.core.logging import setup_logging
from app.crawler.http import PoliteClient
from app.services.crawl import crawl_all

settings = get_settings()


async def startup(ctx: dict[str, Any]) -> None:
    setup_logging(settings.log_level)
    ctx["engine"] = make_engine(settings.database_url)
    ctx["sessions"] = make_sessionmaker(ctx["engine"])


async def shutdown(ctx: dict[str, Any]) -> None:
    await ctx["engine"].dispose()


async def crawl_jobs(ctx: dict[str, Any]) -> list[dict[str, object]]:
    async with PoliteClient(
        settings.crawler_user_agent,
        delay_seconds=settings.crawl_request_delay_seconds,
        timeout=settings.crawl_timeout_seconds,
    ) as client:
        results = await crawl_all(settings, ctx["sessions"], client)
    return [r.as_dict() for r in results]


def _crawl_hours(interval: int) -> set[int]:
    return set(range(0, 24, interval))


class WorkerSettings:
    functions: ClassVar[list[Any]] = [crawl_jobs]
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
