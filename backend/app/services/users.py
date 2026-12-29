from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AgentRun, Cv, Document, Match, Preferences, Profile, User
from app.services.storage import PrivateStorage


async def get_by_chat(session: AsyncSession, chat_id: int) -> User | None:
    user: User | None = await session.scalar(select(User).where(User.telegram_chat_id == chat_id))
    return user


async def get_or_create_by_chat(session: AsyncSession, chat_id: int) -> User:
    user = await get_by_chat(session, chat_id)
    if user is None:
        user = User(telegram_chat_id=chat_id)
        session.add(user)
        await session.flush()
    return user


async def give_consent(session: AsyncSession, user: User) -> None:
    if user.consent_at is None:
        user.consent_at = datetime.now(UTC)


async def delete_user_data(session: AsyncSession, user: User, storage: PrivateStorage) -> None:
    """Remove every row and file for this user (Data Protection and Privacy Act, 2019).

    Deletes children explicitly rather than relying on ON DELETE CASCADE, so it also
    works where foreign keys are not enforced.
    """
    match_ids = select(Match.id).where(Match.user_id == user.id)
    await session.execute(delete(Document).where(Document.match_id.in_(match_ids)))
    for model in (Match, Profile, Preferences, Cv, AgentRun):
        await session.execute(delete(model).where(model.user_id == user.id))
    await session.delete(user)
    storage.delete_user(user.id)
