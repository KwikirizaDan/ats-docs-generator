import { readFileSync } from "node:fs";
import path from "node:path";
import Mustache from "mustache";
import type {
  CvData,
  CoverLetterData,
  TemplateMeta,
} from "@/lib/types";

const TEMPLATES_DIR = path.join(process.cwd(), "templates");

function createDateFormatter(iso?: string): string {
  let date: Date;
  if (iso) {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
    if (match) {
      date = new Date(
        Number(match[1]),
        Number(match[2]) - 1,
        Number(match[3]),
        12,
      );
    } else {
      date = new Date(iso);
    }
  } else {
    date = new Date();
  }
  const valid = Number.isNaN(date.getTime()) ? new Date() : date;
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(valid);
}

function joinParts(parts: (string | undefined)[]): string {
  return parts.filter(Boolean).join(", ");
}

function nonEmpty(lines: (string | undefined)[]): string[] {
  return lines.filter((line): line is string => Boolean(line?.trim()));
}

function buildCvView(cv: CvData): Record<string, unknown> {
  const experience = cv.experience.map((entry) => ({
    ...entry,
    endDate: entry.endDate || "Present",
  }));

  return {
    fullName: cv.fullName,
    fullNameUpper: cv.fullName.toUpperCase(),
    targetTitle: cv.targetTitle || "",
    address: cv.address || "",
    addressLine: joinParts([cv.address, cv.city, cv.postcode]),
    locationLine: joinParts([cv.city, cv.country]),
    phone: cv.phone || "",
    email: cv.email || "",
    linkedin: cv.linkedin || "",
    summary: cv.summary,
    skills: cv.skills ?? [],
    competencies: cv.competencies ?? [],
    certifications: cv.certifications ?? [],
    languages: cv.languages ?? [],
    skillCategories: cv.skillCategories ?? [],
    experience,
    education: cv.education ?? [],
  };
}

function buildCoverLetterView(cl: CoverLetterData): Record<string, unknown> {
  return {
    fullName: cl.fullName,
    address: cl.address || "",
    city: cl.city || "",
    postcode: cl.postcode || "",
    country: cl.country || "",
    addressLine: joinParts([cl.address, cl.city, cl.postcode]),
    locationLine: joinParts([cl.city, cl.country]),
    phone: cl.phone || "",
    email: cl.email || "",
    department: cl.department || "",
    extension: cl.extension || "",
    workEmail: cl.workEmail || "",
    institution: cl.institution || "",
    position: cl.position || "",
    dateFormatted: createDateFormatter(cl.date),
    recipientName: cl.recipientName || "",
    recipientTitle: cl.recipientTitle || "",
    company: cl.company || "",
    companyAddress: cl.companyAddress || "",
    companyLocation: joinParts([cl.companyCity, cl.companyPostcode]),
    recipientDepartment: cl.recipientDepartment || "",
    referenceNumber: cl.referenceNumber || "",
    jobTitle: cl.jobTitle || "",
    postNominals: cl.postNominals || "",
    introParagraph: cl.introParagraph || "",
    researchParagraph: cl.researchParagraph || "",
    teachingParagraph: cl.teachingParagraph || "",
    fitParagraph: cl.fitParagraph || "",
    closingParagraph: cl.closingParagraph || "",
    salutation: cl.recipientName
      ? `Dear ${cl.recipientName},`
      : "Dear Sir or Madam,",
    senderLines: nonEmpty([cl.department, cl.extension, cl.workEmail]),
    recipientLines: nonEmpty([
      cl.recipientName,
      cl.recipientTitle,
      cl.recipientDepartment,
      cl.company,
    ]),
    blocks: cl.blocks ?? [],
  };
}

export function renderTemplateHtml(
  template: TemplateMeta,
  data: CvData | CoverLetterData,
): string {
  const source = readFileSync(
    path.join(TEMPLATES_DIR, template.file),
    "utf8",
  );
  const view =
    template.category === "cv"
      ? buildCvView(data as CvData)
      : buildCoverLetterView(data as CoverLetterData);
  return Mustache.render(source, view);
}