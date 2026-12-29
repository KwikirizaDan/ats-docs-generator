from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.profile import AgentUsage
from app.core.config import Settings
from app.models import AgentRun, Cv, Preferences, Profile
from app.schemas.profile import ProfileRecord

DEFAULT_MIN_SCORE = 70


async def latest_profile(session: AsyncSession, user_id: int) -> Profile | None:
    profile: Profile | None = await session.scalar(
        select(Profile).where(Profile.user_id == user_id).order_by(Profile.version.desc()).limit(1)
    )
    return profile


def record_of(profile: Profile) -> ProfileRecord:
    return ProfileRecord.model_validate(profile.data)


async def save_profile_version(
    session: AsyncSession, user_id: int, record: ProfileRecord
) -> Profile:
    """Every parse or edit is a new, unconfirmed version; documents cite the version."""
    current = await session.scalar(
        select(func.max(Profile.version)).where(Profile.user_id == user_id)
    )
    profile = Profile(
        user_id=user_id, data=record.model_dump(mode="json"), version=(current or 0) + 1
    )
    session.add(profile)
    await session.flush()
    return profile


def confirm(profile: Profile) -> None:
    profile.confirmed_at = datetime.now(UTC)


async def latest_cv(session: AsyncSession, user_id: int) -> Cv | None:
    cv: Cv | None = await session.scalar(
        select(Cv).where(Cv.user_id == user_id).order_by(Cv.id.desc()).limit(1)
    )
    return cv


async def get_preferences(session: AsyncSession, user_id: int) -> Preferences | None:
    return await session.get(Preferences, user_id)


async def ensure_preferences(
    session: AsyncSession, user_id: int, record: ProfileRecord
) -> Preferences:
    """Start from the profile's target roles and location; the user can change them."""
    prefs = await get_preferences(session, user_id)
    if prefs is None:
        location = record.profile.location
        prefs = Preferences(
            user_id=user_id,
            roles=record.profile.target_roles[:5],
            locations=[location] if location else [],
            min_score=DEFAULT_MIN_SCORE,
        )
        session.add(prefs)
        await session.flush()
    return prefs


async def record_agent_run(
    session: AsyncSession,
    settings: Settings,
    user_id: int,
    agent: str,
    usage: AgentUsage | None,
    status: str,
) -> None:
    cost = Decimal(0)
    if usage is not None:
        cost = (
            Decimal(usage.input_tokens) * Decimal(str(settings.openai_input_usd_per_million))
            + Decimal(usage.output_tokens) * Decimal(str(settings.openai_output_usd_per_million))
        ) / Decimal(1_000_000)
    session.add(
        AgentRun(
            user_id=user_id,
            agent=agent,
            model=usage.model if usage else (settings.openai_model or "default"),
            tokens=usage.total_tokens if usage else 0,
            cost=cost,
            status=status,
        )
    )


async def agent_runs_today(session: AsyncSession, user_id: int, agents: list[str]) -> int:
    start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    count = await session.scalar(
        select(func.count())
        .select_from(AgentRun)
        .where(
            AgentRun.user_id == user_id,
            AgentRun.agent.in_(agents),
            AgentRun.created_at >= start,
        )
    )
    return count or 0
