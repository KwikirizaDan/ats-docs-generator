import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { aiEnabled, extractCvFromFile } from "@/lib/server/ai";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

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

  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    return NextResponse.json({ error: "Invalid body" }, { status: 400 });
  }

  const file = form.get("file");
  if (!(file instanceof File)) {
    return NextResponse.json(
      { error: "Multipart form data with a 'file' field is required" },
      { status: 400 },
    );
  }

  const jobDescriptionRaw = form.get("jobDescription");
  const jobDescription =
    typeof jobDescriptionRaw === "string" && jobDescriptionRaw.trim()
      ? jobDescriptionRaw
      : undefined;

  const buffer = Buffer.from(await file.arrayBuffer());
  try {
    const data = await extractCvFromFile(
      { buffer, filename: file.name, contentType: file.type },
      jobDescription,
    );
    return NextResponse.json({ data, filename: file.name });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return NextResponse.json({ error: message }, { status: 502 });
  }
}