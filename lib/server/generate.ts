import { generateDocx, generatePdf } from "./export";
import { renderTemplateHtml } from "./renderer";
import { storeGeneratedFile } from "./files";
import type {
  CoverLetterData,
  CvData,
  DocumentFormat,
  FileRecord,
  TemplateMeta,
} from "@/lib/types";

export const FORMATS: DocumentFormat[] = ["html", "pdf", "docx"];

export const CONTENT_TYPES: Record<DocumentFormat, string> = {
  html: "text/html; charset=utf-8",
  pdf: "application/pdf",
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
};

export const FORMAT_EXTENSIONS: Record<DocumentFormat, string> = {
  html: "html",
  pdf: "pdf",
  docx: "docx",
};

export function defaultFilename(
  templateId: string,
  format: DocumentFormat,
): string {
  return `${templateId}.${FORMAT_EXTENSIONS[format]}`;
}

export async function generateBytes(
  template: TemplateMeta,
  data: CvData | CoverLetterData,
  format: DocumentFormat,
): Promise<Buffer> {
  const html = renderTemplateHtml(template, data);
  if (format === "html") return Buffer.from(html, "utf8");
  if (format === "pdf") return generatePdf(html);
  return generateDocx(html);
}

export async function generateStoredFile(
  template: TemplateMeta,
  data: CvData | CoverLetterData,
  format: DocumentFormat,
): Promise<FileRecord> {
  const bytes = await generateBytes(template, data, format);
  return storeGeneratedFile(
    bytes,
    defaultFilename(template.id, format),
    CONTENT_TYPES[format],
  );
}