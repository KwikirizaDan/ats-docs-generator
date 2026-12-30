import { getDb, persist } from "./db";

// A Telegram private chat id is the user's identity; Telegram vouches for it.

export type UserStatus = "active" | "blocked";

export interface UserSummary {
  chatId: number;
  status: UserStatus;
  lastSeenAt: string;
  documents: number;
}

const SESSION_HOURS = 24;

/** Record that a user was here, creating them on first contact. */
export async function touchUser(chatId: number): Promise<UserStatus> {
  const db = await getDb();
  const now = new Date().toISOString();
  db.run(
    `INSERT INTO users (chat_id, created_at, last_seen_at) VALUES (?, ?, ?)
     ON CONFLICT(chat_id) DO UPDATE SET last_seen_at = excluded.last_seen_at`,
    [chatId, now, now],
  );
  persist(db);
  const [result] = db.exec("SELECT status FROM users WHERE chat_id = ?", [chatId]);
  return result.values[0][0] as UserStatus;
}

export async function setUserStatus(chatId: number, status: UserStatus): Promise<boolean> {
  const db = await getDb();
  db.run("UPDATE users SET status = ? WHERE chat_id = ?", [status, chatId]);
  const changed = db.getRowsModified() > 0;
  persist(db);
  return changed;
}

export async function listUsers(limit: number): Promise<{ total: number; users: UserSummary[] }> {
  const db = await getDb();
  const [count] = db.exec("SELECT COUNT(*) FROM users");
  const [rows] = db.exec(
    `SELECT chat_id, status, last_seen_at,
            (SELECT COUNT(*) FROM documents WHERE owner_chat_id = users.chat_id)
     FROM users ORDER BY last_seen_at DESC LIMIT ?`,
    [limit],
  );
  return {
    total: Number(count.values[0][0]),
    users: (rows?.values ?? []).map(([chatId, status, lastSeenAt, documents]) => ({
      chatId: Number(chatId),
      status: status as UserStatus,
      lastSeenAt: String(lastSeenAt),
      documents: Number(documents),
    })),
  };
}

/** Count one AI call against today's limit (UTC). False when the limit is used up. */
export async function takeAiRun(chatId: number, limit: number): Promise<boolean> {
  const db = await getDb();
  const today = new Date().toISOString().slice(0, 10);
  db.run(
    `UPDATE users SET ai_runs = CASE WHEN ai_runs_day = ? THEN ai_runs + 1 ELSE 1 END,
                      ai_runs_day = ?
     WHERE chat_id = ? AND (CASE WHEN ai_runs_day = ? THEN ai_runs ELSE 0 END) < ?`,
    [today, today, chatId, today, limit],
  );
  const taken = db.getRowsModified() > 0;
  persist(db);
  return taken;
}

function sessionCutoff(): string {
  return new Date(Date.now() - SESSION_HOURS * 3_600_000).toISOString();
}

export async function loadSession<T>(chatId: number): Promise<T | null> {
  const db = await getDb();
  const [result] = db.exec("SELECT state FROM sessions WHERE chat_id = ? AND updated_at >= ?", [
    chatId,
    sessionCutoff(),
  ]);
  return result ? (JSON.parse(String(result.values[0][0])) as T) : null;
}

export async function saveSession(chatId: number, state: unknown): Promise<void> {
  const db = await getDb();
  // Abandoned sessions can hold CV data, so do not keep them around.
  db.run("DELETE FROM sessions WHERE updated_at < ?", [sessionCutoff()]);
  db.run("INSERT OR REPLACE INTO sessions (chat_id, state, updated_at) VALUES (?, ?, ?)", [
    chatId,
    JSON.stringify(state),
    new Date().toISOString(),
  ]);
  persist(db);
}

export async function clearSession(chatId: number): Promise<void> {
  const db = await getDb();
  db.run("DELETE FROM sessions WHERE chat_id = ?", [chatId]);
  persist(db);
}

/** Delete a user's documents and session. The id stays so blocks and limits still hold. */
export async function deleteUserData(chatId: number): Promise<void> {
  const db = await getDb();
  db.run("DELETE FROM documents WHERE owner_chat_id = ?", [chatId]);
  db.run("DELETE FROM sessions WHERE chat_id = ?", [chatId]);
  persist(db);
}
