import { NextResponse } from "next/server";
import { after } from "next/server";
import type { NextRequest } from "next/server";
import { secretMatches } from "@/lib/server/auth";
import { botEnabled, handleUpdate } from "@/lib/server/telegram";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 60;

export async function POST(request: NextRequest) {
  if (!botEnabled()) {
    return NextResponse.json(
      { error: "TELEGRAM_BOT_TOKEN is not configured" },
      { status: 500 },
    );
  }

  // The chat id in an update is the user's identity, so only Telegram may send updates.
  const secret = process.env["TELEGRAM_WEBHOOK_SECRET"];
  if (!secret) {
    return NextResponse.json(
      { error: "TELEGRAM_WEBHOOK_SECRET is not configured" },
      { status: 503 },
    );
  }
  if (!secretMatches(request.headers.get("x-telegram-bot-api-secret-token"), secret)) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  let update: Record<string, unknown>;
  try {
    update = (await request.json()) as Record<string, unknown>;
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }

  after(async () => {
    try {
      await handleUpdate(update);
    } catch (error) {
      console.error("Telegram webhook handling failed:", error);
    }
  });

  return NextResponse.json({ ok: true });
}