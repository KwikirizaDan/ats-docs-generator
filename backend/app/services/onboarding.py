"""Phase 2 conversation: consent, CV upload, profile confirmation and edits, preferences, deletion.

Methods return Reply objects and never touch Telegram directly. Quick steps run in
the webhook; anything slow (downloads, model calls) is queued for the worker.
"""

import logging
from collections.abc import Awaitable, Callable
from html import escape
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.profile import AgentUsage, ProfileExtractor
from app.core.config import Settings
from app.models import Cv, Preferences, User
from app.schemas import bot
from app.schemas.bot import Button, Reply
from app.schemas.profile import ProfileData, ProfileRecord
from app.services import profiles, users
from app.services.cv_text import MAX_CV_BYTES, CvTextError, cv_extension, extract_cv_text
from app.services.grounding import Evidence, unsupported_claims
from app.services.profile_text import preferences_summary, profile_summary
from app.services.storage import PrivateStorage

logger = logging.getLogger(__name__)

Enqueue = Callable[..., Awaitable[Any]]  # enqueue(function_name, *, _job_id, **kwargs)
Download = Callable[[str], Awaitable[bytes]]

PROFILE_AGENTS = ["profile", "profile_edit"]
MAX_CORRECTION_CHARS = 1000
MAX_PREF_ITEMS = 10

CONSENT_TEXT = (
    "👋 <b>Welcome to JobAgent UG.</b>\n\n"
    "I find Ugandan jobs that match your CV, tell you how well you match, and write a "
    "tailored CV and cover letter when you ask. You always apply yourself.\n\n"
    "<b>Before we start</b>\n"
    "• Your CV is stored privately and processed by {provider} to read your profile.\n"
    "• I only use facts from your CV and what you tell me.\n"
    "• Send /delete at any time to remove all your data.\n\n"
    "Do you agree?"
)
SEND_CV = "Great. Please send your CV as a <b>PDF</b> or <b>Word (.docx)</b> file."
CONFIRM_BUTTONS = [[Button("✅ Confirm", bot.CONFIRM_PROFILE), Button("✏️ Edit", bot.EDIT_PROFILE)]]


def _split_list(text: str) -> list[str]:
    items = [part.strip()[:80] for part in text.replace("\n", ",").split(",")]
    return list(dict.fromkeys(i for i in items if i))[:MAX_PREF_ITEMS]


