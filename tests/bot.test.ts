import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { after, before, beforeEach, test } from "node:test";
import HTMLtoDOCX from "html-to-docx";
import { NextRequest } from "next/server";
import initSqlJs from "sql.js";

// Telegram and DeepSeek are mocked, and the database is a temporary folder.
const dataDir = mkdtempSync(path.join(tmpdir(), "ats-bot-"));

const CV = {
  fullName: "Jane Sample",
  summary: "Accountant",
  skills: ["Excel"],
  experience: [],
  education: [],
};
const LETTER = { fullName: "Jane Sample", blocks: [{ paragraph: "Dear team" }] };
const ALICE = 101;
const BOB = 202;
const ADMIN = 900;

let sent: { chat: number; text: string }[] = [];
let files: string[] = [];
let aiCalls = 0;
let aiFails = false;
let cvFile: Buffer;

const realFetch = globalThis.fetch;
globalThis.fetch = (async (input: string | URL | Request, init?: RequestInit) => {
  const url = String(input);
  if (url.startsWith("https://api.deepseek.com/")) {
    aiCalls += 1;
    if (aiFails) {
      return Response.json({ error: { message: "Insufficient Balance" } }, { status: 402 });
    }
    const prompt = JSON.parse(init!.body as string).messages[0].content as string;
    const answer = prompt.includes('"blocks"') ? LETTER : CV;
    return Response.json({ choices: [{ message: { content: JSON.stringify(answer) } }] });
  }
  if (url.startsWith("https://api.telegram.org/file/")) return new Response(new Uint8Array(cvFile));
  if (url.startsWith("https://api.telegram.org/")) {
    if (url.endsWith("/sendMessage")) {
      const body = JSON.parse(init!.body as string);
      sent.push({ chat: body.chat_id, text: body.text });
    }
    if (url.endsWith("/sendDocument")) {
      files.push(((init!.body as FormData).get("document") as File).name);
    }
    return Response.json({ ok: true, result: { file_path: "cv.docx" } });
  }
  return realFetch(input, init);
}) as typeof fetch;

// Loaded after DATA_DIR is set, because the database path is fixed at import.
async function load() {
  process.env["DATA_DIR"] = dataDir;
  const { handleUpdate } = await import("@/lib/server/telegram");
  const { getTemplates } = await import("@/lib/server/templates");
  const { loadSession } = await import("@/lib/server/users");
  const { proxy } = await import("@/proxy");
  const setWebhook = await import("@/app/api/telegram/set-webhook/route");
  const webhook = await import("@/app/api/telegram/webhook/route");
  return {
    handleUpdate,
    loadSession,
    proxy,
    setWebhook,
    webhook,
    cvTemplate: getTemplates("cv")[0].id,
    clTemplate: getTemplates("cl")[0].id,
  };
}
let app: Awaited<ReturnType<typeof load>>;

const chat = (id: number) => ({ id, type: "private" });
const say = (id: number, text: string) => app.handleUpdate({ message: { chat: chat(id), text } });
const tap = (id: number, data: string) =>
  app.handleUpdate({ callback_query: { id: "q", data, message: { chat: chat(id) } } });
const upload = (id: number) =>
  app.handleUpdate({
    message: { chat: chat(id), document: { file_id: "f", file_name: "cv.docx" } },
  });
const lastTo = (id: number) => sent.filter((message) => message.chat === id).at(-1)?.text ?? "";

before(async () => {
  app = await load();
  const docx = await HTMLtoDOCX("<p>Jane Sample</p>");
  cvFile = Buffer.from(docx as unknown as ArrayBuffer);
});

beforeEach(() => {
  sent = [];
  files = [];
  aiCalls = 0;
  aiFails = false;
  process.env["TELEGRAM_BOT_TOKEN"] = "1:test";
  process.env["TELEGRAM_ADMIN_IDS"] = String(ADMIN);
  process.env["DEEPSEEK_API_KEY"] = "test-key";
  process.env["TELEGRAM_ALLOWED_IDS"] = "";
  delete process.env["MAX_AI_RUNS_PER_DAY"];
  delete process.env["API_KEY"];
  delete process.env["TELEGRAM_WEBHOOK_SECRET"];
});

after(() => rmSync(dataDir, { recursive: true, force: true }));

async function saveCv(id: number): Promise<string> {
  await say(id, `/import cv Mine ${JSON.stringify(CV)}`);
  return /<code>([^<]+)<\/code>/.exec(lastTo(id))![1];
}

test("users only see, use and delete their own documents", async () => {
  const documentId = await saveCv(ALICE);

  await say(BOB, "/list");
  assert.match(lastTo(BOB), /No saved documents/);
  await say(BOB, `/get ${documentId}`);
  assert.match(lastTo(BOB), /not found/);
  await say(BOB, `/generate ${documentId} ${app.cvTemplate} html`);
  assert.match(lastTo(BOB), /not found/);
  await say(BOB, `/delete ${documentId}`);
  assert.match(lastTo(BOB), /not found/);

  await say(ALICE, "/list");
  assert.ok(lastTo(ALICE).includes(documentId));
});

test("a full application sends four files, and a double tap does not repeat it", async () => {
  await say(ALICE, "/new");
  await say(ALICE, "Finance Officer <Grade 2>\nDonor reporting");
  await upload(ALICE);
  await tap(ALICE, `wz_cv:${app.cvTemplate}`);
  await Promise.all([
    tap(ALICE, `wz_cl:${app.clTemplate}`),
    tap(ALICE, `wz_cl:${app.clTemplate}`),
  ]);

  assert.deepEqual(files.map((name) => path.extname(name)).sort(), [
    ".docx",
    ".docx",
    ".pdf",
    ".pdf",
  ]);
  assert.equal(aiCalls, 2);
  assert.match(lastTo(ALICE), /no longer active/);
  assert.equal(await app.loadSession(ALICE), null);
});

