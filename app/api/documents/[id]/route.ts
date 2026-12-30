import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import {
  deleteDocument,
  getDocument,
  updateDocument,
} from "@/lib/server/db";
import {
  validateCoverLetterData,
  validateCvData,
} from "@/lib/server/validate";
import type { CvData, CoverLetterData } from "@/lib/types";

type Params = { params: Promise<{ id: string }> };

export async function GET(_request: NextRequest, { params }: Params) {
  const { id } = await params;
  const record = await getDocument(id, "any");
  if (!record) {
    return NextResponse.json({ error: "Document not found" }, { status: 404 });
  }
  return NextResponse.json(record);
}

export async function PUT(request: NextRequest, { params }: Params) {
  const { id } = await params;
  let body: Partial<{ name: string; data: CvData | CoverLetterData }>;

  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }

  if (body.data !== undefined) {
    const data =
      body.data && "blocks" in body.data
        ? validateCoverLetterData(body.data)
        : validateCvData(body.data);
    if (!data) {
      return NextResponse.json({ error: "data is invalid" }, { status: 400 });
    }
  }

  const record = await updateDocument(id, {
    name: body.name,
    data: body.data,
  });
  if (!record) {
    return NextResponse.json({ error: "Document not found" }, { status: 404 });
  }
  return NextResponse.json(record);
}

export async function DELETE(_request: NextRequest, { params }: Params) {
  const { id } = await params;
  const record = await getDocument(id, "any");
  if (!record) {
    return NextResponse.json({ error: "Document not found" }, { status: 404 });
  }
  await deleteDocument(id);
  return new NextResponse(null, { status: 204 });
}