import { createDocument, deleteDocument, getDocument, listDocuments } from "./db";
import { getTemplate, getTemplates } from "./templates";
import { generateStoredFile } from "./generate";
import { readStoredFile, removeStoredFile } from "./files";
import {
  validateCoverLetterData,
  validateCvData,
} from "./validate";
import { extractCvFromFile, generateCoverLetter } from "./ai";
import type {
  CoverLetterData,
  CvData,
  DocumentFormat,
  TemplateCategory,
  TemplateMeta,
} from "@/lib/types";

const TELEGRAM_API = "https://api.telegram.org";

function esc(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

const USAGE = [
  "/new - start a job application wizard",
  "/templates [cv|cl] - list available templates",
  "/list [cv|cl] - list saved documents",
  "/get &lt;documentId&gt; - show a saved document",
  "/import cv &lt;name&gt; &lt;json&gt; - save a CV document (JSON = CvData)",
  "/import cl &lt;name&gt; &lt;json&gt; - save a cover letter (JSON = CoverLetterData)",
  "/generate &lt;documentId&gt; &lt;templateId&gt; [pdf|docx|html] - render and send a file",
  "/delete &lt;documentId&gt; - remove a saved document",
].join("\n");

export function getBotToken(): string {
  const token = process.env["TELEGRAM_BOT_TOKEN"];
  if (!token) {
    throw new Error("TELEGRAM_BOT_TOKEN is not set");
  }
  return token;
}

export function botEnabled(): boolean {
  return Boolean(process.env["TELEGRAM_BOT_TOKEN"]);
}

function allowedChatIds(): number[] {
  const raw = process.env["TELEGRAM_ALLOWED_IDS"] ?? "";
  return raw
    .split(",")
    .map((id) => id.trim())
    .filter(Boolean)
    .map(Number);
}

function isAllowedChat(chatId: number): boolean {
  const allowed = allowedChatIds();
  return allowed.length === 0 || allowed.includes(chatId);
}

async function tgApi(method: string, params: unknown): Promise<unknown> {
  const token = getBotToken();
  const response = await fetch(`${TELEGRAM_API}/bot${token}/${method}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(params ?? {}),
  });
  const payload = (await response.json()) as { ok: boolean; description?: string };
  if (!response.ok || !payload.ok) {
    throw new Error(
      `Telegram ${method} failed: ${payload.description ?? response.status}`,
    );
  }
  return payload;
}

interface InlineButton {
  text: string;
  callback_data: string;
}

function inlineKeyboard(rows: InlineButton[][]): Record<string, unknown> {
  return { inline_keyboard: rows };
}

async function sendMessage(
  chatId: number,
  text: string,
  markup?: Record<string, unknown>,
): Promise<void> {
  await tgApi("sendMessage", {
    chat_id: chatId,
    text: text.slice(0, 4000),
    parse_mode: "HTML",
    ...(markup ? { reply_markup: markup } : {}),
  });
}

async function sendDocument(
  chatId: number,
  bytes: Uint8Array,
  filename: string,
  contentType: string,
  caption?: string,
): Promise<void> {
  const token = getBotToken();
  const form = new FormData();
  form.append("chat_id", String(chatId));
  form.append(
    "document",
    new Blob([bytes as BlobPart], { type: contentType }),
    filename,
  );
  if (caption) {
    form.append("caption", caption.slice(0, 1000));
  }
  const response = await fetch(
    `${TELEGRAM_API}/bot${token}/sendDocument`,
    { method: "POST", body: form },
  );
  const payload = (await response.json()) as { ok: boolean; description?: string };
  if (!response.ok || !payload.ok) {
    throw new Error(
      `Telegram sendDocument failed: ${payload.description ?? response.status}`,
    );
  }
}

async function answerCallbackQuery(
  callbackQueryId: string,
  text?: string,
): Promise<void> {
  await tgApi("answerCallbackQuery", {
    callback_query_id: callbackQueryId,
    ...(text ? { text: text.slice(0, 200) } : {}),
  });
}

async function getFile(fileId: string): Promise<string> {
  const payload = (await tgApi("getFile", { file_id: fileId })) as {
    result?: { file_path?: string };
  };
  const filePath = payload.result?.file_path;
  if (!filePath) {
    throw new Error("Telegram returned no file path.");
  }
  return filePath;
}

async function downloadFile(filePath: string): Promise<Buffer> {
  const token = getBotToken();
  const response = await fetch(`${TELEGRAM_API}/file/bot${token}/${filePath}`);
  if (!response.ok) {
    throw new Error(`Failed to download Telegram file (${response.status})`);
  }
  return Buffer.from(await response.arrayBuffer());
}

function indexOfJsonStart(text: string): number {
  const jsonStart = text.search(/{/);
  return jsonStart === -1 ? text.length : jsonStart;
}

function splitCommand(body: string): { command: string; args: string } {
  const trimmed = body.trim();
  const match = /^(\/[A-Za-z0-9_]+)(?:\s+([\s\S]*))?$/.exec(trimmed);
  if (!match) return { command: trimmed.split(/\s+/)[0] ?? "", args: "" };
  return { command: match[1].toLowerCase(), args: match[2] ?? "" };
}

async function handleTemplatesReply(chatId: number, category?: string): Promise<void> {
  const query: TemplateCategory | undefined =
    category === "cv" || category === "cl" ? category : undefined;
  const templates = getTemplates(query);
  if (templates.length === 0) {
    await sendMessage(chatId, "<b>No templates found.</b>");
    return;
  }
  const lines = templates.map(
    (template) => `<code>${template.id}</code> - ${template.name} (${template.category})`,
  );
  await sendMessage(chatId, `<b>Templates:</b>\n\n${lines.join("\n")}`);
}

async function handleListReply(chatId: number, category?: string): Promise<void> {
  const query: TemplateCategory | undefined =
    category === "cv" || category === "cl" ? category : undefined;
  const documents = await listDocuments(query);
  if (documents.length === 0) {
    await sendMessage(chatId, "<b>No saved documents.</b>");
    return;
  }
  const lines = documents.map(
    (doc) => `<code>${doc.id}</code> - ${doc.name} (${doc.kind})`,
  );
  await sendMessage(chatId, `<b>Documents:</b>\n\n${lines.join("\n")}`);
}

async function handleGetReply(chatId: number, documentId: string): Promise<void> {
  const record = await getDocument(documentId);
  if (!record) {
    await sendMessage(chatId, "Document not found.");
    return;
  }
  const summary = esc(JSON.stringify(record.data)).slice(0, 3500);
  await sendMessage(
    chatId,
    `Document: <b>${esc(record.name)}</b> (${record.kind})\n\n<code>${summary}</code>`,
  );
}

async function handleImportReply(
  chatId: number,
  kind: string,
  args: string,
): Promise<void> {
  if (kind !== "cv" && kind !== "cl") {
    await sendMessage(
      chatId,
      "Usage: /import cv &lt;name&gt; &lt;json&gt; or /import cl &lt;name&gt; &lt;json&gt;",
    );
    return;
  }

  const jsonStart = indexOfJsonStart(args);
  const name = args.slice(0, jsonStart).trim();
  const jsonText = args.slice(jsonStart).trim();
  if (!name || !jsonText) {
    await sendMessage(
      chatId,
      "Usage: /import cv &lt;name&gt; &lt;json&gt;\nExample: /import cv Sarah /{ &quot;fullName&quot;: &quot;Sarah&quot;, ... /}",
    );
    return;
  }

  let raw: unknown;
  try {
    raw = JSON.parse(jsonText);
  } catch {
    await sendMessage(chatId, "Could not parse JSON. Check the payload and try again.");
    return;
  }

  const data =
    kind === "cv"
      ? validateCvData(raw)
      : validateCoverLetterData(raw);
  if (!data) {
    await sendMessage(
      chatId,
      `Data is invalid for kind '${kind}'. Check required fields.`,
    );
    return;
  }

  const record = await createDocument({ kind, name: name.slice(0, 100), data });
  await sendMessage(
    chatId,
    `Saved document <code>${record.id}</code>\n- use /generate ${record.id} &lt;templateId&gt; [format]`,
  );
}

async function handleGenerateReply(
  chatId: number,
  args: string,
): Promise<void> {
  const [documentId, templateId, format] = args.trim().split(/\s+/);
  if (!documentId || !templateId) {
    await sendMessage(
      chatId,
      "Usage: /generate &lt;documentId&gt; &lt;templateId&gt; [pdf|docx|html]",
    );
    return;
  }
  const selectedFormat = (format ?? "pdf") as DocumentFormat;
  if (!["html", "pdf", "docx"].includes(selectedFormat)) {
    await sendMessage(chatId, "Format must be pdf, docx or html.");
    return;
  }

  try {
    const record = await getDocument(documentId);
    if (!record) {
      await sendMessage(chatId, `Document <code>${documentId}</code> not found.`);
      return;
    }
    const template = getTemplate(templateId);
    if (template.category !== record.kind) {
      await sendMessage(
        chatId,
        `Template '${templateId}' is for ${template.category}, but document is ${record.kind}.`,
      );
      return;
    }

    await sendMessage(chatId, "Generating...");

    const stored = await generateStoredFile(template, record.data, selectedFormat);
    const bytes = await readStoredFile(stored);
    await sendDocument(chatId, bytes, stored.filename, stored.contentType);
    await removeStoredFile(stored.id);
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    await sendMessage(chatId, `Generation failed: ${esc(message.slice(0, 500))}`);
  }
}

async function handleDeleteReply(chatId: number, documentId: string): Promise<void> {
  const record = await getDocument(documentId);
  if (!record) {
    await sendMessage(chatId, "Document not found.");
    return;
  }
  await deleteDocument(documentId);
  await sendMessage(chatId, `Deleted document <code>${documentId}</code>.`);
}

// ---------------------------------------------------------------------------
// Wizard: job posting -> CV upload -> template selection -> generate
// ---------------------------------------------------------------------------

type WizardStep =
  | "idle"
  | "awaiting_job"
  | "awaiting_cv"
  | "choosing_cv_template"
  | "choosing_cl_template";

interface WizardState {
  step: WizardStep;
  jobTitle?: string;
  jobDescription?: string;
  company?: string;
  cvData?: CvData;
  cvTemplateId?: string;
  clTemplateId?: string;
}

const wizards = new Map<number, WizardState>();

function getWizard(chatId: number): WizardState {
  const existing = wizards.get(chatId);
  if (existing) return existing;
  const fresh: WizardState = { step: "idle" };
  wizards.set(chatId, fresh);
  return fresh;
}

function resetWizard(chatId: number): void {
  wizards.set(chatId, { step: "idle" });
}

function templateKeyboard(
  templates: TemplateMeta[],
  prefix: "wz_cv" | "wz_cl",
): InlineButton[][] {
  const rows: InlineButton[][] = [];
  for (let i = 0; i < templates.length; i += 2) {
    rows.push(
      templates
        .slice(i, i + 2)
        .map((template) => ({
          text: template.name,
          callback_data: `${prefix}:${template.id}`,
        })),
    );
  }
  return rows;
}

function parseJobPosting(text: string): {
  title: string;
  description: string;
  company?: string;
} {
  const lines = text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  const title = lines[0] ?? "";
  let company: string | undefined;
  let description = lines.slice(1).join("\n");
  const companyMatch = /^company\s*[:\-]\s*(.+)$/i.exec(title);
  if (companyMatch) {
    company = companyMatch[1].trim();
  }
  const descCompany = /^company\s*[:\-]\s*(.+)$/i.exec(description);
  if (descCompany) {
    company = descCompany[1].trim();
    description = description.replace(/^company\s*[:\-]\s*.+$/i, "").trim();
  }
  return { title, description, company };
}

async function startWizard(chatId: number): Promise<void> {
  resetWizard(chatId);
  getWizard(chatId).step = "awaiting_job";
  await sendMessage(
    chatId,
    "<b>New application</b>\n\n" +
      "Step 1: send the job posting as one message.\n" +
      "First line = job title. Paste the description below it.\n" +
      "Add <i>Company: &lt;name&gt;</i> on its own line if you know it.",
  );
}

async function sendTemplateSelection(chatId: number, kind: TemplateCategory): Promise<void> {
  const templates = getTemplates(kind);
  const prefix = kind === "cv" ? ("wz_cv" as const) : ("wz_cl" as const);
  await sendMessage(
    chatId,
    kind === "cv"
      ? "Step 3: choose a <b>CV</b> template:"
      : "Step 4: choose a <b>cover letter</b> template:",
    inlineKeyboard(templateKeyboard(templates, prefix)),
  );
}

async function handleJobText(chatId: number, wizard: WizardState, text: string): Promise<void> {
  const { title, description, company } = parseJobPosting(text);
  if (!title) {
    await sendMessage(chatId, "Please send the job title and description.");
    return;
  }
  wizard.jobTitle = title;
  wizard.jobDescription = description;
  wizard.company = company;
  wizard.step = "awaiting_cv";
  await sendMessage(
    chatId,
    `Got it — <b>${esc(title)}</b>\n\nStep 2: upload your <b>CV</b> as a PDF or Word (.docx) file.`,
  );
}

async function handleCvDocument(
  chatId: number,
  wizard: WizardState,
  document: { file_id: string; file_name?: string; mime_type?: string },
): Promise<void> {
  await sendMessage(chatId, "Reading your CV...");
  try {
    const filePath = await getFile(document.file_id);
    const buffer = await downloadFile(filePath);
    const cvData = await extractCvFromFile(
      {
        buffer,
        filename: document.file_name ?? "cv.pdf",
        contentType: document.mime_type ?? "",
      },
      wizard.jobDescription,
    );
    wizard.cvData = cvData;
    wizard.step = "choosing_cv_template";
    await sendMessage(
      chatId,
      `CV extracted: <b>${esc(cvData.fullName || "unknown name")}</b>, ${cvData.experience.length} job(s), ${cvData.skills.length} skills.`,
    );
    await sendTemplateSelection(chatId, "cv");
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    await sendMessage(chatId, `Could not read CV: ${esc(message.slice(0, 400))}`);
  }
}

async function runApplication(chatId: number, wizard: WizardState): Promise<void> {
  const cvTemplate = getTemplate(wizard.cvTemplateId!);
  const clTemplate = getTemplate(wizard.clTemplateId!);
  await sendMessage(
    chatId,
    `Generating tailored documents for <b>${wizard.jobTitle}</b>...\nThis can take up to a minute.`,
  );

  const clData = await generateCoverLetter({
    position: wizard.jobTitle,
    company: wizard.company,
    jobDescription: wizard.jobDescription,
    cv: wizard.cvData,
  });

  const jobs: {
    label: string;
    template: TemplateMeta;
    data: CvData | CoverLetterData;
  }[] = [
    { label: "CV", template: cvTemplate, data: wizard.cvData! },
    { label: "Cover letter", template: clTemplate, data: clData },
  ];

  for (const job of jobs) {
    for (const format of ["pdf", "docx"] as DocumentFormat[]) {
      const stored = await generateStoredFile(job.template, job.data, format);
      const bytes = await readStoredFile(stored);
      await sendDocument(
        chatId,
        bytes,
        stored.filename,
        stored.contentType,
        `${job.label} · ${format.toUpperCase()}`,
      );
      try {
        await removeStoredFile(stored.id);
      } catch {
        // cleanup is best-effort
      }
    }
  }

  resetWizard(chatId);
  await sendMessage(
    chatId,
    "All done! Send /new to start another application.",
  );
}

async function handleCallbackData(chatId: number, data: string): Promise<void> {
  const wizard = getWizard(chatId);

  if (data === "wz:start") {
    await startWizard(chatId);
    return;
  }
  if (data === "wz:cancel") {
    resetWizard(chatId);
    await sendMessage(chatId, "Application cancelled. Send /new to start again.");
    return;
  }

  const cvMatch = /^wz_cv:(.+)$/.exec(data);
  if (cvMatch) {
    wizard.cvTemplateId = cvMatch[1];
    wizard.step = "choosing_cl_template";
    await sendTemplateSelection(chatId, "cl");
    return;
  }

  const clMatch = /^wz_cl:(.+)$/.exec(data);
  if (clMatch) {
    wizard.clTemplateId = clMatch[1];
    wizard.step = "idle";
    try {
      await runApplication(chatId, wizard);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      await sendMessage(chatId, `Generation failed: ${esc(message.slice(0, 500))}`);
      resetWizard(chatId);
    }
    return;
  }

  await sendMessage(chatId, "Unknown button.");
}

async function handleMessageText(
  chatId: number,
  text: string,
): Promise<void> {
  const wizard = getWizard(chatId);

  if (!text.startsWith("/")) {
    if (wizard.step === "awaiting_job") {
      await handleJobText(chatId, wizard, text);
      return;
    }
    if (wizard.step === "awaiting_cv") {
      await sendMessage(
        chatId,
        "Please upload your CV as a PDF or Word (.docx) file. Or send /cancel.",
      );
      return;
    }
    await sendMessage(
      chatId,
      "Send a command (type /help) or use /new to start an application.",
    );
    return;
  }

  const { command, args } = splitCommand(text);

  switch (command) {
    case "/start":
    case "/help":
      await sendMessage(
        chatId,
        `<b>ATS Docs Generator bot</b>\n\n${USAGE}`,
        inlineKeyboard([
          [
            { text: "Start a new application", callback_data: "wz:start" },
            { text: "Cancel", callback_data: "wz:cancel" },
          ],
        ]),
      );
      break;
    case "/new":
      await startWizard(chatId);
      break;
    case "/cancel":
      resetWizard(chatId);
      await sendMessage(chatId, "Operation cancelled.");
      break;
    case "/templates":
      await handleTemplatesReply(chatId, args.split(/\s+/)[0]);
      break;
    case "/list":
      await handleListReply(chatId, args.split(/\s+/)[0]);
      break;
    case "/get":
      await handleGetReply(chatId, args.split(/\s+/)[0]);
      break;
    case "/import": {
      const kind = args.split(/\s+/)[0] ?? "";
      const rest = args.slice(kind.length).trimStart();
      await handleImportReply(chatId, kind, rest);
      break;
    }
    case "/generate":
      await handleGenerateReply(chatId, args);
      break;
    case "/delete":
      await handleDeleteReply(chatId, args.split(/\s+/)[0]);
      break;
    default:
      await sendMessage(
        chatId,
        "Unknown command. Send /help to see available commands.",
      );
  }
}

async function handleDocumentMessage(
  chatId: number,
  document: { file_id?: string; file_name?: string; mime_type?: string },
): Promise<void> {
  if (!document.file_id) {
    await sendMessage(chatId, "That file could not be read. Send /new to retry.");
    return;
  }
  const file = {
    file_id: document.file_id,
    file_name: document.file_name,
    mime_type: document.mime_type,
  };
  const wizard = getWizard(chatId);
  if (wizard.step === "awaiting_cv") {
    await handleCvDocument(chatId, wizard, file);
    return;
  }
  await sendMessage(
    chatId,
    "I only accept CV files during an application. Send /new to start one.",
  );
}

export async function handleUpdate(update: Record<string, unknown>): Promise<void> {
  const message = update["message"] as
    | {
        chat?: { id?: number };
        text?: string;
        document?: { file_id?: string; file_name?: string; mime_type?: string };
      }
    | undefined;
  const callbackQuery = update["callback_query"] as
    | { id?: string; data?: string; message?: { chat?: { id?: number } } }
    | undefined;

  if (callbackQuery?.id && callbackQuery.data && callbackQuery.message?.chat?.id) {
    const chatId = callbackQuery.message.chat.id;
    const callbackId = callbackQuery.id;
    if (!isAllowedChat(chatId)) {
      await answerCallbackQuery(callbackId, "Not authorized.");
      return;
    }
    try {
      await handleCallbackData(chatId, callbackQuery.data);
      await answerCallbackQuery(callbackId);
    } catch (error) {
      console.error("Telegram callback failed:", error);
      await answerCallbackQuery(callbackId, "Failed to process selection.");
    }
    return;
  }

  if (!message?.chat?.id) return;

  const chatId = message.chat.id;
  if (!isAllowedChat(chatId)) {
    await sendMessage(chatId, "Not authorized.");
    return;
  }

  try {
    if (message.document?.file_id) {
      await handleDocumentMessage(chatId, message.document);
    } else if (typeof message.text === "string") {
      await handleMessageText(chatId, message.text);
    }
  } catch (error) {
    console.error("Telegram update failed:", error);
    try {
      await sendMessage(chatId, "Something went wrong processing that request.");
    } catch {
      // ignore best-effort failure reply
    }
  }
}