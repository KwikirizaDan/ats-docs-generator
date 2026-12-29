# Architecture

```mermaid
flowchart LR
  C[Cron] --> S[Crawler worker] --> N[Normalize and dedupe] --> DB[(Postgres)]
  DB --> F[Hard filters] --> M[Matcher agent] --> A[Telegram alert]
  A -->|Generate| W[Writer agent] --> V[Verifier agent] --> D[DOCX and PDF] --> T[Telegram]
  U[Next.js] --> API[FastAPI] --> DB
```

## Services
`web` (Next.js), `api` (FastAPI), `worker` (ARQ), `postgres`, `redis`.

## Folders
```
backend/app/
  api/        routes and webhooks
  agents/     agent definitions, tools, prompts
  crawler/    source adapters
  services/   matching, documents, notifications
  models/     SQLAlchemy
  schemas/    Pydantic
  workers/    ARQ tasks
  core/       config, security, logging
backend/tests/
frontend/
```

## API
| Method | Path | Purpose |
|---|---|---|
| POST | /telegram/webhook | Bot updates (check secret header) |
| POST | /cv | Upload and parse |
| GET, PUT | /profile | Review and edit |
| GET | /matches | Scored jobs |
| POST | /matches/{id}/generate | Queue documents |
| DELETE | /me | Delete all user data |

## Rules
- Crawl each job once, then match it to many users.
- Filter with plain code before calling a model, to control cost.
- Long work runs in the worker, never in the webhook.
- Retries are safe: unique keys stop duplicate alerts.
