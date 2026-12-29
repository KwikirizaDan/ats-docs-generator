"""Storing crawled jobs. Inserts are idempotent: the unique hash stops duplicates."""

from collections.abc import Sequence

from sqlalchemy import func, select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job
from app.schemas.job import NormalizedJob


async def known_urls(session: AsyncSession, urls: Sequence[str]) -> set[str]:
    if not urls:
        return set()
    result = await session.scalars(select(Job.url).where(Job.url.in_(list(urls))))
    return set(result)


async def mark_seen(session: AsyncSession, urls: Sequence[str]) -> None:
    if urls:
        await session.execute(
            update(Job).where(Job.url.in_(list(urls))).values(last_seen_at=func.now())
        )


async def save_jobs(session: AsyncSession, jobs: Sequence[NormalizedJob]) -> int:
    """Insert new jobs, skip ones whose hash exists. Returns how many were inserted."""
    unique: dict[str, NormalizedJob] = {}
    for job in jobs:
        unique.setdefault(job.hash, job)  # first one wins
    if not unique:
        return 0
    rows = [job.model_dump() for job in unique.values()]
    dialect = session.get_bind().dialect.name
    insert = postgresql.insert if dialect == "postgresql" else sqlite.insert
    stmt = (
        insert(Job).values(rows).on_conflict_do_nothing(index_elements=["hash"]).returning(Job.id)
    )
    inserted = (await session.scalars(stmt)).all()
    # Seen again under a new URL or on another board: still live, so refresh it.
    await session.execute(
        update(Job).where(Job.hash.in_(list(unique))).values(last_seen_at=func.now())
    )
    return len(inserted)
