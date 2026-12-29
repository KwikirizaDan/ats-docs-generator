"""The only place that knows which sources exist. Add new adapters here."""

from app.core.config import Settings
from app.crawler.base import JobSource, KnownUrls
from app.crawler.http import PoliteClient
from app.crawler.sources.brightermonday import BrighterMondayUG


def build_sources(
    client: PoliteClient, settings: Settings, known_urls: KnownUrls
) -> list[JobSource]:
    return [
        BrighterMondayUG(client, max_pages=settings.crawl_max_list_pages, known_urls=known_urls),
    ]
