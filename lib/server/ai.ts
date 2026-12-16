import type { CvData, CoverLetterData } from "@/lib/types";
import { validateCoverLetterData, validateCvData } from "./validate";
import mammoth from "mammoth";

const GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta";

export interface CvGenerationInputs {
  targetTitle?: string;
  jobDescription?: string;
  existing?: Partial<CvData>;
}

export interface CoverLetterGenerationInputs {
  position?: string;
  company?: string;
  jobDescription?: string;
  cv?: CvData;
  cvText?: string;
}

export function aiEnabled(): boolean {
  return Boolean(getApiKey());
}

export function getModel(): string {
  return process.env["GEMINI_MODEL"] || "gemini-flash-latest";
}

function getApiKey(): string {
  const key = process.env["GEMINI_AI"] ?? process.env["GEMINI_API_KEY"];
  if (!key) {
    throw new Error(
      "GEMINI_AI is not set. Add your Gemini API key to .env (get one at aistudio.google.com).",
    );
  }
  return key;
}

interface GeminiPart {
  text?: string;
}

interface GeminiResponse {
  candidates?: { content?: { parts?: GeminiPart[] } }[];
  promptFeedback?: { blockReason?: string };
  error?: { message?: string };
}

async function generateText(systemPrompt: string, userPrompt: string): Promise<string> {
  return callGemini([{ text: `${systemPrompt}\n\n${userPrompt}` }], 0.6);
}

async function sleep(ms: number): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, ms));
}

async function callGemini(parts: Record<string, unknown>[], temperature: number): Promise<string> {
  const url =
    `${GEMINI_BASE}/models/${getModel()}:generateContent?key=${encodeURIComponent(getApiKey())}`;
  let lastError: Error | null = null;

  for (let attempt = 1; attempt <= 3; attempt++) {
    let response: Response;
    try {
      response = await fetch(url, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          contents: [{ role: "user", parts }],
          generationConfig: { temperature },
        }),
      });
    } catch (error) {
      lastError = new Error(String(error));
      await sleep(1000 * attempt);
      continue;
    }

    let payload: GeminiResponse;
    try {
      payload = (await response.json()) as GeminiResponse;
    } catch {
      payload = {};
    }

    if (!response.ok || payload.error) {
      const retryable = response.status === 429 || response.status >= 500;
      lastError = new Error(
        payload.error?.message ?? `Gemini request failed (${response.status})`,
      );
      if (!retryable || attempt === 3) throw lastError;
      await sleep(1000 * attempt);
      continue;
    }

    const text = payload.candidates?.[0]?.content?.parts
      ?.map((part) => part.text ?? "")
      .filter(Boolean)
      .join("")
      .trim();
    if (!text) {
      throw new Error(
        payload.promptFeedback?.blockReason
          ? `Prompt blocked: ${payload.promptFeedback.blockReason}`
          : "Gemini returned no content",
      );
    }
    return text;
  }

  throw lastError ?? new Error("Gemini request failed");
}

function stripCodeFence(text: string): string {
  const match = /^\s*```(?:json)?\s*([\s\S]*?)\s*```\s*$/.exec(text);
  return match ? match[1] : text;
}

async function generateJsonOnce(
  systemPrompt: string,
  userPrompt: string,
): Promise<unknown> {
  const raw = await generateText(systemPrompt, userPrompt);
  return JSON.parse(stripCodeFence(raw));
}

const CV_SYSTEM_PROMPT = `You write ATS-friendly CV data for a professional job application.

Return strictly valid JSON (no markdown, no comments) matching this shape:
{
  "fullName": string,
  "targetTitle": string,
  "address": string,
  "city": string,
  "postcode": string,
  "country": string,
  "phone": string,
  "email": string,
  "linkedin": string,
  "summary": string,
  "skills": string[],
  "competencies": string[],
  "certifications": [{ "name": string, "year": string }],
  "languages": [{ "language": string, "level": string }],
  "skillCategories": [{ "name": string, "examples": string[] }],
  "experience": [{ "title": string, "company": string, "location": string, "startDate": string, "endDate": string, "scope": string, "bullets": string[] }],
  "education": [{ "degree": string, "institution": string, "year": string, "endYear": string, "details": string }]
}

Rules:
- Keep every string ATS-friendly: clear, concise, no tables, no images, no unusual symbols.
- Fill "experience" and "education" from the provided facts. Never invent jobs, employers, qualifications or dates.
- For anything unknown, keep the field empty string or empty array rather than inventing it. Use placeholder contact details like "07700 900000" and "name@example.com" only when no real contact is supplied.
- Use present tense for current roles ("endDate": "" for current).
- "experience" and "education" bullets should be quantified where the facts allow ("reduced load by 40%").`;

