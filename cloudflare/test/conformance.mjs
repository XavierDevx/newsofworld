// Task 35 T2: runs the requests of a conformance fixture through worker.js and prints what the
// Worker answers. It does not judge: backend/tests/test_worker_conformance.py compares the output
// with FastAPI's answers to the same requests.
//
// usage: node test/conformance.mjs <fixture.json>
// fixture: { rows: {key: body}, cases: [{ method, target }, ...] }
// stdout:  JSON array, one { status, body, headers } per case, in order.
import { readFileSync } from "node:fs";

import worker from "../worker.js";
import { fakeD1, makeDb } from "./d1.mjs";

const HEADERS = ["content-type", "allow", "x-snapshot-published"];

const [, , path] = process.argv;
if (!path) {
  console.error("usage: node test/conformance.mjs <fixture.json>");
  process.exit(2);
}
const fixture = JSON.parse(readFileSync(path, "utf8"));
const env = { DB: fakeD1(makeDb(fixture.rows)) };

const out = [];
for (const { method, target } of fixture.cases) {
  const res = await worker.fetch(new Request(`https://now-api.test${target}`, { method }), env, {});
  out.push({
    status: res.status,
    body: await res.text(),
    headers: Object.fromEntries(HEADERS.filter((h) => res.headers.has(h)).map((h) => [h, res.headers.get(h)])),
  });
}
process.stdout.write(JSON.stringify(out));
