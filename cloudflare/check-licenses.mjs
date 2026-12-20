// Task 35: the licence gate of the `cloudflare` CI job. It reads package-lock.json and fails when a
// PRODUCTION dependency (not dev, not optional) has a licence outside the allowed list. The Worker
// has no runtime dependencies, so today this passes on an empty set; it exists so that adding one
// cannot slip in unnoticed. wrangler/miniflare and their optional sharp/libvips (LGPL-3.0) are dev
// tooling: not distributed, not installed in CI or deploy (THIRD-PARTY.md).
//
// usage: node check-licenses.mjs [package-lock.json]
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export const ALLOWED = ["MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "0BSD", "CC0-1.0", "BlueOak-1.0.0", "Python-2.0"];

/** `(MIT OR Apache-2.0)` passes if one side is allowed; `A AND B` only if both are. */
function allowed(expr) {
  if (typeof expr !== "string" || !expr.trim()) return false;
  const e = expr.replace(/[()]/g, " ").trim();
  if (/\sAND\s/.test(e)) return e.split(/\s+AND\s+/).every((p) => allowed(p));
  return e.split(/\s+OR\s+/).some((p) => ALLOWED.includes(p.trim()));
}

/** The production entries of a parsed lock file: not the root, not dev, not optional. */
export const production = (lock) =>
  Object.entries(lock.packages ?? {}).filter(([path, p]) => path !== "" && !p.dev && !p.optional && !p.devOptional);

/** The problems found in a parsed lock file, as strings. */
export const check = (lock) =>
  production(lock)
    .filter(([, p]) => !allowed(p.license))
    .map(([path, p]) => `${path}: licence ${JSON.stringify(p.license ?? null)} is not in the allowed list`);

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const file = process.argv[2] ?? fileURLToPath(new URL("package-lock.json", import.meta.url));
  const lock = JSON.parse(readFileSync(file, "utf8"));
  const bad = check(lock);
  if (bad.length) {
    console.error(`licence gate failed (allowed: ${ALLOWED.join(", ")}):\n${bad.join("\n")}`);
    process.exit(1);
  }
  console.log(`licence gate ok: ${production(lock).length} production dependencies, all within ${ALLOWED.join(", ")}`);
}
