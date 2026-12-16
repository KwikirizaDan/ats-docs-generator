import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { getFileRecord } from "@/lib/server/db";
import { readStoredFile, removeStoredFile } from "@/lib/server/files";

type Params = { params: Promise<{ id: string }> };

export async function GET(_request: NextRequest, { params }: Params) {
  const { id } = await params;
  const record = await getFileRecord(id);
  if (!record) {
    return NextResponse.json({ error: "File not found" }, { status: 404 });
  }
  const bytes = await readStoredFile(record);
  return new Response(new Uint8Array(bytes), {
    headers: {
      "content-type": record.contentType,
      "content-disposition": `attachment; filename="${record.filename}"`,
      "cache-control": "no-store",
    },
  });
}

export async function DELETE(_request: NextRequest, { params }: Params) {
  const { id } = await params;
  const removed = await removeStoredFile(id);
  if (!removed) {
    return NextResponse.json({ error: "File not found" }, { status: 404 });
  }
  return new NextResponse(null, { status: 204 });
}