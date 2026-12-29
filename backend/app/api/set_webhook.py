"""Point the Telegram bot at this API.

python -m app.api.set_webhook https://your-domain.example
"""

import asyncio
import sys

from telegram import Bot, Update

from app.core.config import get_settings


async def main(base_url: str) -> None:
    settings = get_settings()
    if settings.telegram_bot_token is None or settings.telegram_webhook_secret is None:
        sys.exit("Set TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_SECRET first.")
    async with Bot(settings.telegram_bot_token.get_secret_value()) as bot:
        await bot.set_webhook(
            url=f"{base_url.rstrip('/')}/telegram/webhook",
            secret_token=settings.telegram_webhook_secret.get_secret_value(),
            allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY],
            drop_pending_updates=True,
        )
        info = await bot.get_webhook_info()
    print(f"Webhook set: {info.url} (pending updates: {info.pending_update_count})")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not sys.argv[1].startswith("https://"):
        sys.exit("Usage: python -m app.api.set_webhook https://your-domain.example")
    asyncio.run(main(sys.argv[1]))
