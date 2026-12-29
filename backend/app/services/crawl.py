"""One crawl pass over every source: fetch, normalize, dedupe, store, alert on empty sources."""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.crawler.base import JobSource, KnownUrls
from app.crawler.http import PoliteClient
from app.crawler.registry import build_sources
from app.services import jobs as jobs_service
from app.services.normalize import normalize_job
from app.services.notifications import notify_admin

logger = logging.getLogger(__name__)

BuildSources = Callable[[PoliteClient, Settings, KnownUrls], list[JobSource]]
Alert = Callable[[Settings, str], Awaitable[bool]]


@dataclass
class SourceResult:
    source: str
    listed: int = 0
    fetched: int = 0
    skipped: int = 0  # expired or unusable
    inserted: int = 0
    error: str | None = None

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


async def crawl_all(
    settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
    client: PoliteClient,
    *,
    today: date | None = None,
    build: BuildSources = build_sources,
    alert: Alert = notify_admin,
) -> list[SourceResult]:
    today = today or datetime.now(ZoneInfo(settings.timezone)).date()
    listed: list[str] = []

    async def known(urls: list[str]) -> set[str]:
        listed[:] = urls
        async with session_factory() as session:
            found = await jobs_service.known_urls(session, urls)
            await jobs_service.mark_seen(session, list(found))
            await session.commit()
        return found

    results: list[SourceResult] = []
    for source in build(client, settings, known):
        result = SourceResult(source=source.name)
        listed.clear()
        try:
            raw_jobs = await source.fetch()
        except Exception as exc:  # one broken source must not stop the others
            logger.exception("%s: crawl failed", source.name)
            result.error = type(exc).__name__
            raw_jobs = []
        result.listed = len(listed)
        result.fetched = len(raw_jobs)

        normalized = [job for raw in raw_jobs if (job := normalize_job(raw, today))]
        result.skipped = result.fetched - len(normalized)
        async with session_factory() as session:
            result.inserted = await jobs_service.save_jobs(session, normalized)
            await session.commit()

        if result.listed == 0:
            reason = f" ({result.error})" if result.error else ""
            await alert(settings, f"Crawler: {source.name} returned zero jobs{reason}.")
        logger.info("crawl result %s", result.as_dict())
        results.append(result)
    return results
