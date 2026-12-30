import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import {
  aiEnabled,
  generateCoverLetter,
  generateCv,
  getModel,
} from "@/lib/server/ai";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  return NextResponse.json({ enabled: aiEnabled(), model: getModel() });
}

export async function POST(request: NextRequest) {
  if (!aiEnabled()) {
    return NextResponse.json(
      {
        error:
          "DEEPSEEK_API_KEY is not configured. Add your DeepSeek API key to .env (see .env.example).",
      },
      { status: 500 },
    );
  }

  let body: Record<string, unknown>;
  try {
    body = (await request.json()) as Record<string, unknown>;
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }

  try {
    if (body.kind === "cv") {
      const data = await generateCv({
        targetTitle:
          typeof body.targetTitle === "string" ? body.targetTitle : undefined,
        jobDescription:
          typeof body.jobDescription === "string"
            ? body.jobDescription
            : undefined,
        existing:
          typeof body.cv === "object" && body.cv !== null
            ? (body.cv as Parameters<typeof generateCv>[0]["existing"])
            : undefined,
      });
      return NextResponse.json({ data });
    }

    if (body.kind === "cl") {
      const data = await generateCoverLetter({
        position:
          typeof body.position === "string" ? body.position : undefined,
        company:
          typeof body.company === "string" ? body.company : undefined,
        jobDescription:
          typeof body.jobDescription === "string"
            ? body.jobDescription
            : undefined,
        cv:
          typeof body.cv === "object" && body.cv !== null
            ? (body.cv as Parameters<typeof generateCoverLetter>[0]["cv"])
            : undefined,
        cvText:
          typeof body.cvText === "string" ? body.cvText : undefined,
      });
      return NextResponse.json({ data });
    }

    return NextResponse.json(
      { error: "kind must be 'cv' or 'cl'" },
      { status: 400 },
    );
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return NextResponse.json({ error: message }, { status: 502 });
  }
}