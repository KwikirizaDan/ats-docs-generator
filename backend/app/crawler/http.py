"""A polite HTTP client: honest user agent, robots.txt, per-host rate limit, retries."""

import asyncio
import logging
import time
from types import TracebackType
from urllib.parse import urlsplit

import httpx

from app.crawler.robots import RobotsRules

logger = logging.getLogger(__name__)

RETRY_STATUSES = {429, 500, 502, 503, 504}


class BlockedByRobots(Exception):
    pass


class PoliteClient:
    def __init__(
        self,
        user_agent: str,
        delay_seconds: float = 2.0,
        timeout: float = 30.0,
        max_retries: int = 3,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.user_agent = user_agent
        self.delay_seconds = delay_seconds
        self.max_retries = max_retries
        self._client = httpx.AsyncClient(
            headers={"User-Agent": user_agent},
            timeout=timeout,
            follow_redirects=True,
            transport=transport,
        )
        self._robots: dict[str, RobotsRules] = {}
        self._last_request: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def __aenter__(self) -> "PoliteClient":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self._client.aclose()

    async def _rules_for(self, host_root: str) -> RobotsRules:
        if host_root not in self._robots:
            try:
                resp = await self._client.get(f"{host_root}/robots.txt")
                text = resp.text if resp.status_code == 200 else ""
            except httpx.HTTPError:
                logger.warning("Could not read robots.txt for %s; skipping host", host_root)
                text = "User-agent: *\nDisallow: /"
            self._robots[host_root] = RobotsRules.parse(text, self.user_agent)
        return self._robots[host_root]

    async def _throttle(self, host: str) -> None:
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:
            wait = self._last_request.get(host, 0.0) + self.delay_seconds - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request[host] = time.monotonic()

    async def get_text(self, url: str) -> str:
        parts = urlsplit(url)
        root = f"{parts.scheme}://{parts.netloc}"
        if not (await self._rules_for(root)).can_fetch(url):
            raise BlockedByRobots(url)

        for attempt in range(self.max_retries + 1):
            await self._throttle(parts.netloc)
            try:
                resp = await self._client.get(url)
            except httpx.TransportError:
                if attempt == self.max_retries:
                    raise
            else:
                if resp.status_code not in RETRY_STATUSES or attempt == self.max_retries:
                    resp.raise_for_status()
                    return resp.text
            await asyncio.sleep(self.delay_seconds * 2**attempt)
        raise AssertionError("unreachable")
