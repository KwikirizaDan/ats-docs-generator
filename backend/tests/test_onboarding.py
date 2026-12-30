from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.profile import AgentUsage, build_input
from app.core.config import Settings
from app.models import AgentRun, Cv, Preferences, Profile, User
from app.schemas import bot
from app.schemas.profile import ProfileData
from app.services.onboarding import Onboarding
from app.services.storage import PrivateStorage
from tests.cv_factory import good_profile, make_docx

CHAT = 555
CV_BYTES = make_docx()


class FakeExtractor:
    def __init__(self, result: ProfileData | Exception) -> None:
        self.result = result
        self.calls: list[tuple[str, ProfileData | None, list[str]]] = []

    async def extract(
        self, cv_text: str, current: ProfileData | None, corrections: list[str]
    ) -> tuple[ProfileData, AgentUsage]:
        self.calls.append((cv_text, current, list(corrections)))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result, AgentUsage("test-model", 1000, 500)


class Queue:
    def __init__(self) -> None:
        self.jobs: list[tuple[str, dict[str, Any]]] = []

    async def __call__(self, function: str, **kwargs: Any) -> None:
        self.jobs.append((function, kwargs))


@pytest.fixture
def storage(tmp_path: Path) -> PrivateStorage:
    return PrivateStorage(tmp_path / "data")


def make_service(
    settings: Settings,
    sessions: async_sessionmaker[AsyncSession],
    storage: PrivateStorage,
    extractor: FakeExtractor | None = None,
    queue: Queue | None = None,
    cv: bytes | None = None,
) -> Onboarding:
    async def download(file_id: str) -> bytes:
        assert file_id == "file-1"
        return cv if cv is not None else CV_BYTES

    return Onboarding(
        settings.model_copy(
            update={"openai_input_usd_per_million": 2.0, "openai_output_usd_per_million": 8.0}
        ),
        sessions,
        storage,
        enqueue=queue or Queue(),
        download=download,
        extractor=extractor or FakeExtractor(good_profile()),
    )


async def count(sessions: async_sessionmaker[AsyncSession], model: type) -> int:
    async with sessions() as s:
        return (await s.scalar(select(func.count()).select_from(model))) or 0


async def test_consent_is_required_first(
    settings: Settings, sessions: async_sessionmaker[AsyncSession], storage: PrivateStorage
) -> None:
    queue = Queue()
    service = make_service(settings, sessions, storage, queue=queue)

    start = await service.start(CHAT)
    assert "Do you agree?" in start.text
    assert start.buttons[0][0].data == bot.CONSENT
    assert "OpenAI" in start.text and "/delete" in start.text
    service.settings = settings.model_copy(update={"deepseek_api_key": SecretStr("k")})
    assert "processed by DeepSeek" in (await service.start(CHAT)).text

    early = await service.receive_cv(CHAT, "file-1", "u1", "cv.pdf", 100)
    assert early.buttons[0][0].data == bot.CONSENT
    assert queue.jobs == []

    assert "send your CV" in (await service.consent(CHAT)).text
    async with sessions() as s:
        user = await s.scalar(select(User))
        assert user is not None and user.consent_at is not None


async def test_cv_upload_is_validated_then_queued(
    settings: Settings, sessions: async_sessionmaker[AsyncSession], storage: PrivateStorage
) -> None:
    queue = Queue()
    service = make_service(settings, sessions, storage, queue=queue)
    await service.consent(CHAT)

    assert "PDF or Word" in (await service.receive_cv(CHAT, "f", "u", "cv.jpg", 10)).text
    assert "5 MB" in (await service.receive_cv(CHAT, "f", "u", "cv.pdf", 6_000_000)).text
    assert queue.jobs == []

    reply = await service.receive_cv(CHAT, "file-1", "uniq-1", "My CV.docx", 20_000)
    assert "Reading your CV" in reply.text
    assert queue.jobs == [
        (
            "process_cv",
            {
                "_job_id": f"cv:{CHAT}:uniq-1",
                "chat_id": CHAT,
                "file_id": "file-1",
                "filename": "My CV.docx",
            },
        )
    ]


async def test_process_cv_saves_cv_profile_and_cost(
    settings: Settings, sessions: async_sessionmaker[AsyncSession], storage: PrivateStorage
) -> None:
    extractor = FakeExtractor(good_profile(skills=["Python", "Kubernetes"]))
    service = make_service(settings, sessions, storage, extractor)
    await service.consent(CHAT)

    reply = await service.process_cv(CHAT, "file-1", "cv.docx")

    assert reply is not None
    assert "Jane Akello" in reply.text and "Makerere University" in reply.text
    assert 'Skill "Kubernetes"' in reply.text  # grounding warning shown to the user
    assert [b.data for b in reply.buttons[0]] == [bot.CONFIRM_PROFILE, bot.EDIT_PROFILE]

    cv_text, current, corrections = extractor.calls[0]
    assert "Acme Systems Ltd" in cv_text and current is None and corrections == []
    async with sessions() as s:
        cv = await s.scalar(select(Cv))
        profile = await s.scalar(select(Profile))
        run = await s.scalar(select(AgentRun))
    assert cv is not None and cv.file_path.endswith(".docx")
    assert storage.read(cv.file_path) == CV_BYTES
    assert profile is not None and profile.version == 1 and profile.confirmed_at is None
    assert profile.data["warnings"] == ['Skill "Kubernetes"']
    assert profile.data["cv_id"] == cv.id
    assert run is not None and (run.agent, run.model, run.tokens, run.status) == (
        "profile",
        "test-model",
        1500,
        "ok",
    )
    assert float(run.cost) == pytest.approx((1000 * 2 + 500 * 8) / 1_000_000)


