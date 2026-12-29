# Crawler

## Base project
[AfroJobsPy](https://github.com/Hailegiorgisy/afrojobspy) (MIT) lists BrighterMonday and Fuzu for Kenya and Uganda. Not yet tested by us.

Fallbacks: [this JobSpy fork](https://github.com/ianmuriuki/JobSpy) (check Uganda support), or our own Scrapy or Playwright adapters.

## Day 1 check
Run it for 3 searches. Confirm the results are Ugandan, links open, and descriptions are complete. If not, switch to a fallback.

## Day 1 result (2026-12-29)
AfroJobsPy failed. With `country="uganda"`, its registry builds the BrighterMonday scraper with the Kenyan `.co.ke` domain, so every result was Kenyan. Fuzu returned nothing and is hard-coded to "Kenya". No result had a description, a deadline or a real company. Its keyword search also uses `?q=`, which BrighterMonday's robots.txt disallows.

We use our own adapters instead (`backend/app/crawler/sources/`). The first is `brightermonday_ug`. It walks `/jobs` and `?page=2..10`, the only pages robots.txt allows, then reads the schema.org `JobPosting` JSON-LD on each detail page. That gives the title, company, description, deadline, employment type, experience and education. The town comes from the page's location link. Detail pages are only fetched for URLs we have not stored yet. A full run takes about 5 minutes and finds about 160 live jobs.

## Adapter
```python
class JobSource(Protocol):
    name: str
    async def fetch(self) -> list[RawJob]: ...
```
The rest of the app never imports the library directly. Pin it to a commit.

## Preprocessing
Strip HTML, normalize titles, locations and dates, drop expired posts, dedupe by hash of title, company and deadline.

## Operations
- Run every 6 hours, rate limited, with an honest user agent.
- Check robots.txt and terms per site. Where scraping is blocked, use job alerts or ask permission.
- Alert the admin when a source returns zero jobs.
