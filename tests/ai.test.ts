import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";
import HTMLtoDOCX from "html-to-docx";
import { extractCvFromFile, generateCoverLetter, generateCv, getModel } from "@/lib/server/ai";
import { POST as generateRoute } from "@/app/api/ai/generate/route";

// Every DeepSeek call is mocked: no network, no key, no cost.

const CV = {
  fullName: "Jane Sample",
  summary: "Accountant",
  skills: ["Excel"],
  experience: [],
  education: [],
};
const LETTER = { fullName: "Jane Sample", blocks: [{ paragraph: "Dear team" }] };

interface Call {
  url: string;
  headers: Record<string, string>;
  body: {
    model: string;
    messages: { role: string; content: string }[];
    response_format: unknown;
    thinking: unknown;
  };
}

const realFetch = globalThis.fetch;
const realEnv = { ...process.env };
let calls: Call[] = [];

function reply(content: string, finish_reason = "stop"): Response {
  return Response.json({ choices: [{ message: { content }, finish_reason }] });
}

function mockDeepSeek(...responses: Response[]): void {
  globalThis.fetch = (async (url: string, init: RequestInit) => {
    calls.push({
      url,
      headers: init.headers as Record<string, string>,
      body: JSON.parse(init.body as string),
    });
    const next = responses.shift();
    assert.ok(next, "unexpected extra DeepSeek call");
    return next;
  }) as typeof fetch;
}

/** A one-page PDF; pass an empty string for a page without text, like a scan. */
function makePdf(text: string): Buffer {
  const stream = text ? `BT /F1 12 Tf 72 720 Td (${text}) Tj ET` : "";
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    `<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  let pdf = "%PDF-1.4\n";
  const offsets = objects.map((object, i) => {
    const offset = pdf.length;
    pdf += `${i + 1} 0 obj\n${object}\nendobj\n`;
    return offset;
  });
  const xref = pdf.length;
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (const offset of offsets) pdf += `${String(offset).padStart(10, "0")} 00000 n \n`;
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`;
  return Buffer.from(pdf, "latin1");
}

const pdfUpload = (text: string) => ({
  buffer: makePdf(text),
  filename: "cv.pdf",
  contentType: "application/pdf",
});

beforeEach(() => {
  calls = [];
  process.env["DEEPSEEK_API_KEY"] = "test-key";
  delete process.env["DEEPSEEK_MODEL"];
});

afterEach(() => {
  globalThis.fetch = realFetch;
  process.env = { ...realEnv };
});

test("generates a CV through DeepSeek JSON mode", async () => {
  mockDeepSeek(reply(JSON.stringify(CV)));
  assert.deepEqual(await generateCv({ targetTitle: "Accountant" }), CV);

  const [call] = calls;
  assert.equal(call.url, "https://api.deepseek.com/chat/completions");
  assert.equal(call.headers.authorization, "Bearer test-key");
  assert.equal(call.body.model, "deepseek-flash");
  assert.deepEqual(call.body.response_format, { type: "json_object" });
  assert.deepEqual(call.body.thinking, { type: "disabled" });
  assert.match(call.body.messages[0].content, /JSON/);
  assert.match(call.body.messages[1].content, /Target role: Accountant/);
});

test("DEEPSEEK_MODEL overrides the default", () => {
  process.env["DEEPSEEK_MODEL"] = "deepseek-v4-pro";
  assert.equal(getModel(), "deepseek-v4-pro");
});

test("generates a cover letter", async () => {
  mockDeepSeek(reply(JSON.stringify(LETTER)));
  assert.deepEqual(await generateCoverLetter({ company: "Example Trust" }), LETTER);
});

test("asks again after a blank answer", async () => {
  mockDeepSeek(reply("   "), reply(JSON.stringify(CV)));
  assert.deepEqual(await generateCv({}), CV);
  assert.equal(calls.length, 2);
});

test("retries when DeepSeek is busy", async () => {
  mockDeepSeek(Response.json({}, { status: 503 }), reply(JSON.stringify(CV)));
  assert.deepEqual(await generateCv({}), CV);
  assert.equal(calls.length, 2);
});

test("fails after two incomplete answers", async () => {
  mockDeepSeek(reply('{"fullName":"Jane"}'), reply('{"fullName":"Jane"}'));
  await assert.rejects(generateCv({}), /failed validation/);
});

test("reports an answer that was cut off", async () => {
  mockDeepSeek(reply("{", "length"), reply("{", "length"));
  await assert.rejects(generateCv({}), /cut off/);
});

test("reads a PDF and sends its text", async () => {
  mockDeepSeek(reply(JSON.stringify(CV)));
  assert.deepEqual(await extractCvFromFile(pdfUpload("Jane Sample Accountant")), CV);
  assert.match(calls[0].body.messages[1].content, /Jane Sample Accountant/);
});

test("reads a Word file and sends its text", async () => {
  mockDeepSeek(reply(JSON.stringify(CV)));
  const docx = await HTMLtoDOCX("<p>Jane Sample from Kampala</p>");
  const buffer = Buffer.from(docx as unknown as ArrayBuffer);
  await extractCvFromFile({ buffer, filename: "cv.docx", contentType: "" }, "Finance job");
  assert.match(calls[0].body.messages[1].content, /Jane Sample from Kampala/);
  assert.match(calls[0].body.messages[1].content, /Finance job/);
});

test("rejects scanned PDFs and other files without calling DeepSeek", async () => {
  mockDeepSeek();
  await assert.rejects(extractCvFromFile(pdfUpload("")), /no readable text/);
  const image = { buffer: Buffer.from("x"), filename: "cv.png", contentType: "image/png" };
  await assert.rejects(extractCvFromFile(image), /Unsupported file type/);
  assert.equal(calls.length, 0);
});

test("the API route explains a missing key and passes on DeepSeek errors", async () => {
  const post = () =>
    generateRoute(
      new Request("http://localhost/api/ai/generate", {
        method: "POST",
        body: JSON.stringify({ kind: "cv" }),
      }) as Parameters<typeof generateRoute>[0],
    );

  const error = { error: { message: "Insufficient Balance" } };
  mockDeepSeek(Response.json(error, { status: 402 }), Response.json(error, { status: 402 }));
  const failed = await post();
  assert.equal(failed.status, 502);
  assert.deepEqual(await failed.json(), { error: "Insufficient Balance" });

  delete process.env["DEEPSEEK_API_KEY"];
  const unset = await post();
  assert.equal(unset.status, 500);
  assert.match((await unset.json()).error, /DEEPSEEK_API_KEY/);
});
