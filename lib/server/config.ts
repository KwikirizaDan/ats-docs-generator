import path from "node:path";

export function dataDir(): string {
  return process.env["DATA_DIR"] || path.join(process.cwd(), "data");
}

export function filesDir(): string {
  return path.join(dataDir(), "files");
}

export function publicBaseUrl(): string {
  const explicit = process.env["PUBLIC_BASE_URL"];
  if (explicit) return explicit.replace(/\/+$/, "");
  return "";
}