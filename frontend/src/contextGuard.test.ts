import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { unpublishable } from "../context-guard";

const folder = (files: Record<string, unknown>) => {
  const dir = join(mkdtempSync(join(tmpdir(), "guard-")), "context");
  mkdirSync(dir);
  for (const [name, data] of Object.entries(files)) writeFileSync(join(dir, name), JSON.stringify(data));
  return dir;
};

describe("unpublishable", () => {
  it("names a draft and a dossier without licence, and passes a published one", () => {
    const dir = folder({
      "index.json": [],
      "draft.json": { draft: true, licence: "X" },
      "unlicensed.json": { draft: false, licence: null },
      "good.json": { draft: false, licence: "X" },
    });
    expect(unpublishable(dir)).toEqual(["draft.json", "unlicensed.json"]);
  });

  it("passes the committed folder and a missing one", () => {
    expect(unpublishable("public/context")).toEqual([]);
    expect(unpublishable("public/nothing")).toEqual([]);
  });
});
