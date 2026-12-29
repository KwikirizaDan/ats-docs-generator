"""Logging setup. Never log CV contents, tokens or secrets."""

import logging


def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # httpx logs full URLs at INFO, and Telegram API URLs contain the bot token.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    # pypdf warns about malformed but readable PDFs; those warnings are noise.
    logging.getLogger("pypdf").setLevel(logging.ERROR)
