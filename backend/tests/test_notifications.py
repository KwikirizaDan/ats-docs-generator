import logging

import httpx
import pytest
import respx
from pydantic import SecretStr

from app.core.config import Settings
from app.services.notifications import notify_admin

TOKEN = "123:secret-token"


def configured(settings: Settings) -> Settings:
    return settings.model_copy(
        update={"telegram_bot_token": SecretStr(TOKEN), "admin_telegram_chat_id": "42"}
    )


async def test_not_configured_logs_and_returns_false(settings: Settings) -> None:
    assert await notify_admin(settings, "hello") is False


@respx.mock
async def test_sends_to_admin_chat(settings: Settings) -> None:
    route = respx.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage").respond(
        200, json={"ok": True}
    )
    assert await notify_admin(configured(settings), "Crawler: x returned zero jobs.") is True
    assert (
        route.calls[0].request.content
        == b'{"chat_id":"42","text":"Crawler: x returned zero jobs."}'
    )


@respx.mock
async def test_failure_never_logs_token(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    respx.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage").mock(
        side_effect=httpx.ConnectError("boom")
    )
    with caplog.at_level(logging.DEBUG):
        assert await notify_admin(configured(settings), "hi") is False
    assert TOKEN not in caplog.text
