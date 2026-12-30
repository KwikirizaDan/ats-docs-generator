# JobAgent UG backend

FastAPI, ARQ worker, Postgres. The spec is in `../docs/`.

| Phase | Status |
|---|---|
| 0–1 | Crawler, schema, scheduled crawl, dedupe |
| 2 | Telegram onboarding: consent, CV upload, Profile agent, grounding check, confirm or edit, preferences, `/delete` |

## Phase 2: Telegram onboarding

1. `/start` asks for consent (CV stored privately, processed by the AI provider, `/delete` at any time).
2. The user sends a PDF or DOCX (5 MB max). The webhook checks it and queues `process_cv`.
3. The worker downloads the file, extracts the text (including Word tables and headers), and stores the file privately. The **Profile agent** (OpenAI Agents SDK, no tools; DeepSeek when `DEEPSEEK_API_KEY` is set, otherwise OpenAI) then turns the text into a profile.
4. A plain-code **grounding check** lists any name, skill, employer, year or phone number it cannot find in the CV, and the user sees those as "please check" items.
5. The user taps **Confirm**, or **Edit** to reply with a correction in plain words, which queues `revise_profile` and creates a new profile version. Corrections count as evidence.
6. Confirming fills in preferences from the profile. `/roles`, `/locations` and `/minscore` change them.

Each agent run records its tokens and cost in `agent_runs`. Each user is limited to `MAX_PROFILE_RUNS_PER_DAY` runs. Tracing is off by default so CV text stays out of the OpenAI dashboard.

To try the agent on a local CV without the bot or a database: `python -m app.agents.check_profile path/to/cv.pdf`.

To run the bot locally without a public URL, set `TELEGRAM_BOT_TOKEN` and `DEEPSEEK_API_KEY` in `backend/.env`, then from the repo root: `docker compose up -d --build worker bot`. Use a test bot: polling does not work while a webhook is set.

To connect a deployed bot: set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_WEBHOOK_SECRET`, serve the API over HTTPS, then run `python -m app.api.set_webhook https://your-domain`.

The REST routes `/cv` and `/profile` arrive with Clerk sign-in in phase 5, because they need a signed-in user to know whose data to return.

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
