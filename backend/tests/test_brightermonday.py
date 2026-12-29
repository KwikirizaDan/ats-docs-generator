from collections.abc import Callable

import httpx
import respx

from app.crawler.http import PoliteClient
from app.crawler.sources.brightermonday import BASE, BrighterMondayUG

ROBOTS = "User-agent: *\nAllow: *\nDisallow: /*q=*\nDisallow: /*page=*\nAllow: *page=2$\n"


def list_page(*slugs: str) -> str:
    links = "".join(
        f'<a href="{BASE}/listings/{s}">Job</a><a href="/listings/{s}">dup</a>' for s in slugs
    )
    return f"<html><body>{links}</body></html>"


def client() -> PoliteClient:
    return PoliteClient("JobAgentUG/test", delay_seconds=0)


async def test_parse_detail(fixture_text: Callable[[str], str]) -> None:
    async with client() as c:
        job = BrighterMondayUG(c).parse_detail(
            f"{BASE}/listings/branch-accountant-abc123", fixture_text("bm_detail.html")
        )
    assert job is not None
    assert job.title == "BRANCH ACCOUNTANT"
    assert job.company == "Example Finance Ltd"
    assert job.location == "Rest of Uganda (Mbale)"
    assert job.deadline == "2027-01-20T00:00:00.000000Z"
    assert job.description_html and "Prepare monthly accounts" in job.description_html
    assert job.extra == {
        "employment_type": "FULL_TIME",
        "industry": "Banking, Finance & Insurance",
        "category": "Accounting, Auditing & Finance",
        "level": "Entry level",
        "months_experience": 12,
        "education": "Bachelors",
    }


async def test_parse_detail_without_jsonld_returns_none() -> None:
    async with client() as c:
        assert BrighterMondayUG(c).parse_detail(f"{BASE}/listings/x", "<html></html>") is None


@respx.mock
async def test_fetch_walks_allowed_pages_and_skips_known(
    fixture_text: Callable[[str], str],
) -> None:
    respx.get(f"{BASE}/robots.txt").respond(200, text=ROBOTS)
    # Specific routes first: a bare /jobs route would also match /jobs?page=N.
    respx.get(f"{BASE}/jobs", params={"page": "2"}).respond(200, text=list_page("b-2", "c-3"))
    page3 = respx.get(f"{BASE}/jobs", params={"page": "3"})  # robots blocks page 3 here
    respx.get(f"{BASE}/jobs").respond(200, text=list_page("a-1", "b-2"))
    detail = fixture_text("bm_detail.html")
    a = respx.get(f"{BASE}/listings/a-1").respond(200, text=detail)
    b = respx.get(f"{BASE}/listings/b-2").respond(200, text=detail)
    respx.get(f"{BASE}/listings/c-3").respond(404)

    seen_lists: list[list[str]] = []

    async def known(urls: list[str]) -> set[str]:
        seen_lists.append(urls)
        return {f"{BASE}/listings/b-2"}

    async with client() as c:
        jobs = await BrighterMondayUG(c, max_pages=5, known_urls=known).fetch()

    assert seen_lists == [[f"{BASE}/listings/{s}" for s in ("a-1", "b-2", "c-3")]]
    assert [str(j.url) for j in jobs] == [f"{BASE}/listings/a-1"]  # b known, c 404
    assert a.called and not b.called and not page3.called


@respx.mock
async def test_fetch_stops_when_list_page_fails() -> None:
    respx.get(f"{BASE}/robots.txt").respond(200, text=ROBOTS)
    respx.get(f"{BASE}/jobs").mock(side_effect=httpx.ConnectError("down"))
    async with PoliteClient("JobAgentUG/test", delay_seconds=0, max_retries=0) as c:
        assert await BrighterMondayUG(c).fetch() == []
