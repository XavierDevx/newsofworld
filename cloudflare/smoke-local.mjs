// Task 35 T3: the `wrangler dev --local` smoke. Starts the Worker on workerd with an EMPTY local D1,
// checks it, seeds the local D1 from a conformance fixture, checks every route again, stops.
// Needs no Cloudflare account, token or network (wrangler may try to phone home for metrics: it is
// told not to, and a refusal is harmless).
//
// usage: node smoke-local.mjs <fixture.json> [port]     (npm run smoke -- <fixture.json>)
import { spawn, spawnSync } from "node:child_process";
import { readFileSync, rmSync } from "node:fs";

const [, , fixturePath, portArg] = process.argv;
if (!fixturePath) {
  console.error("usage: node smoke-local.mjs <fixture.json> [port]");
  process.exit(2);
}
const port = Number(portArg ?? 8799);
const base = `http://127.0.0.1:${port}`;
const rows = JSON.parse(readFileSync(fixturePath, "utf8")).rows;
const here = new URL(".", import.meta.url);

const firstStory = JSON.parse(rows["list:digest:world:trend"]).stories[0].id;
const sourcesTotal = JSON.parse(rows.sources).total;

let failures = 0;
async function check(label, path, { method = "GET", status, json } = {}) {
  const res = await fetch(base + path, { method });
  const text = await res.text();
  let ok = res.status === status;
  if (ok && json) {
    try {
      ok = json(JSON.parse(text)) === true;
    } catch {
      ok = false;
    }
  }
  if (!ok) failures += 1;
  console.log(`${ok ? "ok  " : "FAIL"} ${method} ${path} -> ${res.status} (${label})${ok ? "" : `: ${text.slice(0, 200)}`}`);
}

rmSync(new URL(".wrangler/state", here), { recursive: true, force: true }); // a truly empty database
const env = { ...process.env, WRANGLER_SEND_METRICS: "false", CLOUDFLARE_API_TOKEN: "", CLOUDFLARE_ACCOUNT_ID: "" };
const dev = spawn("npx", ["wrangler", "dev", "--local", "--port", String(port), "--ip", "127.0.0.1"], {
  cwd: here,
  env,
  stdio: ["ignore", "pipe", "pipe"],
  detached: true, // its own process group, so that stopping it also stops workerd
});
let log = "";
dev.stdout.on("data", (d) => (log += d));
dev.stderr.on("data", (d) => (log += d));
const stop = () => {
  try {
    process.kill(-dev.pid, "SIGTERM");
  } catch {
    // already gone
  }
};

try {
  for (let i = 0; i < 120 && !log.includes("Ready on"); i++) await new Promise((r) => setTimeout(r, 500));
  if (!log.includes("Ready on")) throw new Error(`wrangler dev did not start:\n${log.slice(-800)}`);

  console.log("== before any publish (empty local D1, no table yet)");
  await check("health is empty", "/health", { status: 503, json: (b) => b.status === "empty" });
  await check("a list is not published", "/digest", { status: 503, json: (b) => b.detail !== undefined });
  await check("robots", "/robots.txt", { status: 200 });
  await check("reader paused", "/read?url=https://example.com", { status: 404 });

  console.log("== seeding the local D1");
  const seed = spawnSync("node", ["seed-local.mjs", fixturePath], { cwd: here, env, stdio: "inherit" });
  if (seed.status !== 0) throw new Error("seed-local.mjs failed");

  console.log("== after seeding");
  await check("health ok", "/health", { status: 200, json: (b) => b.status === "ok" && b.age_s < 120 });
  for (const section of ["world", "chile", "business", "tech", "health", "screen", "sport"]) {
    await check("digest", `/digest?section=${section}`, { status: 200, json: (b) => Array.isArray(b.stories) });
    await check("digest recent", `/digest?section=${section}&sort=recent`, { status: 200 });
    await check("week list", `/stories?section=${section}`, { status: 200 });
  }
  await check("story en", `/stories/${firstStory}`, { status: 200, json: (b) => b.id === firstStory });
  await check("story es", `/stories/${firstStory}?lang=es`, { status: 200, json: (b) => b.id === firstStory });
  await check("story missing", "/stories/999999", { status: 404 });
  await check("sources", "/sources", { status: 200, json: (b) => b.total === sourcesTotal && b.sources.length === 100 });
  await check("sources past 500", "/sources?limit=500&offset=500", {
    status: 200,
    json: (b) => b.sources.length === Math.max(0, sourcesTotal - 500),
  });
  await check("bad section", "/digest?section=moon", { status: 422 });
  await check("bad limit", "/sources?limit=501", { status: 422 });
  await check("bad id", "/stories/abc", { status: 422 });
  await check("POST refused", "/digest", { method: "POST", status: 405 });
  await check("unknown path", "/openapi.json", { status: 404 });
  await check("reader paused", "/read?url=https://example.com", { status: 404 });
  await check("robots", "/robots.txt", { status: 200 });
} catch (err) {
  failures += 1;
  console.error(String(err?.message ?? err));
} finally {
  stop();
}
console.log(failures === 0 ? "smoke: all checks passed" : `smoke: ${failures} check(s) FAILED`);
process.exit(failures === 0 ? 0 : 1);
