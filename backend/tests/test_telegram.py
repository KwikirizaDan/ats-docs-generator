from types import SimpleNamespace
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from telegram import Bot, ForceReply, InlineKeyboardMarkup

from app.api import telegram
from app.core.config import Settings
from app.schemas.bot import Button, Reply
from app.services.telegram_ui import markup

UPDATE = {
    "update_id": 1,
    "message": {"message_id": 1, "date": 0, "chat": {"id": 7, "type": "private"}, "text": "/start"},
}


class FakeApplication:
    def __init__(self) -> None:
        self.bot = Bot("123:abc")
        self.updates: list[Any] = []

    async def process_update(self, update: Any) -> None:
        self.updates.append(update)


def client(
    settings: Settings, application: FakeApplication | None, secret: str | None
) -> TestClient:
    app = FastAPI()
    app.include_router(telegram.router)
    app.state.settings = settings.model_copy(
        update={"telegram_webhook_secret": SecretStr(secret) if secret else None}
    )
    app.state.telegram = application
    return TestClient(app)


def test_webhook_checks_secret_and_processes_update(settings: Settings) -> None:
    application = FakeApplication()
    c = client(settings, application, "s3cret")

    assert c.post("/telegram/webhook", json=UPDATE).status_code == 403
    bad = {"X-Telegram-Bot-Api-Secret-Token": "wrong"}
    assert c.post("/telegram/webhook", json=UPDATE, headers=bad).status_code == 403
    assert application.updates == []

    good = {"X-Telegram-Bot-Api-Secret-Token": "s3cret"}
    assert c.post("/telegram/webhook", json=UPDATE, headers=good).status_code == 200
    assert application.updates[0].effective_chat.id == 7


def test_webhook_refuses_when_not_configured(settings: Settings) -> None:
    assert (
        client(settings, FakeApplication(), None).post("/telegram/webhook", json=UPDATE).status_code
        == 503
    )
    assert client(settings, None, "s").post("/telegram/webhook", json=UPDATE).status_code == 503


def test_markup() -> None:
    assert markup(Reply("hi")) is None
    assert isinstance(markup(Reply("hi", force_reply=True)), ForceReply)
    keyboard = markup(Reply("hi", [[Button("Yes", "y"), Button("No", "n")]]))
    assert isinstance(keyboard, InlineKeyboardMarkup)
    assert [b.callback_data for b in keyboard.inline_keyboard[0]] == ["y", "n"]


async def test_edit_replies_are_routed_to_receive_edit() -> None:
    calls: list[tuple[str, tuple[Any, ...]]] = []
    sent: list[Reply] = []

    class Service:
        async def receive_edit(self, *args: Any) -> Reply:
            calls.append(("edit", args))
            return Reply("ok")

    async def fake_send(update: Any, context: Any, reply: Reply) -> None:
        sent.append(reply)

    bot_user = SimpleNamespace(id=99)
    context = SimpleNamespace(
        bot=bot_user, application=SimpleNamespace(bot_data={"onboarding": Service()})
    )
    prompt = SimpleNamespace(from_user=bot_user, text="✏️ What should I change?\nReply…")
    message = SimpleNamespace(text="Add Docker", message_id=5, reply_to_message=prompt)
    update = SimpleNamespace(effective_message=message, effective_chat=SimpleNamespace(id=7))

    original, telegram._send = telegram._send, fake_send  # type: ignore[assignment]
    try:
        await telegram.on_text(update, context)  # type: ignore[arg-type]
        message.reply_to_message = None
        await telegram.on_text(update, context)  # type: ignore[arg-type]
    finally:
        telegram._send = original  # type: ignore[assignment]

    assert calls == [("edit", (7, 5, "Add Docker"))]
    assert sent[1].text.startswith("I did not understand")
