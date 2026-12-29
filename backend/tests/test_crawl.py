from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.crawler.base import JobSource, KnownUrls
from app.crawler.http import PoliteClient
from app.models import Job
from app.schemas.job import RawJob
from app.services import jobs as jobs_service
from app.services.crawl import crawl_all
from app.services.normalize import normalize_job

TODAY = date(2026, 12, 29)


def raw(n: int, deadline: str = "2027-01-31", title: str | None = None) -> RawJob:
    return RawJob(
        source="fake",
        url=f"https://jobs.example/{n}",  # type: ignore[arg-type]
        title=title or f"Job {n}",
        company="Acme",
        deadline=deadline,
    )


class FakeSource:
    """Behaves like a real adapter: lists URLs, asks which are known, returns the rest."""

    def __init__(self, name: str, jobs: list[RawJob], known: KnownUrls, fail: bool = False):
        self.name, self.jobs, self.known, self.fail = name, jobs, known, fail

    async def fetch(self) -> list[RawJob]:
        if self.fail:
            raise RuntimeError("site changed")
        known = await self.known([str(j.url) for j in self.jobs])
        return [j for j in self.jobs if str(j.url) not in known]


class Alerts:
    def __init__(self) -> None:
        self.sent: list[str] = []

    async def __call__(self, settings: Settings, text: str) -> bool:
        self.sent.append(text)
        return True


async def count_jobs(sessions: async_sessionmaker[AsyncSession]) -> int:
    async with sessions() as s:
        return (await s.scalar(select(func.count()).select_from(Job))) or 0


async def test_crawl_stores_dedupes_and_skips_known(
    settings: Settings, sessions: async_sessionmaker[AsyncSession]
) -> None:
    jobs = [
        raw(1),
        raw(2),
        raw(3, deadline="2026-01-01"),
        raw(4, title="job 1"),
    ]  # 3 expired, 4 dup of 1
    alerts = Alerts()

    def build(client: PoliteClient, s: Settings, known: KnownUrls) -> list[JobSource]:
        return [FakeSource("fake", jobs, known)]

    async with PoliteClient("t", delay_seconds=0) as client:
        first = await crawl_all(settings, sessions, client, today=TODAY, build=build, alert=alerts)
        second = await crawl_all(settings, sessions, client, today=TODAY, build=build, alert=alerts)

    assert first[0].as_dict() == {
        "source": "fake",
        "listed": 4,
        "fetched": 4,
        "skipped": 1,
        "inserted": 2,
        "error": None,
    }
    # Second pass: jobs 1 and 2 are known by URL; 3 (expired) and 4 (dup hash) are refetched
    # because they were never stored, and are dropped again.
    assert second[0].fetched == 2 and second[0].inserted == 0
    assert await count_jobs(sessions) == 2
    assert alerts.sent == []


async def test_zero_jobs_and_broken_source_alert_admin_without_stopping_others(
    settings: Settings, sessions: async_sessionmaker[AsyncSession]
) -> None:
    alerts = Alerts()

    def build(client: PoliteClient, s: Settings, known: KnownUrls) -> list[JobSource]:
        return [
            FakeSource("empty", [], known),
            FakeSource("broken", [raw(9)], known, fail=True),
            FakeSource("ok", [raw(1)], known),
        ]

    async with PoliteClient("t", delay_seconds=0) as client:
        results = await crawl_all(
            settings, sessions, client, today=TODAY, build=build, alert=alerts
        )

    assert [r.error for r in results] == [None, "RuntimeError", None]
    assert results[2].inserted == 1
    assert alerts.sent == [
        "Crawler: empty returned zero jobs.",
        "Crawler: broken returned zero jobs (RuntimeError).",
    ]


async def test_save_jobs_is_idempotent(sessions: async_sessionmaker[AsyncSession]) -> None:
    job = normalize_job(raw(1), TODAY)
    assert job is not None
    async with sessions() as s:
        assert await jobs_service.save_jobs(s, [job, job]) == 1
        assert await jobs_service.save_jobs(s, [job]) == 0
        await s.commit()
        assert await jobs_service.known_urls(s, [job.url, "https://other"]) == {job.url}
    assert await count_jobs(sessions) == 1
