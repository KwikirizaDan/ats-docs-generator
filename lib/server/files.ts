import { mkdirSync, readFileSync, unlinkSync, writeFileSync } from "node:fs";
import path from "node:path";
import { randomUUID } from "node:crypto";
import {
  createFileRecord,
  deleteFileRecord,
  getFileRecord,
} from "./db";
import { filesDir, publicBaseUrl } from "./config";
import type { FileRecord } from "@/lib/types";

export function filePathFor(record: Pick<FileRecord, "id" | "filename">): string {
  const extension = path.extname(record.filename);
  return path.join(filesDir(), `${record.id}${extension}`);
}

export function fileToRecord(id: string): Promise<FileRecord | null> {
  return getFileRecord(id);
}

export async function storeGeneratedFile(
  bytes: Uint8Array,
  filename: string,
  contentType: string,
): Promise<FileRecord> {
  const id = randomUUID();
  return storeFileWithId(id, bytes, filename, contentType);
}

async function storeFileWithId(
  id: string,
  bytes: Uint8Array,
  filename: string,
  contentType: string,
): Promise<FileRecord> {
  mkdirSync(filesDir(), { recursive: true });
  const extension = path.extname(filename);
  writeFileSync(path.join(filesDir(), `${id}${extension}`), Buffer.from(bytes));
  return createFileRecord({
    id,
    filename,
    contentType,
    size: bytes.byteLength,
  });
}

export async function readStoredFile(
  record: FileRecord,
): Promise<Buffer> {
  return readFileSync(filePathFor(record));
}

export async function removeStoredFile(id: string): Promise<boolean> {
  const record = await getFileRecord(id);
  if (!record) return false;
  try {
    unlinkSync(filePathFor(record));
  } catch {
    // ignore missing file on disk
  }
  await deleteFileRecord(id);
  return true;
}

export function fileDownloadUrl(record: FileRecord): string {
  const base = publicBaseUrl();
  const pathname = `/api/files/${record.id}`;
  return base ? `${base}${pathname}` : pathname;
}