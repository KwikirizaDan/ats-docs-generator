import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { bearerMatches } from "@/lib/server/auth";

// Every API route needs API_KEY except these, so new routes are private by default.
const PUBLIC_ROUTES: { methods: string[]; path: RegExp }[] = [
  { methods: ["GET", "HEAD"], path: /^\/api\/health$/ },
  { methods: ["GET", "HEAD"], path: /^\/api\/templates$/ },
  // Download links carry an unguessable id.
  { methods: ["GET", "HEAD"], path: /^\/api\/files\/[^/]+$/ },
  // These two check TELEGRAM_WEBHOOK_SECRET themselves.
  { methods: ["POST"], path: /^\/api\/telegram\/webhook$/ },
  { methods: ["GET", "POST"], path: /^\/api\/telegram\/set-webhook$/ },
];

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const isPublic = PUBLIC_ROUTES.some(
    (route) => route.methods.includes(request.method) && route.path.test(pathname),
  );
  if (isPublic) return NextResponse.next();

  const apiKey = process.env["API_KEY"];
  if (!apiKey) {
    return NextResponse.json({ error: "API_KEY is not configured" }, { status: 503 });
  }
  if (!bearerMatches(request.headers, apiKey)) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }
  return NextResponse.next();
}

export const config = { matcher: "/api/:path*" };
