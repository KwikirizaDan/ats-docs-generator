# ATS Docs Generator

Backend API (Next.js 16, App Router) that generates ATS-friendly **PDF / DOCX / HTML**
documents from Mustache HTML templates. Build an API-first service you can plug into
**Telegram** (bot) and **Make.com** (HTTP/webhook modules).

## Quick start

```bash
npm install
npm run seed    # optional: loads two demo documents
npm run dev     # http://localhost:3000
```

Configuration lives in environment variables — see `.env.example`.

## Data model

Documents are typed JSON (`lib/types.ts`):

- **CV** (`CvData`): `fullName`, `summary`, `skills`, `experience[]`, `education[]`, …
- **Cover letter** (`CoverLetterData`): `fullName`, `recipientName`, `company`, `blocks[]` (paragraph/bullets)

Templates are declared in `templates/manifest.json`.

## API

| Method | Route | Description |
| --- | --- | --- |
| GET | `/api/health` | Liveness probe |
| GET | `/api/templates?category=cv\|cl` | List templates |
| GET | `/api/documents?kind=cv\|cl` | List saved documents |
| POST | `/api/documents` | Create a document (`{ kind, name, data }`) |
| GET/PUT/DELETE | `/api/documents/:id` | Read / update / delete a document |
| POST | `/api/generate` | Render a document → stored file + download URL |
| GET/DELETE | `/api/files/:id` | Download / delete a generated file |
| POST | `/api/ai/generate` | Draft CV/cover-letter data with Gemini (JSON output, validated) |
| POST | `/api/ai/extract` | Parse an uploaded CV file (PDF/DOCX) into `CvData` (multipart `file` + optional `jobDescription`) |

### Generate — Make.com friendly

```http
POST /api/generate
Content-Type: application/json

{
  "templateId": "cv_classic_chronological",
  "format": "pdf",                    // pdf (default) | docx | html
  "documentId": "<saved-document-id>",// OR
  "data": { ...CvData... }
}
```

Default response is JSON with a downloadable URL:

```json
{
  "file": {
    "id": "…",
    "filename": "cv_classic_chronological.pdf",
    "contentType": "application/pdf",
    "size": 48123,
    "url": "https://your-domain/api/files/<id>"
  }
}
```

Set `"store": false` to get the raw file bytes back instead (previous behaviour).
Set `PUBLIC_BASE_URL` so generated URLs are absolute.

## AI generation (Gemini)

`POST /api/ai/generate` drafts structured document data with Gemini and returns
JSON you can feed straight into `/api/generate` (or `/api/documents`).

```http
POST /api/ai/generate
Content-Type: application/json

{
  "kind": "cv",
  "targetTitle": "Senior React Engineer",
  "jobDescription": "...",
  "cv": { "fullName": "Sarah Collins", ... existing facts ... }
}
```

Responses:

```json
{ "data": { ...validated CvData... } }
```

Use `"kind": "cl"` for a cover letter, with `position`, `company`,
`jobDescription` and either `cv` (CvData) or `cvText` (plain resume text).
Output is validated against the same schemas as the REST API before it is returned.

### Extract a CV from an uploaded file

`POST /api/ai/extract` accepts a **multipart/form-data** upload of the candidate's
own CV and returns validated `CvData` (same shape as above).

- `file` — the CV. **PDF** is sent to Gemini as an image; **DOCX** is converted to
  text first with `mammoth` (no resumable formatting lost, minimal token cost).
- `jobDescription` (optional) — when supplied, Gemini reorders/phrases the summary
  and skills for relevance without inventing facts.

```bash
curl -X POST https://your-domain/api/ai/extract \
  -F "file=@candidate-cv.pdf;type=application/pdf" \
  -F "jobDescription=Senior React Engineer with 5 years... "
```

Configure in `.env`: `GEMINI_AI=<key>` (free key from aistudio.google.com) and
optionally `GEMINI_MODEL` (defaults to `gemini-flash-latest`).

