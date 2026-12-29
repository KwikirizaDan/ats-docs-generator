from collections.abc import Awaitable, Callable
from typing import Protocol

from app.schemas.job import RawJob

# Lets a source skip detail pages for URLs already in the database (crawl each job once).
KnownUrls = Callable[[list[str]], Awaitable[set[str]]]


class JobSource(Protocol):
    name: str

    async def fetch(self) -> list[RawJob]: ...
