// Task 35 review fixes: the supply-chain and privacy settings live in files no unit test runs, so this
// file reads them as text and fails when someone loosens them. Line based on purpose: no YAML/TOML
// parser is installed (the Worker has no runtime dependencies and wrangler is the only dev one).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { spawnSync } from "node:child_process";
import { writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { check, production } from "../check-licenses.mjs";

const read = (p) => readFileSync(fileURLToPath(new URL(p, import.meta.url)), "utf8");
const toml = read("../wrangler.toml");
const deploy = read("../../.github/workflows/cloudflare-deploy.yml");
const ci = read("../../.github/workflows/ci.yml");
/** The steps of the deploy job, one string each (the `paths:` list also has 6-space dashes: skip it). */
const deploySteps = () => deploy.split("\n    steps:\n")[1].split(/\n {6}- /).map((s, i) => (i === 0 ? s.replace(/^ {6}- /, "") : s));
const code = (text) => text.split("\n").filter((l) => !l.trim().startsWith("#"));

/** The text of one job of ci.yml: from `  name:` to the next job at the same indent. */
function job(text, name) {
  const lines = text.split("\n");
  const start = lines.findIndex((l) => l === `  ${name}:`);
  assert.ok(start >= 0, `job ${name} exists`);
  let end = lines.findIndex((l, i) => i > start && /^ {2}\S/.test(l));
  if (end < 0) end = lines.length;
  return lines.slice(start, end).join("\n");
}

describe("wrangler.toml: nothing that logs request URLs, no telemetry", () => {
  it("invocation logs are off and wrangler sends no metrics", () => {
    assert.match(toml, /^\[observability\.logs\]\s*\n(?:[^\n\[]*\n)*?invocation_logs\s*=\s*false\b/m);
    assert.match(toml, /^send_metrics\s*=\s*false\b/m);
    assert.doesNotMatch(toml, /invocation_logs\s*=\s*true/);
  });
});

describe("cloudflare-deploy.yml: the job next to a token that can edit Workers", () => {
  it("every action is pinned by a full commit SHA, with the tag in a trailing comment", () => {
    const uses = code(deploy).filter((l) => /\buses:/.test(l));
    assert.ok(uses.length >= 2);
    for (const l of uses) assert.match(l, /uses:\s+[\w.-]+\/[\w.-]+@[0-9a-f]{40}\s+# v\d+/, l);
  });

  it("the ci.yml cloudflare job pins its actions the same way", () => {
    const uses = job(ci, "cloudflare").split("\n").filter((l) => /\buses:/.test(l));
    assert.ok(uses.length >= 2);
    for (const l of uses) assert.match(l, /uses:\s+[\w.-]+\/[\w.-]+@[0-9a-f]{40}\s+# v\d+/, l);
  });

  it("no npm cache in the job that holds secrets", () => {
    assert.ok(!code(deploy).some((l) => /^\s*cache:/.test(l)));
  });

  it("wrangler sends no metrics (workflow level env) and the optional packages are not installed", () => {
    assert.match(deploy, /^env:\s*\n\s+WRANGLER_SEND_METRICS:\s*"false"/m);
    const installs = code(deploy).filter((l) => /\bnpm (ci|install)\b/.test(l));
    assert.ok(installs.length >= 1);
    for (const l of installs) assert.match(l, /npm ci --omit=optional\b/);
  });

  it("the cloudflare CI job installs without optional packages and runs the licence gate", () => {
    const j = job(ci, "cloudflare");
    assert.match(j, /npm ci --omit=optional\b/);
    assert.doesNotMatch(j, /npm ci(?! --omit=optional)/);
    assert.match(j, /node check-licenses\.mjs/);
  });

  it("secrets are only read through env: (never `if: secrets.X`), and a first step gates the rest", () => {
    assert.ok(!code(deploy).some((l) => /\bif:.*secrets\./.test(l)));
    assert.match(deploy, /id: gate/);
    const steps = deploySteps();
    assert.ok(steps.length >= 5);
    assert.match(steps[0], /id: gate/, "the gate is the first step");
    for (const s of steps.slice(1)) assert.match(s, /steps\.gate\.outputs\.ready == 'true'/, s.split("\n")[0]);
  });

  it("the gate never prints a secret", () => {
    const gate = deploySteps()[0];
    for (const l of gate.split("\n").filter((x) => /\b(echo|printf)\b/.test(x))) {
      assert.doesNotMatch(l, /\$\{?CLOUDFLARE_|\$\{?D1_/, l);
    }
  });

  it("a rollback is a manual choice, compared in `if:` and never written into a `run:` line", () => {
    assert.match(deploy, /workflow_dispatch:\s*\n\s+inputs:\s*\n\s+action:/);
    assert.ok(code(deploy).some((l) => /\brun: npx wrangler rollback\b/.test(l)));
    assert.ok(!code(deploy).some((l) => /\$\{\{\s*(github\.event\.)?inputs\./.test(l) && !/\bif:/.test(l)));
  });

  it("a failed smoke test says what to do", () => {
    assert.match(deploy, /if:.*\bfailure\(\).*steps\.deploy\.outcome == 'success'.*steps\.smoke\.outcome == 'failure'/);
    assert.match(deploy, /id: deploy\b/);
    assert.match(deploy, /id: smoke\b/);
    assert.ok(code(deploy).some((l) => /npx wrangler rollback/.test(l)));
    const note = deploySteps().find((s) => s.includes("What to do after a failed smoke test"));
    assert.match(note, />> "\$GITHUB_STEP_SUMMARY"/);
    assert.match(note, /rollback/);
  });
});

describe("check-licenses.mjs", () => {
  const lock = (packages) => ({ packages: { "": { name: "now-api-worker" }, ...packages } });
  const run = (l) => {
    const file = join(mkdtempSync(join(tmpdir(), "lic-")), "package-lock.json");
    writeFileSync(file, JSON.stringify(l));
    return spawnSync(process.execPath, [fileURLToPath(new URL("../check-licenses.mjs", import.meta.url)), file], { encoding: "utf8" });
  };

  it("passes on the real lock file: the Worker has no production dependency", () => {
    const real = JSON.parse(read("../package-lock.json"));
    assert.equal(production(real).length, 0);
    assert.deepEqual(check(real), []);
  });

  it("accepts every licence of the list, SPDX alternatives and conjunctions", () => {
    for (const ok of ["MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "0BSD", "CC0-1.0", "BlueOak-1.0.0", "Python-2.0", "(MIT OR GPL-3.0-only)", "MIT AND ISC"]) {
      assert.deepEqual(check(lock({ "node_modules/a": { license: ok } })), [], ok);
    }
  });

  it("fails on a production dependency outside the list, a missing licence, an AND with one bad side", () => {
    for (const bad of ["GPL-3.0-only", "LGPL-3.0-or-later", "UNLICENSED", "(GPL-3.0-only AND MIT)", "", undefined]) {
      assert.equal(check(lock({ "node_modules/a": { license: bad } })).length, 1, String(bad));
    }
    const r = run(lock({ "node_modules/a": { license: "LGPL-3.0" } }));
    assert.equal(r.status, 1);
    assert.match(r.stderr, /node_modules\/a/);
  });

  it("ignores dev and optional packages (wrangler, sharp/libvips)", () => {
    const l = lock({
      "node_modules/w": { license: "MIT", dev: true },
      "node_modules/sharp": { license: "Apache-2.0", dev: true, optional: true },
      "node_modules/libvips": { license: "LGPL-3.0-or-later", optional: true },
      "node_modules/x": { license: "GPL-3.0-only", devOptional: true },
    });
    assert.deepEqual(check(l), []);
    assert.equal(run(l).status, 0);
  });
});
