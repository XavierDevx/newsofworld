import { describe, expect, it, vi, afterEach } from "vitest";
import {
  CENTRE,
  CONCEPT_BOX,
  formatEventDate,
  graphLayout,
  loadDossier,
  loadIndex,
  OTHER_BOX,
  timeline,
  type ContextEvent,
  type Dossier,
} from "./context";

const words = (text: string) => ({ en: text, es: text });
const event = (id: string): ContextEvent => ({ id, date: "2026-01", line: words(id), status: "reported", evidence: [] });
const dossier: Dossier = {
  id: "x",
  title: words("x"),
  as_of: "2026-12-29",
  draft: false,
  licence: null,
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

describe("graphLayout", () => {
  const concept = (n: number) => ({
    id: `Q${n}`,
    name: words("n"),
    why: words("w"),
    evidence: [],
    other: words("o"),
    also_in: [],
  });

  it("keeps every box inside the drawing and apart, for 1 to 8 concepts", () => {
    for (let n = 1; n <= 8; n++) {
      const placed = graphLayout(Array.from({ length: n }, (_, i) => concept(i + 1)));
      const boxes = [
        CENTRE,
        ...placed.flatMap((p) => [
          { ...p.concept, ...CONCEPT_BOX },
          { ...p.other!, ...OTHER_BOX },
        ]),
      ];
      for (const [i, a] of boxes.entries()) {
        expect(a.x >= 0 && a.y >= 0 && a.x + a.width <= 720 && a.y + a.height <= 500).toBe(true);
        for (const b of boxes.slice(i + 1)) {
          const apart = a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y;
          expect(apart).toBe(true);
        }
      }
    }
  });

  it("has no second box for a concept that leads nowhere", () => {
    expect(graphLayout([{ ...concept(1), other: null }])[0]!.other).toBeNull();
  });
});
