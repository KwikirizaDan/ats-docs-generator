"""FastAPI app. Routes stay thin; feature routes arrive with their roadmap phase."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from arq import create_pool
from arq.connections import RedisSettings
from fastapi import FastAPI, Request
from sqlalchemy import text

from app.api import telegram
from app.core.config import get_settings
from app.core.db import make_engine, make_sessionmaker
from app.core.logging import setup_logging
from app.services.onboarding import Onboarding
from app.services.storage import PrivateStorage


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    setup_logging(settings.log_level)
    engine = make_engine(settings.database_url)
    app.state.settings = settings
    app.state.sessions = make_sessionmaker(engine)
    app.state.telegram = None
    redis = await create_pool(RedisSettings.from_dsn(settings.redis_url))

    async def enqueue(function: str, **kwargs: Any) -> None:
        await redis.enqueue_job(function, **kwargs)

    if settings.telegram_bot_token is not None:
        onboarding = Onboarding(
            settings, app.state.sessions, PrivateStorage(settings.storage_dir), enqueue=enqueue
        )
        application = telegram.build_application(
            settings.telegram_bot_token.get_secret_value(), onboarding
        )
        await application.initialize()
        app.state.telegram = application
    try:
        yield
    finally:
        if app.state.telegram is not None:
            await app.state.telegram.shutdown()
        await redis.aclose()
        await engine.dispose()


app = FastAPI(title="JobAgent UG", lifespan=lifespan)
app.include_router(telegram.router)


@app.get("/health")
async def health(request: Request) -> dict[str, str]:
    async with request.app.state.sessions() as session:
        await session.execute(text("SELECT 1"))
    return {"status": "ok"}
