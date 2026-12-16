import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { getTemplates } from "@/lib/server/templates";
import type { TemplateCategory } from "@/lib/types";

export function GET(request: NextRequest) {
  const category = request.nextUrl.searchParams.get("category");
  const query: TemplateCategory | undefined =
    category === "cv" || category === "cl" ? category : undefined;
  return NextResponse.json({ templates: getTemplates(query) });
}