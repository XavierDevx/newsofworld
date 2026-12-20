// Task 35 T3: fills the LOCAL D1 of `wrangler dev --local` with the rows of a conformance fixture.
// No Cloudflare account, no token, no network: it only ever runs `wrangler d1 execute --local`,
// which writes under cloudflare/.wrangler/ (ignored by git).
//
// usage: node seed-local.mjs <fixture.json>
//   fixture: the file backend/tests/test_worker_conformance.py writes when NOW_CONFORMANCE_FIXTURE_OUT
//   is set (see README.md). Synthetic data only: never point this at a real export.
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { SCHEMA } from "./test/d1.mjs";

const [, , fixturePath] = process.argv;
if (!fixturePath) {
  console.error("usage: node seed-local.mjs <fixture.json>");
  process.exit(2);
}
const { rows } = JSON.parse(readFileSync(fixturePath, "utf8"));
if (!rows || typeof rows !== "object") {
  console.error("seed-local: the fixture has no `rows` object");
  process.exit(2);
}

const quote = (text) => `'${String(text).replaceAll("'", "''")}'`;
// the fixture's clock is frozen in the past: the stamp is renewed so that /health says "ok", not "stale"
const stamp = new Date().toISOString();
const statements = [SCHEMA, "DELETE FROM snapshots"];
// A statement may hold about 100 KB (D1's own limit; a bigger one fails with SQLITE_TOOBIG), and the
// registry row is bigger: long bodies go in as one INSERT and a few appends of 20,000 characters.
const CHUNK = 20_000;
for (const [key, text] of Object.entries(rows)) {
  const body = key === "meta:published" ? stamp : text;
  const chars = Array.from(body); // by code point: a chunk never cuts a surrogate pair
  const parts = Array.from({ length: Math.max(1, Math.ceil(chars.length / CHUNK)) }, (_, i) =>
    chars.slice(i * CHUNK, (i + 1) * CHUNK).join(""),
  );
  statements.push(
    `INSERT INTO snapshots (key, body, hash, updated_at) VALUES (${quote(key)}, ${quote(parts[0])}, 'seed', ${quote(stamp)})`,
  );
  for (const more of parts.slice(1)) {
    statements.push(`UPDATE snapshots SET body = body || ${quote(more)} WHERE key = ${quote(key)}`);
  }
}

const dir = mkdtempSync(join(tmpdir(), "now-seed-"));
const file = join(dir, "seed.sql");
try {
  writeFileSync(file, statements.join(";\n") + ";\n", "utf8");
  // `--local` is fixed here: this script cannot reach a remote database.
  const run = spawnSync("npx", ["wrangler", "d1", "execute", "DB", "--local", "--file", file], {
    encoding: "utf8",
    cwd: new URL(".", import.meta.url),
    env: { ...process.env, WRANGLER_SEND_METRICS: "false", CLOUDFLARE_API_TOKEN: "", CLOUDFLARE_ACCOUNT_ID: "" },
  });
  if (run.status !== 0) {
    console.error(run.stdout, run.stderr);
    process.exit(run.status ?? 1);
  }
  console.log(`seed-local: ${Object.keys(rows).length} rows in the local D1`);
} finally {
  rmSync(dir, { recursive: true, force: true });
}
