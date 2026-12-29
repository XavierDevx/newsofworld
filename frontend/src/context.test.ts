import { describe, expect, it, vi, afterEach } from "vitest";
import { formatEventDate, loadDossier, loadIndex, timeline, type ContextEvent, type Dossier } from "./context";

const words = (text: string) => ({ en: text, es: text });
const event = (id: string): ContextEvent => ({ id, date: "2026-01", line: words(id), status: "reported", evidence: [] });
const dossier: Dossier = {
  id: "x",
  title: words("x"),
  as_of: "2026-12-29",
  draft: false,
  evidence: [],
  events: ["a", "b", "c", "d"].map(event),
  chain: ["a", "b", "c"],
  now: ["d"],
  relations: [],
  positions: [],
  unconfirmed: [],
  concepts: [],
  gaps: [{ after: "b", before: "c", line: words("gap") }],
};

const answer = (body: string, type: string, status = 200) =>
  vi.fn(async () => new Response(body, { status, headers: { "content-type": type } }));

afterEach(() => vi.unstubAllGlobals());

describe("timeline", () => {
  it("orders chain then now and places the gap between its neighbours", () => {
    const shown = timeline(dossier).map((p) => (p.kind === "gap" ? "gap" : `${p.event.id}${p.now ? "*" : ""}`));
    expect(shown).toEqual(["a", "b", "gap", "c", "d*"]);
  });
});

describe("formatEventDate", () => {
  it("never invents a day or a month", () => {
    expect(formatEventDate("2015-05", "es")).toBe("mayo de 2015");
    expect(formatEventDate("2015-05", "en")).toBe("May 2015");
    expect(formatEventDate("2007", "en")).toBe("2007");
    expect(formatEventDate("2026-12-28", "en")).toBe("28 December 2026");
  });
});

describe("loading", () => {
  it("returns null for the page a static host answers with instead of a missing file", async () => {
    vi.stubGlobal("fetch", answer("<!doctype html>", "text/html; charset=utf-8"));
    expect(await loadDossier("nope", new AbortController().signal)).toBeNull();
  });

  it("returns null for a missing file and asks nothing for a bad id", async () => {
    const fetched = answer("", "text/plain", 404);
    vi.stubGlobal("fetch", fetched);
    expect(await loadDossier("nope", new AbortController().signal)).toBeNull();
    expect(await loadDossier("../x", new AbortController().signal)).toBeNull();
    expect(fetched).toHaveBeenCalledTimes(1);
  });

  it("fails on a server error instead of saying the dossier does not exist", async () => {
    vi.stubGlobal("fetch", answer("", "text/plain", 500));
    await expect(loadDossier("x", new AbortController().signal)).rejects.toThrow();
    await expect(loadIndex(new AbortController().signal)).rejects.toThrow();
  });
});