> Note: free Gemini tiers may use your prompts for training. Do not send client
> CV data through the free tier if you must keep it private — use a paid tier or
> Groq/OpenRouter instead.

## Telegram bot

Two modes — use webhook for public deploys, polling when running locally.

### 1. Webhook mode (public deploy + Docker)

1. Set `TELEGRAM_BOT_TOKEN`, and optionally `TELEGRAM_ALLOWED_IDS` (comma-separated
   numeric chat ids; empty = everyone) and `TELEGRAM_WEBHOOK_SECRET`.
2. Register Telegram → your app:

```bash
curl -X POST https://your-domain/api/telegram/set-webhook \
  -H "content-type: application/json" \
  -d '{ "url": "https://your-domain" }'
```

The secret, when set, is sent to Telegram and verified on every update.

### 2. Polling mode (local dev)

```bash
TELEGRAM_BOT_TOKEN=123:abc npm run bot
```

### Application wizard (recommended flow)

Send any of: `/new`, `/start`, or press **Start a new application**, then:

1. Paste the **job posting** — first line = job title, the rest = description
   (add `Company: <name>` on its own line if known).
2. Upload the candidate's **CV** as PDF or Word (.docx).
3. Pick a **CV template** from the inline buttons.
4. Pick a **cover letter template**.
5. The bot extracts the CV (Gemini + `mammoth`), writes a tailored cover letter,
   and sends back **CV + cover letter in PDF and DOCX** (4 files).

Send `/cancel` to abort an application at any step.

### Bot commands

```
/start, /help                 usage
/new                          start an application wizard
/cancel                       abort the current operation
/templates [cv|cl]            list templates
/list [cv|cl]                 list saved documents
/get <documentId>             show a document
/import cv <name> <json>      save a CV (JSON = CvData)
/import cl <name> <json>      save a cover letter (JSON = CoverLetterData)
/generate <documentId> <templateId> [pdf|docx|html]
/delete <documentId>
```

Example:

```
/import cv Sarah { "fullName": "Sarah Collins", "summary": "...", "skills": ["React", "TypeScript"], "experience": [], "education": [] }
/generate a1b2c3d4 cv_minimalist pdf
```

The bot uploads the generated file directly into the chat.

## Make.com integration

- **Calling the API**: use Make.com's **HTTP module** → `POST /api/generate` with the
  JSON above, then read `file.url`, or use **Download a file** on `/api/files/{id}` and
  add it to a Google Drive / email / etc.
- **Reacting to incoming data**: point a Make.com **Webhook** at an endpoint you build
  (e.g. a Jotform → webhook → `/api/generate` scenario). The API is stateless enough to
  accept inline `data`, so you can skip `/api/documents` entirely.
- **From Telegram**: the bot already handles import + generate; you can also chain a
  Make.com scenario that calls `/api/generate` and posts the downloaded file back via
  **Telegram → Send a Document**.

## Deployment

Container deployment is required for disk-backed storage (SQLite + generated files) and
PDF rendering (headless Chromium). A `Dockerfile` is included.

```bash
docker build -t ats-docs-generator .
docker run -p 3000:3000 \
  -e TELEGRAM_BOT_TOKEN=... \
  -e PUBLIC_BASE_URL=https://your-domain \
  -v ats-data:/app/data \
  ats-docs-generator
```

Notes:

- Mount a volume at `/app/data` (or set `DATA_DIR`) so the database and files persist.
- Works on Railway / Render / Fly.io / any container host with a volume. Buildpacks
  (e.g. Vercel functions) are **not** a fit: the filesystem is ephemeral and Puppeteer
  is unavailable.

## Scripts

- `npm run dev` — dev server
- `npm run build` / `npm run start` — production build/serve
- `npm run seed` — load demo documents
- `npm run bot` — run the Telegram bot via long polling
- `npm run lint` — eslint