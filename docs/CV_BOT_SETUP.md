# CV bot setup

How to get each setting for the CV bot (the Next.js app in the repo root) and put it online.
JobAgent has its own settings; see `backend/README.md`.

| Setting | Needed? | Where it comes from |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | Yes | @BotFather on Telegram |
| `DEEPSEEK_API_KEY` | Yes | platform.deepseek.com |
| `TELEGRAM_WEBHOOK_SECRET` | Yes | You generate it |
| `PUBLIC_BASE_URL` | Yes | Your hosting provider or domain |
| `TELEGRAM_ADMIN_IDS` | For `/users`, `/block`, `/unblock` | The bot's `/start` message |
| `API_KEY` | No, leave blank | Only if another tool calls the API |

**Never put real values in `.env.example` or commit them.** On the server, enter them in your
host's environment variable settings. On your computer, put them in `.env`, which git ignores.

## 1. Get the values

### TELEGRAM_BOT_TOKEN

1. In Telegram, open **@BotFather** (check for the blue verified tick).
2. Send `/newbot`.
3. Choose a display name, then a username ending in `bot`.
4. Copy the token it sends. It looks like `123456789:AAExampleExample`.

Anyone with the token controls the bot. If it leaks, send `/revoke` to @BotFather and use the
new token. Do not use the same bot for JobAgent: a bot can only have one webhook.

### DEEPSEEK_API_KEY

1. Sign in at <https://platform.deepseek.com>.
2. Open **API keys**, create a key and copy it straight away.
3. Open **Top up** and add balance. Without it, requests fail with `Insufficient Balance`.

### TELEGRAM_WEBHOOK_SECRET

This proves that messages really come from Telegram. Generate it in PowerShell:

```powershell
[guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
```

Use only letters, digits, `_` and `-`.

### PUBLIC_BASE_URL

The public address of the deployed app, for example `https://cv.example.com`. Your host shows it
after you create the app or connect a domain. It must start with `https://`, because Telegram
does not send messages to plain `http://` addresses.

### TELEGRAM_ADMIN_IDS

1. Deploy and connect the bot first (steps 2 and 3).
2. Send `/start` to the bot. The last line shows **Your Telegram ID**.
3. Set `TELEGRAM_ADMIN_IDS` to that number and restart the app.

For several admins, separate the numbers with commas: `111111111,222222222`.

### API_KEY

Leave it blank if people only use the bot. The document and AI addresses then refuse everyone.

If another tool needs the API, generate a value the same way as the webhook secret. The tool must
send it with each request as `Authorization: Bearer <API_KEY>`.

## 2. Deploy

1. Deploy the repo with the `Dockerfile` in the repo root. The app listens on port 3000.
2. Add the settings above to the host's environment variables.
3. Attach permanent storage (a volume) at `/app/data`. **Without it, users, sessions and saved
   documents are lost on every redeploy.**
4. Open `https://your-address/api/health`. It should show `"status":"ok"`.

## 3. Connect the bot

Run this once in PowerShell, and again if the address or the secret changes:

```powershell
$url = "https://your-address"
$secret = "your TELEGRAM_WEBHOOK_SECRET"
Invoke-RestMethod -Method Post "$url/api/telegram/set-webhook" -Headers @{ Authorization = "Bearer $secret" } -ContentType "application/json" -Body '{}'
```

The answer should include `ok : True`. Then send `/start` to the bot, followed by `/new`, and try
one real CV.

## If something goes wrong

| Problem | Likely cause |
|---|---|
| `Insufficient Balance` | Top up the DeepSeek account |
| `Unauthorized` when connecting the bot | The secret in the command differs from the one on the server |
| `TELEGRAM_WEBHOOK_SECRET is not configured` | The setting is missing, or the app was not restarted |
| `No webhook URL provided` | `PUBLIC_BASE_URL` is missing |
| `API_KEY is not configured` | Normal for the document and AI addresses when `API_KEY` is blank |
| The bot does not answer | Run the check below |

This shows the last error Telegram had when sending messages to the app:

```powershell
(Invoke-RestMethod "$url/api/telegram/set-webhook" -Headers @{ Authorization = "Bearer $secret" }).result
```

## Optional settings

| Setting | Default | Purpose |
|---|---|---|
| `MAX_AI_RUNS_PER_DAY` | 20 | AI calls per user per day; one application uses 2 |
| `TELEGRAM_ALLOWED_IDS` | everyone | Only let these Telegram IDs use the bot |
| `DEEPSEEK_MODEL` | `deepseek-flash` | Use `deepseek-v4-pro` instead |
