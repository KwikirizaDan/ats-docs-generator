"""FastAPI app. Routes stay thin; feature routes arrive with their roadmap phase."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import make_engine, make_sessionmaker
from app.core.logging import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    setup_logging(settings.log_level)
    engine = make_engine(settings.database_url)
    app.state.sessions = make_sessionmaker(engine)
    yield
    await engine.dispose()


app = FastAPI(title="JobAgent UG", lifespan=lifespan)


@app.get("/health")
async def health(request: Request) -> dict[str, str]:
    async with request.app.state.sessions() as session:
        await session.execute(text("SELECT 1"))
    return {"status": "ok"}
