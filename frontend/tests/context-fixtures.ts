import type { Page } from "@playwright/test";

// Invented data: no real event or article is described here.
const words = (es: string, en = es) => ({ es, en });
const evidence = (id: string, title: string | null) => ({
  id,
  url: `https://news.example/${id}`,
  publisher: `Outlet ${id}`,
  title,
  checked: "search_summary",
});
const event = (id: string, date: string, cites: string[]) => ({
  id,
  date,
  line: words(`Hecho ${id}`, `Fact ${id}`),
  status: "reported",
  evidence: cites,
});

export const dossier = {
  id: "harbour",
  title: words("Cierre del puerto", "The harbour closes"),
  as_of: "2026-12-29",
  draft: true,
  licence: "Test licence 1.0" as string | null,
  evidence: [evidence("E1", "A first headline"), evidence("E2", null), evidence("E3", "The current headline")],
  events: [event("old", "2015-05", ["E1"]), event("mid", "2026-01-03", ["E2"]), event("today", "2026-12-28", ["E3"])],
  now: ["today"],
  chain: ["old", "mid"],
  relations: [
    { source: "old", target: "today", kind: "precedent", basis: "inferred", line: words("venía de antes", "it came from before"), evidence: [] },
    { source: "mid", target: "today", kind: "cause", basis: "stated", line: words("lo provocó", "it caused it"), evidence: ["E2"] },
  ],
  positions: [
    { actor: words("Gobierno lejano", "Far government"), local: false, line: words("se opone", "objects"), evidence: ["E3"] },
    { actor: words("Gobierno local", "Local government"), local: true, line: words("observa", "watches"), evidence: ["E3"] },
  ],
  unconfirmed: [words("Cuántos barcos había", "How many ships there were")],
  concepts: [] as unknown[],
  gaps: [{ after: "old", before: "mid", line: words("Nada reunido entre ambos", "Nothing gathered in between") }],
};

/** Serves the exported files. A dossier that is not listed gets what a static host sends: the app, 200. */
export async function mockContext(page: Page, dossiers: (typeof dossier)[] = [dossier]): Promise<void> {
  await page.route("**/context/*.json", async (route) => {
    const name = new URL(route.request().url()).pathname.split("/").pop()!.replace(".json", "");
    if (name === "index") {
      return route.fulfill({ json: dossiers.map(({ id, title, as_of, draft }) => ({ id, title, as_of, draft })) });
    }
    const found = dossiers.find((d) => d.id === name);
    if (found) return route.fulfill({ json: found });
    return route.fulfill({ contentType: "text/html", body: "<!doctype html><title>NOW</title>" });
  });
}
