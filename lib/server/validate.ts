import type { CvData, CoverLetterData } from "@/lib/types";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isStringArray(value: unknown): boolean {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

export function validateCvData(raw: unknown): CvData | null {
  if (!isRecord(raw)) return null;
  const missing = [
    "fullName",
    "summary",
    "skills",
    "experience",
    "education",
  ].filter((field) => raw[field] === undefined);

  if (missing.length > 0) return null;
  if (typeof raw.fullName !== "string" || typeof raw.summary !== "string") {
    return null;
  }
  if (!isStringArray(raw.skills)) return null;
  if (!Array.isArray(raw.experience) || !Array.isArray(raw.education)) {
    return null;
  }
  return raw as unknown as CvData;
}

export function validateCoverLetterData(raw: unknown): CoverLetterData | null {
  if (!isRecord(raw)) return null;
  if (typeof raw.fullName !== "string" || !Array.isArray(raw.blocks)) {
    return null;
  }
  return raw as unknown as CoverLetterData;
}