import { existsSync, readdirSync } from "node:fs";
import path from "node:path";
import puppeteer from "puppeteer-core";
import htmlToDocx from "html-to-docx";

function findChromium(): string | undefined {
  const explicit = process.env["APP_BROWSER_PATH"];
  if (explicit && existsSync(explicit)) return explicit;

  const candidates = [
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
    "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/snap/bin/chromium",
  ];
  for (const candidate of candidates) {
    if (existsSync(candidate)) return candidate;
  }

  for (const root of [
    "C:/Program Files/Microsoft/EdgeCore",
    "C:/Program Files (x86)/Microsoft/EdgeCore",
  ]) {
    if (!existsSync(root)) continue;
    const versions = readdirSync(root).sort();
    for (let i = versions.length - 1; i >= 0; i--) {
      const executable = path.join(root, versions[i], "msedge.exe");
      if (existsSync(executable)) return executable;
    }
  }
  return undefined;
}

let browserInstance: Promise<import("puppeteer-core").Browser> | null = null;

function getBrowser(): Promise<import("puppeteer-core").Browser> {
  if (browserInstance) return browserInstance;
  const executablePath = findChromium();
  if (!executablePath) {
    throw new Error(
      "No Chromium/Edge executable found. Set APP_BROWSER_PATH to a chrome or msedge.exe path.",
    );
  }
  browserInstance = puppeteer.launch({
    executablePath,
    headless: true,
    args: ["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"],
  });
  return browserInstance;
}

export async function generatePdf(html: string): Promise<Buffer> {
  const browser = await getBrowser();
  const page = await browser.newPage();
  try {
    await page.setContent(html, { waitUntil: "load" });
    const bytes = await page.pdf({
      format: "A4",
      printBackground: true,
      preferCSSPageSize: true,
    });
    return Buffer.from(bytes);
  } finally {
    await page.close();
  }
}

export async function generateDocx(html: string): Promise<Buffer> {
  return (await htmlToDocx(html, null, {
    footer: true,
    pageNumber: true,
  })) as Buffer;
}