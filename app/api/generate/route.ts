import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { getTemplate } from "@/lib/server/templates";
import { getDocument } from "@/lib/server/db";
import { fileDownloadUrl } from "@/lib/server/files";
import {
  validateCoverLetterData,
  validateCvData,
} from "@/lib/server/validate";
import {
  CONTENT_TYPES,
  FORMATS,
  defaultFilename,
  generateBytes,
  generateStoredFile,
} from "@/lib/server/generate";
import type {
  CvData,
  CoverLetterData,
  DocumentFormat,
} from "@/lib/types";

export async function POST(request: NextRequest) {
  let body: {
    templateId?: string;
    format?: string;
    documentId?: string;
    data?: unknown;
    store?: boolean;
  };

  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }

  if (typeof body.templateId !== "string") {
    return NextResponse.json(
      { error: "templateId is required" },
      { status: 400 },
    );
  }

  const format = (body.format ?? "pdf") as DocumentFormat;
  if (!FORMATS.includes(format)) {
    return NextResponse.json(
      { error: `format must be one of: ${FORMATS.join(", ")}` },
      { status: 400 },
    );
  }

  let template;
  try {
    template = getTemplate(body.templateId);
  } catch {
    return NextResponse.json({ error: "Unknown template" }, { status: 404 });
  }

  let data: CvData | CoverLetterData | null = null;

  if (typeof body.documentId === "string") {
    const record = await getDocument(body.documentId, "any");
    if (!record) {
      return NextResponse.json({ error: "Document not found" }, { status: 404 });
    }
    data = record.data;
  } else if (body.data !== undefined) {
    data =
      template.category === "cv"
        ? validateCvData(body.data)
        : validateCoverLetterData(body.data);
    if (!data) {
      return NextResponse.json(
        { error: `data is invalid for template category '${template.category}'` },
        { status: 400 },
      );
    }
  }

  if (!data) {
    return NextResponse.json(
      { error: "Provide either a documentId or inline data" },
      { status: 400 },
    );
  }

  const store = body.store !== false;

  if (!store) {
    const bytes = await generateBytes(template, data, format);
    const filename = defaultFilename(template.id, format);
    const disposition =
      format === "html"
        ? `inline; filename="${filename}"`
        : `attachment; filename="${filename}"`;
    return new Response(new Uint8Array(bytes), {
      headers: {
        "content-type": CONTENT_TYPES[format],
        "content-disposition": disposition,
      },
    });
  }

  const record = await generateStoredFile(template, data, format);
  return NextResponse.json({
    file: {
      id: record.id,
      filename: record.filename,
      contentType: record.contentType,
      size: record.size,
      url: fileDownloadUrl(record),
    },
  });
}