test("a session is on disk, private to its user, and survives a failed generation", async () => {
  await say(ALICE, "/new");
  await say(ALICE, "Accountant");
  await say(BOB, "hello");
  assert.match(lastTo(BOB), /Send a command/);

  const SQL = await initSqlJs();
  const disk = new SQL.Database(readFileSync(path.join(dataDir, "app.db")));
  const state = disk.exec(`SELECT state FROM sessions WHERE chat_id = ${ALICE}`)[0].values[0][0];
  assert.equal(JSON.parse(String(state)).step, "awaiting_cv");

  await upload(ALICE);
  await tap(ALICE, `wz_cv:${app.cvTemplate}`);
  aiFails = true;
  await tap(ALICE, `wz_cl:${app.clTemplate}`);
  assert.match(lastTo(ALICE), /Insufficient Balance[\s\S]*try again/);
  const session = await app.loadSession<{ step: string }>(ALICE);
  assert.equal(session?.step, "choosing_cl_template");
});

test("the daily limit stops AI calls", async () => {
  process.env["MAX_AI_RUNS_PER_DAY"] = "1";
  const user = 303;
  await say(user, "/new");
  await say(user, "Accountant");
  await upload(user);
  await tap(user, `wz_cv:${app.cvTemplate}`);
  await tap(user, `wz_cl:${app.clTemplate}`);
  assert.match(lastTo(user), /today's limit/);
  assert.equal(aiCalls, 1);
});

test("/deletemydata removes only that user's data, after confirming", async () => {
  const mine = await saveCv(BOB);
  await say(BOB, "/deletemydata");
  await tap(BOB, "data:keep");
  await say(BOB, "/list");
  assert.ok(lastTo(BOB).includes(mine));

  await tap(BOB, "data:delete");
  await say(BOB, "/list");
  assert.match(lastTo(BOB), /No saved documents/);
  await say(ALICE, "/list");
  assert.doesNotMatch(lastTo(ALICE), /No saved documents/);
});

test("only admins manage users, and blocked users are refused", async () => {
  await say(BOB, `/block ${ALICE}`);
  assert.match(lastTo(BOB), /Unknown command/);

  await say(ADMIN, "/users");
  assert.ok(lastTo(ADMIN).includes(String(BOB)));
  await say(ADMIN, `/block ${ADMIN}`);
  assert.match(lastTo(ADMIN), /cannot be blocked/);

  await say(ADMIN, `/block ${BOB}`);
  await say(BOB, "/list");
  assert.equal(lastTo(BOB), "Not authorized.");
  await tap(BOB, "wz:start");
  assert.equal(await app.loadSession(BOB), null);

  await say(ADMIN, `/unblock ${BOB}`);
  await say(BOB, "/list");
  assert.notEqual(lastTo(BOB), "Not authorized.");
});

test("group chats and people off the allow list are refused", async () => {
  await app.handleUpdate({ message: { chat: { id: -5, type: "group" }, text: "/list" } });
  assert.match(lastTo(-5), /private chat/);

  process.env["TELEGRAM_ALLOWED_IDS"] = String(ALICE);
  await say(BOB, "/list");
  assert.equal(lastTo(BOB), "Not authorized.");
});

const request = (route: string, method = "GET", headers: Record<string, string> = {}) =>
  new NextRequest(`http://localhost${route}`, { method, headers });

test("the API is private by default", () => {
  const status = (route: string, method?: string, headers?: Record<string, string>) =>
    app.proxy(request(route, method, headers)).status;

  assert.equal(status("/api/documents"), 503);
  process.env["API_KEY"] = "key";
  for (const [route, method] of [
    ["/api/documents", "GET"],
    ["/api/documents/1", "DELETE"],
    ["/api/generate", "POST"],
    ["/api/ai/generate", "POST"],
    ["/api/ai/extract", "POST"],
    ["/api/files/1", "DELETE"],
    ["/api/anything-new", "GET"],
  ]) {
    assert.equal(status(route, method), 401, route);
    assert.equal(status(route, method, { authorization: "Bearer wrong" }), 401, route);
    assert.equal(status(route, method, { authorization: "Bearer key" }), 200, route);
  }
  assert.equal(status("/api/health"), 200);
  assert.equal(status("/api/files/1"), 200);
});

test("the Telegram routes require the webhook secret", async () => {
  const change = (headers?: Record<string, string>) =>
    app.setWebhook.POST(request("/api/telegram/set-webhook", "POST", headers));
  const update = (headers?: Record<string, string>) =>
    app.webhook.POST(request("/api/telegram/webhook", "POST", headers));

  assert.equal((await change()).status, 503);
  assert.equal((await update()).status, 503);
  process.env["TELEGRAM_WEBHOOK_SECRET"] = "s3cret";
  assert.equal((await change()).status, 401);
  assert.equal((await app.setWebhook.GET(request("/api/telegram/set-webhook"))).status, 401);
  assert.equal((await update({ "x-telegram-bot-api-secret-token": "no" })).status, 401);
  // Right secret: past the check, and refused only because the body is empty.
  assert.equal((await change({ authorization: "Bearer s3cret" })).status, 400);
  assert.equal((await update({ "x-telegram-bot-api-secret-token": "s3cret" })).status, 400);
});