class Onboarding:
    def __init__(
        self,
        settings: Settings,
        sessions: async_sessionmaker[AsyncSession],
        storage: PrivateStorage,
        *,
        enqueue: Enqueue | None = None,
        download: Download | None = None,
        extractor: ProfileExtractor | None = None,
    ) -> None:
        self.settings = settings
        self.sessions = sessions
        self.storage = storage
        self._enqueue = enqueue
        self._download = download
        self._extractor = extractor

    # ---- helpers -------------------------------------------------------------

    async def _enqueue_job(self, function: str, job_id: str, **kwargs: Any) -> None:
        if self._enqueue is None:
            raise RuntimeError("no job queue configured")
        await self._enqueue(function, _job_id=job_id, **kwargs)

    def _needs_consent(self, user: User | None) -> Reply | None:
        if user is None or user.consent_at is None:
            text = CONSENT_TEXT.format(provider=self.settings.ai_provider)
            return Reply(text, [[Button("✅ I agree", bot.CONSENT)]])
        return None

    async def _over_limit(self, session: AsyncSession, user: User) -> Reply | None:
        used = await profiles.agent_runs_today(session, user.id, PROFILE_AGENTS)
        if used >= self.settings.max_profile_runs_per_day:
            return Reply(
                "You have reached today's limit for CV reads and edits. Try again tomorrow."
            )
        return None

    # ---- webhook steps -------------------------------------------------------

    async def start(self, chat_id: int) -> Reply:
        async with self.sessions() as session:
            user = await users.get_or_create_by_chat(session, chat_id)
            await session.commit()
            if prompt := self._needs_consent(user):
                return prompt
            profile = await profiles.latest_profile(session, user.id)
        if profile is None:
            return Reply(SEND_CV)
        return Reply(
            "Welcome back. Send a new CV at any time to update your profile.\n"
            "/profile shows your profile, /prefs your alert settings, /delete removes your data."
        )

    async def consent(self, chat_id: int) -> Reply:
        async with self.sessions() as session:
            user = await users.get_or_create_by_chat(session, chat_id)
            await users.give_consent(session, user)
            await session.commit()
        return Reply(SEND_CV)

    async def receive_cv(
        self,
        chat_id: int,
        file_id: str,
        file_unique_id: str,
        filename: str | None,
        size: int | None,
    ) -> Reply:
        async with self.sessions() as session:
            user = await users.get_by_chat(session, chat_id)
            if prompt := self._needs_consent(user):
                return prompt
            assert user is not None
            try:
                cv_extension(filename)
            except CvTextError as exc:
                return Reply(str(exc))
            if size and size > MAX_CV_BYTES:
                return Reply("This file is over 5 MB. Please send a smaller copy.")
            if limited := await self._over_limit(session, user):
                return limited
        # Telegram retries slow webhooks; the job id stops the same file being parsed twice.
        await self._enqueue_job(
            "process_cv",
            f"cv:{chat_id}:{file_unique_id}",
            chat_id=chat_id,
            file_id=file_id,
            filename=filename,
        )
        return Reply("📄 Got it. Reading your CV, this takes about a minute…")

    async def show_profile(self, chat_id: int) -> Reply:
        async with self.sessions() as session:
            user = await users.get_by_chat(session, chat_id)
            if prompt := self._needs_consent(user):
                return prompt
            assert user is not None
            profile = await profiles.latest_profile(session, user.id)
        if profile is None:
            return Reply(SEND_CV)
        record = profiles.record_of(profile)
        if profile.confirmed_at is not None:
            return Reply(
                profile_summary(record).rsplit("\n\n", 1)[0] + "\n\n✅ Confirmed.",
                [[Button("✏️ Edit", bot.EDIT_PROFILE)]],
            )
        return Reply(profile_summary(record), CONFIRM_BUTTONS)

    async def confirm_profile(self, chat_id: int) -> Reply:
        async with self.sessions() as session:
            user = await users.get_by_chat(session, chat_id)
            if prompt := self._needs_consent(user):
                return prompt
            assert user is not None
            profile = await profiles.latest_profile(session, user.id)
            if profile is None:
                return Reply(SEND_CV)
            profiles.confirm(profile)
            prefs = await profiles.ensure_preferences(session, user.id, profiles.record_of(profile))
            await session.commit()
            return Reply("✅ Profile confirmed.\n\n" + preferences_summary(prefs))

    def ask_edit(self) -> Reply:
        return Reply(
            f"{bot.EDIT_PROMPT}\nReply to this message in plain words, for example:\n"
            "• <i>Add Docker and Kubernetes to my skills</i>\n"
            "• <i>My phone number is 0772 000000</i>\n"
            "• <i>I left Acme in June 2024</i>",
            force_reply=True,
        )

    async def receive_edit(self, chat_id: int, message_id: int, text: str) -> Reply:
        correction = text.strip()[:MAX_CORRECTION_CHARS]
        if not correction:
            return self.ask_edit()
        async with self.sessions() as session:
            user = await users.get_by_chat(session, chat_id)
            if prompt := self._needs_consent(user):
                return prompt
            assert user is not None
            if await profiles.latest_profile(session, user.id) is None:
                return Reply(SEND_CV)
            if limited := await self._over_limit(session, user):
                return limited
        await self._enqueue_job(
            "revise_profile", f"edit:{chat_id}:{message_id}", chat_id=chat_id, correction=correction
        )
        return Reply("✏️ Updating your profile…")

    async def _preferences(self, chat_id: int, **changes: object) -> Reply:
        """Show preferences, applying `changes` first. Creates empty ones if missing."""
        async with self.sessions() as session:
            user = await users.get_by_chat(session, chat_id)
            if prompt := self._needs_consent(user):
                return prompt
            assert user is not None
            prefs = await profiles.get_preferences(session, user.id)
            if prefs is None:
                prefs = Preferences(
                    user_id=user.id, roles=[], locations=[], min_score=profiles.DEFAULT_MIN_SCORE
                )
                session.add(prefs)
            for field, value in changes.items():
                setattr(prefs, field, value)
            await session.commit()
            return Reply(preferences_summary(prefs))

    async def show_preferences(self, chat_id: int) -> Reply:
        return await self._preferences(chat_id)

    async def set_roles(self, chat_id: int, text: str) -> Reply:
        roles = _split_list(text)
        if not roles:
            return Reply("Send roles after the command, e.g. /roles Accountant, Auditor")
        return await self._preferences(chat_id, roles=roles)

    async def set_locations(self, chat_id: int, text: str) -> Reply:
        locations = _split_list(text)
        if not locations:
            return Reply("Send places after the command, e.g. /locations Kampala, Remote")
        return await self._preferences(chat_id, locations=locations)

    async def set_min_score(self, chat_id: int, text: str) -> Reply:
        try:
            score = int(text.strip().rstrip("%"))
        except ValueError:
            score = -1
        if not 0 <= score <= 100:
            return Reply("Send a number from 0 to 100, e.g. /minscore 70")
        return await self._preferences(chat_id, min_score=score)

    def ask_delete(self) -> Reply:
        return Reply(
            "This permanently deletes your CVs, profile, matches and documents. Continue?",
            [[Button("🗑 Yes, delete everything", bot.DELETE_YES), Button("Cancel", bot.DELETE_NO)]],
        )

    async def delete(self, chat_id: int) -> Reply:
        async with self.sessions() as session:
            user = await users.get_by_chat(session, chat_id)
            if user is not None:
                await users.delete_user_data(session, user, self.storage)
                await session.commit()
        return Reply("All your data has been deleted. Send /start if you want to begin again.")

    # ---- worker steps --------------------------------------------------------

    async def _run_extractor(
        self,
        user_id: int,
        agent: str,
        cv_text: str,
        current: ProfileData | None,
        corrections: list[str],
    ) -> ProfileData | None:
        if self._extractor is None:
            raise RuntimeError("no profile extractor configured")
        usage: AgentUsage | None = None
        try:
            profile, usage = await self._extractor.extract(cv_text, current, corrections)
            status = "ok"
        except Exception:
            # Log the type only: exception text from the model client may quote the CV.
            logger.exception("profile agent failed for user %s", user_id)
            profile, status = None, "error"
        async with self.sessions() as session:
            await profiles.record_agent_run(session, self.settings, user_id, agent, usage, status)
            await session.commit()
        return profile

    async def process_cv(self, chat_id: int, file_id: str, filename: str | None) -> Reply | None:
        if self._download is None:
            raise RuntimeError("no downloader configured")
        async with self.sessions() as session:
            user = await users.get_by_chat(session, chat_id)
            if user is None or user.consent_at is None:
                return None  # deleted or withdrew while queued
            user_id = user.id
        data = await self._download(file_id)
        try:
            text = extract_cv_text(filename, data)
        except CvTextError as exc:
            return Reply(str(exc))
        async with self.sessions() as session:
            path = self.storage.save(user_id, "cvs", cv_extension(filename), data)
            cv = Cv(user_id=user_id, file_path=path, parsed_text=text)
            session.add(cv)
            await session.commit()
            cv_id = cv.id

        profile = await self._run_extractor(user_id, "profile", text, None, [])
        if profile is None:
            return Reply(
                "Sorry, I could not read your profile just now. Please send the CV again later."
            )
        record = ProfileRecord(
            profile=profile, warnings=unsupported_claims(profile, Evidence(text)), cv_id=cv_id
        )
        async with self.sessions() as session:
            await profiles.save_profile_version(session, user_id, record)
            await session.commit()
        return Reply(profile_summary(record), CONFIRM_BUTTONS)

    async def revise_profile(self, chat_id: int, correction: str) -> Reply | None:
        async with self.sessions() as session:
            user = await users.get_by_chat(session, chat_id)
            if user is None or user.consent_at is None:
                return None
            user_id = user.id
            current = await profiles.latest_profile(session, user_id)
            cv = await profiles.latest_cv(session, user_id)
            if current is None or cv is None or not cv.parsed_text:
                return Reply(SEND_CV)
            record = profiles.record_of(current)
            cv_text = cv.parsed_text
        corrections = [*record.user_corrections, correction]

        profile = await self._run_extractor(
            user_id, "profile_edit", cv_text, record.profile, corrections
        )
        if profile is None:
            return Reply("Sorry, I could not update your profile just now. Please try again later.")
        new = ProfileRecord(
            profile=profile,
            user_corrections=corrections,
            warnings=unsupported_claims(profile, Evidence(cv_text, *corrections)),
            cv_id=record.cv_id,
        )
        async with self.sessions() as session:
            await profiles.save_profile_version(session, user_id, new)
            await session.commit()
        return Reply(profile_summary(new), CONFIRM_BUTTONS)


def help_text() -> Reply:
    return Reply(
        "<b>Commands</b>\n"
        "/start – begin or check your status\n"
        "/profile – see your profile\n"
        "/prefs – your job alert settings\n"
        "/roles, /locations, /minscore – change settings\n"
        "/delete – delete all your data\n\n"
        "Send a PDF or Word CV at any time to update your profile."
    )


def unknown_text(text: str) -> Reply:
    return Reply(
        f"I did not understand “{escape(text[:50])}”. Send /help for what I can do. "
        "Job matching and alerts are coming soon."
    )
