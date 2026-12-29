"""Turn RawJob into NormalizedJob: strip HTML, tidy fields, parse dates, build the dedupe hash."""

import hashlib
import re
from datetime import date, datetime

from bs4 import BeautifulSoup

from app.schemas.job import NormalizedJob, RawJob

_SPACE = re.compile(r"[ \t\xa0\ufffd]+")  # nbsp, replacement char
_BLANKS = re.compile(r"\n{3,}")
_KEY_CHARS = re.compile(r"[^a-z0-9]+")
_DATE_FORMATS = ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y", "%d/%m/%Y")


def strip_html(html: str | None) -> str | None:
    if not html:
        return None
    text = BeautifulSoup(html, "lxml").get_text("\n")
    lines = [_SPACE.sub(" ", line).strip() for line in text.splitlines()]
    cleaned = _BLANKS.sub("\n\n", "\n".join(lines)).strip()
    return cleaned or None


def clean_line(value: str | None) -> str | None:
    if not value:
        return None
    text = _SPACE.sub(" ", strip_html(value) or "").replace("\n", " ").strip()
    return text or None


def normalize_title(title: str) -> str:
    text = clean_line(title) or ""
    # "SENIOR ACCOUNTANT" -> "Senior Accountant"; leave mixed case alone.
    letters = [c for c in text if c.isalpha()]
    if letters and all(c.isupper() for c in letters) and len(letters) > 4:
        text = text.title()
    return text


def normalize_location(location: str | None) -> str | None:
    text = clean_line(location)
    if not text:
        return None
    parts: list[str] = []
    for part in (p.strip() for p in text.split(",")):
        if part and part.lower() not in (p.lower() for p in parts):
            parts.append(part)
    return ", ".join(parts) or None


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    text = value.strip()
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _key(value: str | None) -> str:
    return _KEY_CHARS.sub(" ", (value or "").lower()).strip()


def job_hash(title: str, company: str | None, deadline: date | None) -> str:
    """Same job on two boards, or relisted under a new URL, gets the same hash."""
    raw = "|".join([_key(title), _key(company), deadline.isoformat() if deadline else ""])
    return hashlib.sha256(raw.encode()).hexdigest()


def is_expired(deadline: date | None, today: date) -> bool:
    return deadline is not None and deadline < today


def normalize_job(raw: RawJob, today: date) -> NormalizedJob | None:
    """Return None for posts we should not store (expired, or no usable title)."""
    title = normalize_title(raw.title)
    if not title:
        return None
    deadline = parse_date(raw.deadline)
    if is_expired(deadline, today):
        return None
    company = clean_line(raw.company)
    return NormalizedJob(
        source=raw.source,
        url=str(raw.url),
        hash=job_hash(title, company, deadline),
        title=title,
        company=company,
        location=normalize_location(raw.location),
        description=strip_html(raw.description_html),
        requirements=dict(raw.extra),
        deadline=deadline,
        posted_at=parse_date(raw.posted_at),
    )