async def test_unreadable_cv_and_agent_failure(
    settings: Settings, sessions: async_sessionmaker[AsyncSession], storage: PrivateStorage
) -> None:
    service = make_service(settings, sessions, storage, cv=b"not a docx")
    await service.consent(CHAT)
    reply = await service.process_cv(CHAT, "file-1", "cv.docx")
    assert reply is not None and "could not open" in reply.text
    assert await count(sessions, Cv) == 0

    failing = make_service(settings, sessions, storage, FakeExtractor(RuntimeError("api down")))
    reply = await failing.process_cv(CHAT, "file-1", "cv.docx")
    assert reply is not None and "could not read your profile" in reply.text
    assert await count(sessions, Profile) == 0
    async with sessions() as s:
        run = await s.scalar(select(AgentRun))
    assert run is not None and run.status == "error" and run.tokens == 0


async def test_confirm_sets_up_preferences_and_commands_change_them(
    settings: Settings, sessions: async_sessionmaker[AsyncSession], storage: PrivateStorage
) -> None:
    service = make_service(settings, sessions, storage)
    await service.consent(CHAT)
    await service.process_cv(CHAT, "file-1", "cv.docx")

    reply = await service.confirm_profile(CHAT)
    assert "Profile confirmed" in reply.text
    assert "Software Developer, Backend Developer" in reply.text
    assert "Kampala" in reply.text and "70%" in reply.text

    await service.set_roles(CHAT, "Data Analyst,  Data Analyst , DBA")
    await service.set_locations(CHAT, "Kampala, Remote")
    assert "Send a number" in (await service.set_min_score(CHAT, "150")).text
    await service.set_min_score(CHAT, "60%")
    async with sessions() as s:
        prefs = await s.get(Preferences, 1)
        profile = await s.scalar(select(Profile))
    assert prefs is not None
    assert (prefs.roles, prefs.locations, prefs.min_score) == (
        ["Data Analyst", "DBA"],
        ["Kampala", "Remote"],
        60,
    )
    assert profile is not None and profile.confirmed_at is not None
    assert "✅ Confirmed" in (await service.show_profile(CHAT)).text


async def test_edit_makes_new_version_using_corrections_as_evidence(
    settings: Settings, sessions: async_sessionmaker[AsyncSession], storage: PrivateStorage
) -> None:
    queue = Queue()
    extractor = FakeExtractor(good_profile())
    service = make_service(settings, sessions, storage, extractor, queue)
    await service.consent(CHAT)
    await service.process_cv(CHAT, "file-1", "cv.docx")

    prompt = service.ask_edit()
    assert prompt.force_reply and prompt.text.startswith(bot.EDIT_PROMPT)
    assert "Updating" in (await service.receive_edit(CHAT, 42, " Add Kubernetes ")).text
    assert queue.jobs[-1] == (
        "revise_profile",
        {"_job_id": f"edit:{CHAT}:42", "chat_id": CHAT, "correction": "Add Kubernetes"},
    )

    extractor.result = good_profile(skills=["Python", "Kubernetes"])
    reply = await service.revise_profile(CHAT, "Add Kubernetes")
    assert reply is not None and "⚠️" not in reply.text

    _, current, corrections = extractor.calls[-1]
    assert current == good_profile() and corrections == ["Add Kubernetes"]
    async with sessions() as s:
        latest = await s.scalar(select(Profile).order_by(Profile.version.desc()))
    assert latest is not None and latest.version == 2
    assert latest.data["user_corrections"] == ["Add Kubernetes"]
    assert latest.data["profile"]["skills"] == ["Python", "Kubernetes"]


async def test_daily_limit(
    settings: Settings, sessions: async_sessionmaker[AsyncSession], storage: PrivateStorage
) -> None:
    queue = Queue()
    limited = settings.model_copy(update={"max_profile_runs_per_day": 1})
    service = make_service(limited, sessions, storage, queue=queue)
    await service.consent(CHAT)
    await service.process_cv(CHAT, "file-1", "cv.docx")
    assert "limit" in (await service.receive_cv(CHAT, "file-1", "u2", "cv.pdf", 1)).text
    assert "limit" in (await service.receive_edit(CHAT, 1, "fix")).text
    assert queue.jobs == []


async def test_delete_removes_rows_and_files(
    settings: Settings, sessions: async_sessionmaker[AsyncSession], storage: PrivateStorage
) -> None:
    service = make_service(settings, sessions, storage)
    await service.consent(CHAT)
    await service.process_cv(CHAT, "file-1", "cv.docx")
    await service.confirm_profile(CHAT)
    assert any(storage.root.rglob("*.docx"))

    assert [b.data for b in service.ask_delete().buttons[0]] == [bot.DELETE_YES, bot.DELETE_NO]
    assert "deleted" in (await service.delete(CHAT)).text

    for model in (User, Cv, Profile, Preferences, AgentRun):
        assert await count(sessions, model) == 0, model
    assert not any(storage.root.rglob("*.docx"))
    # A job queued before deletion does nothing afterwards.
    assert await service.process_cv(CHAT, "file-1", "cv.docx") is None


def test_agent_input_fences_untrusted_text() -> None:
    text = build_input("CV BODY", good_profile(), ["My phone is 0700 000000"])
    assert text.startswith("<CV>\nCV BODY\n</CV>")
    assert "<CURRENT_PROFILE>" in text and "Jane Akello" in text
    assert "<USER_CORRECTIONS>" in text and "- My phone is 0700 000000" in text
