"""Telegram messages. Only admin alerts for now; user alerts come in phase 3."""

import logging

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)


async def notify_admin(
    settings: Settings, text: str, client: httpx.AsyncClient | None = None
) -> bool:
    """Send `text` to the admin chat. Returns False (and logs) if not configured or it fails."""
    if not settings.telegram_bot_token or not settings.admin_telegram_chat_id:
        logger.warning("Admin alert (Telegram not configured): %s", text)
        return False
    token = settings.telegram_bot_token.get_secret_value()
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {"chat_id": settings.admin_telegram_chat_id, "text": text}
    owns_client = client is None
    client = client or httpx.AsyncClient(timeout=15)
    try:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        return True
    except httpx.HTTPError as exc:
        # Never log the exception's request URL: it contains the bot token.
        logger.error("Admin alert failed (%s): %s", type(exc).__name__, text)
        return False
    finally:
        if owns_client:
            await client.aclose()
