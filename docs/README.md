# JobAgent UG

Finds Ugandan jobs, scores them against your profile, and sends a tailored CV and cover letter on Telegram.

## User flow
1. `/start`, give consent, upload a CV (PDF or DOCX).
2. Confirm the parsed profile and set preferences (roles, locations, minimum match).
3. Receive alerts: job, match %, reasons, gaps, link.
4. Tap **Generate**, **Skip** or **Applied**.
5. Receive CV and cover letter as DOCX and PDF. Review, then apply yourself.

Pasting a job description into the chat still works (existing feature).

## Stack
| Part | Choice |
|---|---|
| API and bot webhook | FastAPI, python-telegram-bot |
| Agents | OpenAI Agents SDK (`openai-agents`) |
| Database | PostgreSQL, SQLAlchemy, Alembic |
| Queue and cron | ARQ, Redis |
| Crawler | Our own adapters (AfroJobsPy failed the Day 1 check; see CRAWLER) |
| Web dashboard | Next.js, Clerk |
| Documents | python-docx, LibreOffice for PDF |
| Deploy | Docker Compose on Dokploy |

## Docs
ARCHITECTURE, AI_AGENTS, CRAWLER, DATA_MODEL, ROADMAP, and AGENTS (rules for coding agents).

## Environment
`OPENAI_API_KEY`, `OPENAI_MODEL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `DATABASE_URL`, `REDIS_URL`, `CLERK_SECRET_KEY`
