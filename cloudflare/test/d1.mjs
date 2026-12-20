// A D1-like binding over node:sqlite: the same SQL runs on the real schema of publish.py.
// Only the part of the D1 API the Worker may use exists here: prepare().bind().first().
import { DatabaseSync } from "node:sqlite";

// Must equal `SCHEMA` in backend/now/publish.py (a test compares them).
export const SCHEMA =
  "CREATE TABLE IF NOT EXISTS snapshots (" +
  "key TEXT PRIMARY KEY, body TEXT NOT NULL, hash TEXT NOT NULL, updated_at TEXT NOT NULL)";

/** A fresh in-memory database with the schema and the given `{key: body}` rows. */
export function makeDb(rows = {}) {
  const db = new DatabaseSync(":memory:");
  db.exec(SCHEMA);
  const insert = db.prepare("INSERT INTO snapshots (key, body, hash, updated_at) VALUES (?, ?, ?, ?)");
  for (const [key, body] of Object.entries(rows)) insert.run(key, body, "h", "2026-12-21T00:00:00+00:00");
  return db;
}

/** The binding the Worker sees. `log` records every statement with its bound parameters. */
export function fakeD1(db) {
  const log = [];
  return {
    log,
    prepare(sql) {
      const entry = { sql, params: [] };
      log.push(entry);
      return {
        bind(...params) {
          entry.params = params;
          return this;
        },
        async first(column) {
          const row = db.prepare(sql).get(...entry.params);
          if (row === undefined) return null;
          return column === undefined ? { ...row } : row[column];
        },
      };
    },
  };
}

/** A binding whose reads fail: `mode` is "sync" (prepare throws) or "async" (first rejects). */
export function brokenD1(error = new Error("D1_ERROR: daily limit reached"), mode = "async") {
  return {
    prepare() {
      if (mode === "sync") throw error;
      return { bind: () => ({ first: () => Promise.reject(error) }) };
    },
  };
}
