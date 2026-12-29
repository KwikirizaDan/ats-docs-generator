import httpx
import pytest
import respx

from app.crawler.http import BlockedByRobots, PoliteClient

SITE = "https://jobs.example"


@respx.mock
async def test_sends_user_agent_and_retries_transient_errors() -> None:
    respx.get(f"{SITE}/robots.txt").respond(404)
    route = respx.get(f"{SITE}/jobs").mock(
        side_effect=[httpx.Response(503), httpx.Response(429), httpx.Response(200, text="ok")]
    )
    async with PoliteClient("JobAgentUG/test", delay_seconds=0) as client:
        assert await client.get_text(f"{SITE}/jobs") == "ok"
    assert route.call_count == 3
    assert route.calls[0].request.headers["User-Agent"] == "JobAgentUG/test"


@respx.mock
async def test_gives_up_after_max_retries() -> None:
    respx.get(f"{SITE}/robots.txt").respond(404)
    respx.get(f"{SITE}/jobs").respond(503)
    async with PoliteClient("JobAgentUG/test", delay_seconds=0, max_retries=1) as client:
        with pytest.raises(httpx.HTTPStatusError):
            await client.get_text(f"{SITE}/jobs")


@respx.mock
async def test_robots_block_and_cache() -> None:
    robots = respx.get(f"{SITE}/robots.txt").respond(200, text="User-agent: *\nDisallow: /private")
    respx.get(f"{SITE}/a").respond(200, text="a")
    page = respx.get(f"{SITE}/private/1")
    async with PoliteClient("JobAgentUG/test", delay_seconds=0) as client:
        await client.get_text(f"{SITE}/a")
        with pytest.raises(BlockedByRobots):
            await client.get_text(f"{SITE}/private/1")
    assert robots.call_count == 1
    assert not page.called


@respx.mock
async def test_unreachable_robots_means_do_not_crawl() -> None:
    respx.get(f"{SITE}/robots.txt").mock(side_effect=httpx.ConnectError("down"))
    async with PoliteClient("JobAgentUG/test", delay_seconds=0) as client:
        with pytest.raises(BlockedByRobots):
            await client.get_text(f"{SITE}/jobs")
