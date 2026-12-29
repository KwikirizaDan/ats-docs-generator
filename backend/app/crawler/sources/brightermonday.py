"""BrighterMonday Uganda (brightermonday.co.ug).

Listing pages give links; each detail page carries a schema.org JobPosting in JSON-LD.
robots.txt blocks `?q=` searches and only allows `?page=2..10`, so we walk the
unfiltered `/jobs` list and stay within those pages.
"""

import logging
import re

import httpx
from bs4 import BeautifulSoup
from pydantic import ValidationError

from app.crawler.base import KnownUrls
from app.crawler.http import BlockedByRobots, PoliteClient
from app.crawler.jsonld import extract_job_posting, posting_company, posting_location
from app.schemas.job import RawJob

logger = logging.getLogger(__name__)

BASE = "https://www.brightermonday.co.ug"
LISTING_RE = re.compile(r'href="((?:https://www\.brightermonday\.co\.ug)?/listings/[a-z0-9-]+)')
MAX_ALLOWED_PAGE = 10


async def _nothing_known(urls: list[str]) -> set[str]:
    return set()


def page_location(html: str) -> str | None:
    """JSON-LD only says "Uganda". The page title says "<Title> in <Region>", and a
    `/jobs/<region>` link shows the town, e.g. "Rest of Uganda (Mbale)"."""
    soup = BeautifulSoup(html, "lxml")
    meta = soup.find("meta", attrs={"property": "og:title"})
    content = meta.get("content") if meta else None
    if not isinstance(content, str) or " in " not in content:
        return None
    region = content.rsplit(" in ", 1)[1].strip()
    for link in soup.find_all("a", href=re.compile(r"/jobs/[a-z-]+$")):
        text = " ".join(link.get_text().split())
        if text.startswith(region):
            return text
    return region or None


class BrighterMondayUG:
    name = "brightermonday_ug"

    def __init__(
        self, client: PoliteClient, max_pages: int = 10, known_urls: KnownUrls = _nothing_known
    ) -> None:
        self.client = client
        self.max_pages = min(max_pages, MAX_ALLOWED_PAGE)
        self.known_urls = known_urls

    def _page_url(self, page: int) -> str:
        return f"{BASE}/jobs" if page == 1 else f"{BASE}/jobs?page={page}"

    async def _listing_urls(self) -> list[str]:
        urls: list[str] = []
        for page in range(1, self.max_pages + 1):
            try:
                html = await self.client.get_text(self._page_url(page))
            except (httpx.HTTPError, BlockedByRobots) as exc:
                logger.warning("%s: list page %d failed: %s", self.name, page, exc)
                break
            new = [
                link if link.startswith("http") else BASE + link
                for link in LISTING_RE.findall(html)
            ]
            new = [u for u in dict.fromkeys(new) if u not in urls]
            if not new:
                break
            urls.extend(new)
        return urls

    def parse_detail(self, url: str, html: str) -> RawJob | None:
        posting = extract_job_posting(html)
        if not posting or not posting.get("title"):
            return None
        experience = posting.get("experienceRequirements")
        education = posting.get("educationRequirements")
        extra = {
            "employment_type": posting.get("employmentType"),
            "industry": posting.get("industry"),
            "category": posting.get("occupationalCategory"),
            "level": posting.get("qualifications"),
            "months_experience": experience.get("monthsOfExperience")
            if isinstance(experience, dict)
            else None,
            "education": education.get("@id", "").rsplit("/", 1)[-1] or None
            if isinstance(education, dict)
            else education,
        }
        try:
            return RawJob(
                source=self.name,
                url=url,
                title=str(posting["title"]),
                company=posting_company(posting),
                location=page_location(html) or posting_location(posting),
                description_html=posting.get("description"),
                deadline=posting.get("validThrough"),
                posted_at=posting.get("datePosted"),
                extra={k: v for k, v in extra.items() if v},
            )
        except ValidationError as exc:
            logger.warning("%s: bad posting at %s: %s", self.name, url, exc.error_count())
            return None

    async def fetch(self) -> list[RawJob]:
        urls = await self._listing_urls()
        known = await self.known_urls(urls)
        jobs: list[RawJob] = []
        for url in urls:
            if url in known:
                continue
            try:
                html = await self.client.get_text(url)
            except (httpx.HTTPError, BlockedByRobots) as exc:
                logger.warning("%s: detail failed %s: %s", self.name, url, exc)
                continue
            if job := self.parse_detail(url, html):
                jobs.append(job)
        logger.info(
            "%s: %d listed, %d already known, %d fetched",
            self.name,
            len(urls),
            len(known),
            len(jobs),
        )
        return jobs
