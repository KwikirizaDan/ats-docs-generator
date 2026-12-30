import { randomUUID } from "node:crypto";
import {
  existsSync,
  mkdirSync,
  readFileSync,
  renameSync,
  statSync,
  writeFileSync,
} from "node:fs";
import path from "node:path";
import initSqlJs, { type Database } from "sql.js";
import { dataDir } from "./config";
import type {
  CvData,
  CoverLetterData,
  DocumentInput,
  DocumentRecord,
  FileRecord,
  TemplateCategory,
} from "@/lib/types";

const DATA_DIR = dataDir();
const DB_PATH = path.join(DATA_DIR, "app.db");
const WASM_PATH = path.join(
  process.cwd(),
  "node_modules",
  "sql.js",
  "dist",
  "sql-wasm.wasm",
);

let initPromise: Promise<import("sql.js").SqlJsStatic> | null = null;
let dbInstance: Database | null = null;
let loadedMtime: number | null = null;

function now(): string {
  return new Date().toISOString();
}

function fileMtime(): number | null {
  if (!existsSync(DB_PATH)) return null;
  return statSync(DB_PATH).mtimeMs;
}

export function persist(database: Database): void {
  const bytes = database.export();
  // Write then rename, so a crash cannot leave a half-written database.
  const temporary = `${DB_PATH}.${process.pid}.tmp`;
  writeFileSync(temporary, Buffer.from(bytes));
  renameSync(temporary, DB_PATH);
  loadedMtime = fileMtime();
}

function rowToRecord(row: Record<string, unknown>): DocumentRecord {
  return {
    id: String(row.id),
    kind: row.kind as TemplateCategory,
    name: String(row.name),
    data: JSON.parse(String(row.data)) as CvData | CoverLetterData,
    createdAt: String(row.created_at),
    updatedAt: String(row.updated_at),
  };
}

export async function getDb(): Promise<Database> {
  if (!initPromise) {
    initPromise = initSqlJs({ locateFile: () => WASM_PATH });
  }
  const SQL = await initPromise;

  const currentMtime = fileMtime();
  if (dbInstance && currentMtime === loadedMtime) {
    return dbInstance;
  }

  mkdirSync(DATA_DIR, { recursive: true });
  const database = currentMtime !== null
    ? new SQL.Database(new Uint8Array(readFileSync(DB_PATH)))
    : new SQL.Database();

  database.run(`
    CREATE TABLE IF NOT EXISTS documents (
      id TEXT PRIMARY KEY,
      kind TEXT NOT NULL,
      name TEXT NOT NULL,
      data TEXT NOT NULL,
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS files (
      id TEXT PRIMARY KEY,
      filename TEXT NOT NULL,
      content_type TEXT NOT NULL,
      size INTEGER NOT NULL,
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS users (
      chat_id INTEGER PRIMARY KEY,
      status TEXT NOT NULL DEFAULT 'active',
      ai_runs INTEGER NOT NULL DEFAULT 0,
      ai_runs_day TEXT,
      created_at TEXT NOT NULL,
      last_seen_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS sessions (
      chat_id INTEGER PRIMARY KEY,
      state TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );
  `);
  // Databases from before Telegram users existed have no owner column.
  const columns = database.exec("PRAGMA table_info(documents)")[0].values;
  if (!columns.some((column) => column[1] === "owner_chat_id")) {
    database.run("ALTER TABLE documents ADD COLUMN owner_chat_id INTEGER");
  }

  dbInstance = database;
  loadedMtime = currentMtime ?? fileMtime();

  if (currentMtime === null) {
    persist(database);
  }
  return database;
}

/** Whose documents to touch: a Telegram chat id, or "any" for the API-key-protected API. */
export type Owner = number | "any";

export async function listDocuments(
  owner: Owner,
  kind?: TemplateCategory,
): Promise<DocumentRecord[]> {
  const db = await getDb();
  const stmt = db.prepare(
    `SELECT * FROM documents
     WHERE (? = 'any' OR owner_chat_id = ?) AND (? IS NULL OR kind = ?)
     ORDER BY updated_at DESC`,
  );
  stmt.bind([owner, owner, kind ?? null, kind ?? null]);

  const rows: DocumentRecord[] = [];
  while (stmt.step()) {
    rows.push(rowToRecord(stmt.getAsObject()));
  }
  stmt.free();
  return rows;
}

export async function getDocument(id: string, owner: Owner): Promise<DocumentRecord | null> {
  const db = await getDb();
  const stmt = db.prepare(
    "SELECT * FROM documents WHERE id = ? AND (? = 'any' OR owner_chat_id = ?)",
  );
  stmt.bind([id, owner, owner]);
  let record: DocumentRecord | null = null;
  if (stmt.step()) {
    record = rowToRecord(stmt.getAsObject());
  }
  stmt.free();
  return record;
}

export async function createDocument(
  input: DocumentInput,
  ownerChatId: number | null = null,
): Promise<DocumentRecord> {
  const db = await getDb();
  const timestamp = now();
  const record: DocumentRecord = {
    id: randomUUID(),
    kind: input.kind,
    name: input.name,
    data: input.data,
    createdAt: timestamp,
    updatedAt: timestamp,
  };

  db.run(
    "INSERT INTO documents (id, kind, name, data, created_at, updated_at, owner_chat_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
    [
      record.id,
      record.kind,
      record.name,
      JSON.stringify(record.data),
      record.createdAt,
      record.updatedAt,
      ownerChatId,
    ],
  );
  persist(db);
  return record;
}

export async function updateDocument(
  id: string,
  input: Partial<Pick<DocumentInput, "name" | "data">>,
): Promise<DocumentRecord | null> {
  const db = await getDb();
  const existing = await getDocument(id, "any");
  if (!existing) return null;

  const name = input.name ?? existing.name;
  const data = input.data ?? existing.data;
  const updatedAt = now();

  db.run(
    "UPDATE documents SET name = ?, data = ?, updated_at = ? WHERE id = ?",
    [name, JSON.stringify(data), updatedAt, id],
  );
  persist(db);
  return { ...existing, name, data, updatedAt };
}

export async function deleteDocument(id: string): Promise<boolean> {
  const db = await getDb();
  db.run("DELETE FROM documents WHERE id = ?", [id]);
  persist(db);
  return true;
}

function rowToFileRecord(row: Record<string, unknown>): FileRecord {
  return {
    id: String(row.id),
    filename: String(row.filename),
    contentType: String(row.content_type),
    size: Number(row.size),
    createdAt: String(row.created_at),
  };
}

export async function createFileRecord(
  input: Pick<FileRecord, "id" | "filename" | "contentType" | "size">,
): Promise<FileRecord> {
  const db = await getDb();
  const record: FileRecord = {
    ...input,
    createdAt: now(),
  };
  db.run(
    "INSERT INTO files (id, filename, content_type, size, created_at) VALUES (?, ?, ?, ?, ?)",
    [
      record.id,
      record.filename,
      record.contentType,
      record.size,
      record.createdAt,
    ],
  );
  persist(db);
  return record;
}

export async function getFileRecord(id: string): Promise<FileRecord | null> {
  const db = await getDb();
  const stmt = db.prepare("SELECT * FROM files WHERE id = ?");
  stmt.bind([id]);
  let record: FileRecord | null = null;
  if (stmt.step()) {
    record = rowToFileRecord(stmt.getAsObject());
  }
  stmt.free();
  return record;
}

export async function deleteFileRecord(id: string): Promise<boolean> {
  const db = await getDb();
  db.run("DELETE FROM files WHERE id = ?", [id]);
  persist(db);
  return true;
}