import { readFileSync, existsSync } from "node:fs";
import path from "node:path";
import { botEnabled, getBotToken, handleUpdate } from "../lib/server/telegram";

const ENV_PATH = path.join(process.cwd(), ".env");
if (existsSync(ENV_PATH)) {
  for (const line of readFileSync(ENV_PATH, "utf8").split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const eq = trimmed.indexOf("=");
    if (eq === -1) continue;
    const key = trimmed.slice(0, eq).trim();
    const value = trimmed.slice(eq + 1).trim();
    if (key && process.env[key] === undefined) {
      process.env[key] = value;
    }
  }
}

const TELEGRAM_API = "https://api.telegram.org";

async function getUpdates(
  offset: number,
): Promise<{ ok: boolean; result?: Record<string, unknown>[] }> {
  const token = getBotToken();
  const response = await fetch(`${TELEGRAM_API}/bot${token}/getUpdates`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      offset,
      timeout: 30,
      allowed_updates: ["message", "callback_query"],
    }),
  });
  return (await response.json()) as {
    ok: boolean;
    result?: Record<string, unknown>[];
  };
}

async function poll(): Promise<void> {
  console.log("ATS Docs Generator Telegram bot (long polling)");
  console.log("Usage: /help in the chat. Ctrl+C to stop.\n");

  let offset = 0;
  let consecutiveErrors = 0;

  while (true) {
    try {
      const payload = await getUpdates(offset);
      if (!payload.ok) {
        throw new Error(`getUpdates returned ok:false`);
      }
      consecutiveErrors = 0;
      for (const update of payload.result ?? []) {
        const updateId = Number(update.update_id ?? 0);
        try {
          await handleUpdate(update);
        } catch (error) {
          console.error("handleUpdate failed:", error);
        }
        offset = Math.max(offset, updateId + 1);
      }
    } catch (error) {
      consecutiveErrors += 1;
      const detail = error instanceof Error ? error.message : String(error);
      console.error(`getUpdates error (${consecutiveErrors}):`, detail);
      if (consecutiveErrors >= 10) {
        throw new Error("Too many consecutive errors, giving up.");
      }
      await new Promise((resolve) => setTimeout(resolve, 3000 * consecutiveErrors));
    }
  }
}

if (!botEnabled()) {
  console.error(
    "TELEGRAM_BOT_TOKEN is not set. Run with: TELEGRAM_BOT_TOKEN=... npm run bot",
  );
  process.exitCode = 1;
} else {
  poll().catch((error) => {
    console.error("Bot stopped:", error);
    process.exitCode = 1;
  });
}