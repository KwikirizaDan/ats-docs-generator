"""Phase 0 crawler check: fetch from every source once and print a sample. No database.

python -m app.crawler.check --pages 1 --limit 5
"""

import argparse
import asyncio
from datetime import date

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.crawler.http import PoliteClient
from app.crawler.registry import build_sources
from app.services.normalize import normalize_job


async def _nothing_known(urls: list[str]) -> set[str]:
    return set()


async def main(pages: int, limit: int) -> None:
    settings = get_settings().model_copy(update={"crawl_max_list_pages": pages})
    setup_logging(settings.log_level)
    async with PoliteClient(
        settings.crawler_user_agent, delay_seconds=settings.crawl_request_delay_seconds
    ) as client:
        for source in build_sources(client, settings, _nothing_known):
            raw = await source.fetch()
            jobs = [j for r in raw if (j := normalize_job(r, date.today()))]
            print(f"\n{source.name}: {len(raw)} fetched, {len(jobs)} usable")
            for job in jobs[:limit]:
                desc = len(job.description or "")
                print(f"- {job.title} | {job.company} | {job.location} | deadline {job.deadline}")
                print(f"  {job.url}  (description {desc} chars)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pages", type=int, default=1)
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    asyncio.run(main(args.pages, args.limit))
