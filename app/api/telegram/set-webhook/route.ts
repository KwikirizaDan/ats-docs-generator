import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { bearerMatches } from "@/lib/server/auth";
import { publicBaseUrl } from "@/lib/server/config";
import { getBotToken } from "@/lib/server/telegram";

const TELEGRAM_API = "https://api.telegram.org";

async function callTelegram(
  method: string,
  params: unknown,
): Promise<NextResponse> {
  let token: string;
  try {
    token = getBotToken();
  } catch (error) {
    return NextResponse.json(
      { error: error instanceof Error ? error.message : "Missing bot token" },
      { status: 500 },
    );
  }
  try {
    const response = await fetch(`${TELEGRAM_API}/bot${token}/${method}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(params ?? {}),
    });
    const body = (await response.json()) as Record<string, unknown>;
    return NextResponse.json(body, { status: response.ok ? 200 : 502 });
  } catch (error) {
    return NextResponse.json(
      { error: error instanceof Error ? error.message : String(error) },
      { status: 502 },
    );
  }
}

function refuse(request: NextRequest): NextResponse | null {
  const secret = process.env["TELEGRAM_WEBHOOK_SECRET"];
  if (!secret) {
    return NextResponse.json(
      { error: "TELEGRAM_WEBHOOK_SECRET is not configured" },
      { status: 503 },
    );
  }
  return bearerMatches(request.headers, secret)
    ? null
    : NextResponse.json({ error: "Unauthorized" }, { status: 401 });
}

export async function GET(request: NextRequest) {
  const refusal = refuse(request);
  if (refusal) return refusal;
  return callTelegram("getWebhookInfo", {});
}

export async function POST(request: NextRequest) {
  const refusal = refuse(request);
  if (refusal) return refusal;

  let body: { url?: string; drop?: boolean } = {};
  try {
    body = (await request.json()) as { url?: string; drop?: boolean };
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }

  if (body.drop) {
    return callTelegram("deleteWebhook", { drop_pending_updates: true });
  }

  const base = body.url ?? publicBaseUrl();
  if (!base) {
    return NextResponse.json(
      {
        error:
          "No webhook URL provided. Send { url } in the body or set PUBLIC_BASE_URL.",
      },
      { status: 400 },
    );
  }
  const url = `${base.replace(/\/+$/, "")}/api/telegram/webhook`;
  return callTelegram("setWebhook", {
    url,
    secret_token: process.env["TELEGRAM_WEBHOOK_SECRET"],
    allowed_updates: ["message", "callback_query"],
  });
}