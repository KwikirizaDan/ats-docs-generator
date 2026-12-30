import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import {
  createDocument,
  listDocuments,
} from "@/lib/server/db";
import {
  validateCoverLetterData,
  validateCvData,
} from "@/lib/server/validate";
import type { DocumentInput, TemplateCategory } from "@/lib/types";

export async function GET(request: NextRequest) {
  const kind = request.nextUrl.searchParams.get("kind");
  const query: TemplateCategory | undefined =
    kind === "cv" || kind === "cl" ? kind : undefined;
  return NextResponse.json({ documents: await listDocuments("any", query) });
}

export async function POST(request: NextRequest) {
  let body: Partial<DocumentInput>;

  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }

  if (!body.kind || (body.kind !== "cv" && body.kind !== "cl")) {
    return NextResponse.json(
      { error: "kind must be 'cv' or 'cl'" },
      { status: 400 },
    );
  }
  if (typeof body.name !== "string" || !body.name.trim()) {
    return NextResponse.json({ error: "name is required" }, { status: 400 });
  }

  const data =
    body.kind === "cv"
      ? validateCvData(body.data)
      : validateCoverLetterData(body.data);

  if (!data) {
    return NextResponse.json(
      { error: `data is invalid for kind '${body.kind}'` },
      { status: 400 },
    );
  }

  const record = await createDocument({ kind: body.kind, name: body.name, data });
  return NextResponse.json(record, { status: 201 });
}