export async function generateCv(
  inputs: CvGenerationInputs,
): Promise<CvData> {
  const context = JSON.stringify(inputs.existing ?? {}, null, 2);
  const userPrompt = [
    "Generate the CV data.",
    "",
    `Target role: ${inputs.targetTitle ?? "not specified"}`,
    "",
    `Job description:\n${inputs.jobDescription ?? "not provided"}`,
    "",
    `Known candidate facts (fill gaps, do not invent):\n${context}`,
  ].join("\n");

  for (let attempt = 1; attempt <= 2; attempt++) {
    const hint =
      attempt === 1
        ? ""
        : "\n\nYour previous response failed with: MISSING_REQUIRED_FIELD. Fix the JSON so it is complete and valid.";
    try {
      const raw = await generateJsonOnce(CV_SYSTEM_PROMPT, userPrompt + hint);
      const data = validateCvData(raw);
      if (data) return data;
      if (attempt === 2) {
        throw new Error(
          "Gemini returned CV data that failed validation (missing fullName, summary, skills, experience or education).",
        );
      }
    } catch (error) {
      if (attempt === 2) throw error;
    }
  }
  throw new Error("Could not generate a valid CV.");
}

const COVER_LETTER_SYSTEM_PROMPT = `You write professional, ATS-friendly cover letters for job applications.

Return strictly valid JSON (no markdown, no comments) matching this shape:
{
  "fullName": string,
  "address": string,
  "city": string,
  "postcode": string,
  "country": string,
  "phone": string,
  "email": string,
  "recipientName": string,
  "recipientTitle": string,
  "company": string,
  "companyAddress": string,
  "position": string,
  "date": string,
  "jobTitle": string,
  "referenceNumber": string,
  "blocks": [
    { "paragraph": string } | { "bullets": { "intro": string, "items": string[] } }
  ]
}

Rules:
- "blocks" is an ordered list of 4-5 paragraphs / bullet sections forming the whole body of the letter.
- Never invent qualifications, employers or achievements that are not in the supplied CV facts.
- Use the recipient name only if provided; otherwise leave "recipientName" empty.
- Keep language natural and confident, not generic.`;

export async function generateCoverLetter(
  inputs: CoverLetterGenerationInputs,
): Promise<CoverLetterData> {
  const cvContext = inputs.cv
    ? JSON.stringify(inputs.cv, null, 2)
    : (inputs.cvText ?? "no CV data provided");
  const userPrompt = [
    "Write the cover letter data.",
    "",
    `Position: ${inputs.position ?? "not specified"}`,
    `Company: ${inputs.company ?? "not specified"}`,
    `Job description:\n${inputs.jobDescription ?? "not provided"}`,
    "",
    `Candidate CV facts (reference, do not invent):\n${cvContext}`,
  ].join("\n");

  for (let attempt = 1; attempt <= 2; attempt++) {
    const hint =
      attempt === 1
        ? ""
        : "\n\nYour previous response failed with: MISSING_REQUIRED_FIELD. Fix the JSON so it is complete and valid.";
    try {
      const raw = await generateJsonOnce(COVER_LETTER_SYSTEM_PROMPT, userPrompt + hint);
      const data = validateCoverLetterData(raw);
      if (data) return data;
      if (attempt === 2) {
        throw new Error(
          "Gemini returned cover letter data that failed validation (missing fullName or blocks).",
        );
      }
    } catch (error) {
      if (attempt === 2) throw error;
    }
  }
  throw new Error("Could not generate a valid cover letter.");
}

