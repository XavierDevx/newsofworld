import react from "@vitejs/plugin-react";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";
import { unpublishable } from "./context-guard.ts";

/** Stamp public/sw.js with a hash of this build, so the service worker changes with every release. */
function serviceWorkerBuildId(): Plugin {
  let outDir = "dist";
  let names = "";
  return {
    name: "service-worker-build-id",
    apply: "build",
    configResolved(config) {
      outDir = config.build.outDir;
    },
    writeBundle(_options, bundle) {
      names = Object.keys(bundle).sort().join("|"); // hashed asset names change with their content
    },
    // the public folder is copied into the output after the bundle is written
    closeBundle() {
      const hash = createHash("sha256").update(names);
      for (const name of readdirSync("public", { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
        if (name.isFile() && name.name !== "sw.js") hash.update(readFileSync(join("public", name.name)));
      }
      const file = join(outDir, "sw.js");
      const source = readFileSync(file, "utf8");
      const stamped = source.replace('"now-shell-__BUILD_ID__"', `"now-shell-${hash.digest("hex").slice(0, 12)}"`);
      if (stamped === source) throw new Error("sw.js has no build-id placeholder in its CACHE name");
      writeFileSync(file, stamped);
    },
  };
}

/** A preview export (`--drafts`) must not reach a build, which is what gets published. */
function noDraftDossiers(): Plugin {
  return {
    name: "no-draft-dossiers",
    apply: "build",
    // before anything is built: thrown later, another plugin's error hides this one
    configResolved() {
      const bad = unpublishable("public/context");
      if (bad.length) throw new Error(`public/context holds dossiers that are not publishable: ${bad.join(", ")}`);
    },
  };
}

/** The `/*` block of public/_headers: the headers the static host sends on every response. */
function productionHeaders(): Record<string, string> {
  const headers: Record<string, string> = {};
  let all = false;
  for (const line of readFileSync("public/_headers", "utf8").split("\n")) {
    const text = line.trim(); // also handles CRLF
    if (!text || text.startsWith("#")) continue;
    if (!/^\s/.test(line)) {
      all = text === "/*";
      continue;
    }
    if (all) {
      const at = text.indexOf(":");
      if (at < 1) throw new Error(`public/_headers: not a "Name: value" line: ${text}`);
      headers[text.slice(0, at).trim()] = text.slice(at + 1).trim();
    }
  }
  return headers;
}

// The API has no /api prefix; in development the dev server proxies /api to the backend and
// strips it, so page routes (/story/12) never collide with API routes (/stories/12).
export default defineConfig({
  plugins: [react(), noDraftDossiers(), serviceWorkerBuildId()],
  preview: { headers: productionHeaders() },
  server: {
    proxy: {
      "/api": {
        target: process.env.NOW_API_TARGET ?? "http://127.0.0.1:8000",
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
  test: { include: ["src/**/*.test.ts"] },
});
