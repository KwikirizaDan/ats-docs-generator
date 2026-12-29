from datetime import date
from typing import Any

from pydantic import BaseModel, Field, HttpUrl


class RawJob(BaseModel):
    """A posting as a source returned it. Text fields may still contain HTML."""

    source: str
    url: HttpUrl
    title: str
    company: str | None = None
    location: str | None = None
    description_html: str | None = None
    deadline: str | None = None
    posted_at: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class NormalizedJob(BaseModel):
    """A cleaned posting, ready to store. `hash` is the dedupe key."""

    source: str
    url: str
    hash: str
    title: str
    company: str | None
    location: str | None
    description: str | None
    requirements: dict[str, Any] = Field(default_factory=dict)
    deadline: date | None
    posted_at: date | None