const EXTRACT_SYSTEM_PROMPT = `You extract structured CV data from a candidate's own CV document (PDF or Word text).

Return strictly valid JSON (no markdown, no comments) matching this shape:
{
  "fullName": string,
  "targetTitle": string,
  "address": string,
  "city": string,
  "postcode": string,
  "country": string,
  "phone": string,
  "email": string,
  "linkedin": string,
  "summary": string,
  "skills": string[],
  "competencies": string[],
  "certifications": [{ "name": string, "year": string }],
  "languages": [{ "language": string, "level": string }],
  "skillCategories": [{ "name": string, "examples": string[] }],
  "experience": [{ "title": string, "company": string, "location": string, "startDate": string, "endDate": string, "scope": string, "bullets": string[] }],
  "education": [{ "degree": string, "institution": string, "year": string, "endYear": string, "details": string }]
}

Rules:
- Extract ONLY what is in the document. Never invent employers, dates, degrees, skills or contact details.
- Missing fields: use "" for strings, [] for arrays.
- "experience" bullets must be verbatim or lightly cleaned from the source (fix OCR artifacts, keep meaning).
- If a job description is provided, use it only to reorder/phrase "summary" and "skills" for relevance — never to add facts.
- ATS-friendly output: plain text, no tables/headers/footers formatting artifacts. If the document had a two-column or table layout, reconstruct a clean reading order.
- Current roles: "endDate" = "" (empty).`;

export interface UploadedCv {
  buffer: Buffer;
  filename: string;
  contentType: string;
}

export async function extractCvFromFile(
  file: UploadedCv,
  jobDescription?: string,
): Promise<CvData> {
  const lower = file.filename.toLowerCase();
  const mime = (file.contentType ?? "").toLowerCase();

  const isPdf = mime.includes("pdf") || lower.endsWith(".pdf");
  const isDocx =
    mime.includes("wordprocessingml") ||
    mime.includes("word") ||
    lower.endsWith(".docx");

  if (lower.endsWith(".doc")) {
    throw new Error(
      "Legacy .doc files are not supported. Save your CV as PDF or .docx and upload again.",
    );
  }
  if (!isPdf && !isDocx) {
    throw new Error("Unsupported file type. Please upload a PDF or Word (.docx) CV.");
  }

  let sourceText = "";
  if (isDocx) {
    const result = await mammoth.extractRawText({ buffer: file.buffer });
    sourceText = result.value;
    if (!sourceText.trim()) {
      throw new Error("Could not read text from that Word document.");
    }
  }

  const jobContext = jobDescription
    ? `\n\nJob description (use only for relevance emphasis, never to invent facts):\n${jobDescription}`
    : "";
  const instruction = isDocx
    ? `${EXTRACT_SYSTEM_PROMPT}\n\n${jobContext}\n\nCV text:\n${sourceText}`
    : `${EXTRACT_SYSTEM_PROMPT}\n${jobContext}\n\nThe attached PDF is the candidate's CV.`;

  let lastError: Error | null = null;
  for (let attempt = 1; attempt <= 2; attempt++) {
    const hint =
      attempt === 1
        ? ""
        : "\n\nYour previous response failed with: MISSING_REQUIRED_FIELD or invalid JSON. Return the complete, strictly valid JSON object.";
    try {
      const parts: Record<string, unknown>[] = isPdf
        ? [
            {
              inline_data: {
                mime_type: "application/pdf",
                data: file.buffer.toString("base64"),
              },
            },
            { text: instruction + hint },
          ]
        : [{ text: instruction + hint }];

      const raw = await callGemini(parts, 0.1);
      const data = validateCvData(JSON.parse(stripCodeFence(raw)));
      if (data) return data;
      lastError = new Error(
        "Extracted data failed validation (missing fullName, summary, skills, experience or education).",
      );
    } catch (error) {
      lastError = error instanceof Error ? error : new Error(String(error));
    }
  }
  throw lastError ?? new Error("Could not extract CV data from the file.");
}