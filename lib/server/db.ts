import { randomUUID } from "node:crypto";
import {
  existsSync,
  mkdirSync,
  readFileSync,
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

function persist(database: Database): void {
  const bytes = database.export();
  writeFileSync(DB_PATH, Buffer.from(bytes));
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

async function getDb(): Promise<Database> {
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
  `);

  dbInstance = database;
  loadedMtime = currentMtime ?? fileMtime();

  if (currentMtime === null) {
    persist(database);
  }
  return database;
}

export async function listDocuments(
  kind?: TemplateCategory,
): Promise<DocumentRecord[]> {
  const db = await getDb();
  const sql = kind
    ? "SELECT * FROM documents WHERE kind = ? ORDER BY updated_at DESC"
    : "SELECT * FROM documents ORDER BY updated_at DESC";
  const stmt = db.prepare(sql);
  if (kind) stmt.bind([kind]);

  const rows: DocumentRecord[] = [];
  while (stmt.step()) {
    rows.push(rowToRecord(stmt.getAsObject()));
  }
  stmt.free();
  return rows;
}

export async function getDocument(id: string): Promise<DocumentRecord | null> {
  const db = await getDb();
  const stmt = db.prepare("SELECT * FROM documents WHERE id = ?");
  stmt.bind([id]);
  let record: DocumentRecord | null = null;
  if (stmt.step()) {
    record = rowToRecord(stmt.getAsObject());
  }
  stmt.free();
  return record;
}

export async function createDocument(
  input: DocumentInput,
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
    "INSERT INTO documents (id, kind, name, data, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
    [
      record.id,
      record.kind,
      record.name,
      JSON.stringify(record.data),
      record.createdAt,
      record.updatedAt,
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
  const existing = await getDocument(id);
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