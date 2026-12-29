# JobAgent UG backend

FastAPI, ARQ worker, Postgres. The spec is in `../docs/`. Phases 0 and 1 are done: the crawler, the schema, the scheduled crawl and dedupe.

## Run everything (Docker)

From the repo root:

```bash
docker compose up -d --build          # postgres, redis, migrate, api, worker
curl localhost:8000/health
```

The worker crawls when it starts and then every `CRAWL_INTERVAL_HOURS` (UTC hours 0, 6, 12 and 18 by default). If ports 5432, 6379 or 8000 are already in use, set `POSTGRES_PORT`, `REDIS_PORT` or `API_PORT`.

## Local development

```bash
cd backend
python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"   # bin/ on Linux and macOS
cp .env.example .env                       # point DATABASE_URL at your database
python -m alembic upgrade head
python -m app.crawler.check --pages 1     # Phase 0 check: live fetch, no database
arq app.workers.settings.WorkerSettings    # scheduled crawler
uvicorn app.api.main:app --reload
```

Checks: `pytest`, `ruff check .`, `mypy app`. The tests mock every job site and Telegram.

## Layout

| Path | What |
|---|---|
| `app/crawler/` | `JobSource` protocol, polite HTTP client (robots.txt, rate limit, retries), JSON-LD parser, `sources/` adapters, `registry.py` |
| `app/services/normalize.py` | HTML stripping, titles, locations, dates, dedupe hash (title, company, deadline) |
| `app/services/jobs.py` | Idempotent job storage |
| `app/services/crawl.py` | One crawl pass; alerts the admin when a source lists zero jobs |
| `app/workers/settings.py` | ARQ cron |
| `app/models/` | All tables from `docs/DATA_MODEL.md` |
| `alembic/versions/` | Migrations |

## Adding a source

Write a class with a `name` and an `async def fetch(self) -> list[RawJob]` in `app/crawler/sources/`, register it in `registry.py`, and add tests that use fixture HTML. Check the site's robots.txt and terms first.
