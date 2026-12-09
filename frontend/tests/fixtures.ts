import type { Page } from "@playwright/test";

// Synthetic data only: no real article text is ever stored in this repository.
const profile = (id: string, name: string, over: Record<string, unknown> = {}) => ({
  id,
  name,
  country: "GB",
  language: "en",
  type: "agency",
  ownership: "Fixture ownership",
  editorial_line: "Fixture editorial line",
  quality: "high",
  provenance: "Fixture provenance",
  access_policy: "link_only",
  profile_available: true,
  ...over,
});

const article = (id: number, title: string, source: ReturnType<typeof profile>) => ({
  id,
  title,
  url: `https://news.example/${id}`,
  extract: `Extract of article ${id}.`,
  published_at: "2026-12-09T08:00:00Z",
  agency: null,
  source,
});

export const wire = profile("wire", "Wire One");
export const paper = profile("paper", "Paper Two", { language: "es", type: "private" });
export const open = profile("open", "Open Three", { access_policy: "reader_transient" });

// Different times so the coverage timeline has something to draw; article 3 is credited to an agency.
const at = (a: ReturnType<typeof article>, published_at: string, agency: string | null = null) => ({ ...a, published_at, agency });

export const articles = [
  at(article(1, "Quake hits the coast", wire), "2026-12-09T06:00:00Z"),
  at(article(2, "Un sismo sacude la costa", paper), "2026-12-09T06:35:00Z"),
  at(article(3, "Coastal towns assess damage", open), "2026-12-09T08:10:00Z", "Reuters"),
  at(article(4, "Unrelated coverage", wire), "2026-12-09T07:00:00Z"),
];

const summary = {
  lang: "en",
  claims: [
    { text: "A strong quake struck the coast.", article_ids: [2, 1], supported: true, label: null },
    { text: "Several towns reported damage.", article_ids: [3], supported: true, label: null },
    { text: "Casualty figures are unconfirmed.", article_ids: [], supported: false, label: "no source" },
  ],
};

export const card = (id: number, withSummary: boolean) => ({
  id,
  topic: id === 1 ? "business" : null,
  title: articles[0].title,
  primary_article: articles[0],
  independent_sources: id === 1 ? 3 : 1,
  // Task 15: who covers it. Story 1 has five outlets from three countries and a coverage bar,
  // the others one outlet from one country and nothing to draw.
  outlets: id === 1 ? [wire, paper, open].map(({ id, name }) => ({ id, name })) : [{ id: "paper", name: "Paper Two" }],
  outlet_count: id === 1 ? 5 : 1,
  countries: id === 1 ? ["GB", "ES", "CL"] : ["CL"],
  coverage:
    id === 1
      ? [
          { at: 0, wire: false },
          { at: 33.3, wire: false },
          { at: 100, wire: true },
        ]
      : null,
  article_count: 4,
  first_published_at: "2026-12-09T06:00:00Z",
  last_published_at: new Date(Date.now() - 2 * 3600 * 1000).toISOString(),
  score: 1,
  summary: withSummary ? summary : null,
});

export const detail = { ...card(1, true), articles };

// The same summary in Spanish (Task 16): the same ids, the same verdicts, other words.
export const detailEs = {
  ...detail,
  summary: {
    lang: "es",
    claims: [
      { text: "Un fuerte sismo golpeó la costa.", article_ids: [2, 1], supported: true, label: null },
      { text: "Varias localidades informaron daños.", article_ids: [3], supported: true, label: null },
      { text: "Las cifras de víctimas no están confirmadas.", article_ids: [], supported: false, label: "no source" },
    ],
  },
};

// Claims the backend should never send but a stale cached summary could: the UI must still be honest.
const hostile = article(7, "Hostile link", profile("odd", "Odd Source"));
hostile.url = "javascript:alert(1)";
export const staleDetail = {
  ...card(5, false),
  summary: {
    claims: [
      { text: "Cites an article that left the story.", article_ids: [99], supported: true, label: null },
      { text: "Supported but cites nothing.", article_ids: [], supported: true, label: null },
      { text: "Cites the same article twice.", article_ids: [1, 1], supported: true, label: null },
      { text: "Cites an unlinkable article.", article_ids: [7], supported: true, label: null },
    ],
  },
  articles: [articles[0], hostile],
};

const LONG = "Unbrokenstring".repeat(30);
export const longDetail = {
  ...card(6, false),
  title: LONG,
  summary: { claims: [{ text: LONG, article_ids: [1], supported: true, label: null }] },
  articles: [{ ...articles[0], title: LONG, url: `https://news.example/${LONG}` }],
};

export async function mockApi(page: Page, overrides: Record<string, (url: URL) => { status: number; body: unknown }> = {}) {
  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname.replace(/^\/api/, "");
    const custom = overrides[path];
    const result = custom
      ? custom(url)
      : path === "/digest" || path === "/stories"
        ? { status: 200, body: { stories: [card(1, true), card(2, false)], end: true } }
        : path === "/stories/1"
          ? { status: 200, body: url.searchParams.get("lang") === "es" ? detailEs : detail }
          : path === "/stories/5"
            ? { status: 200, body: staleDetail }
            : path === "/stories/6"
              ? { status: 200, body: longDetail }
              : path.startsWith("/stories/")
                ? /^\/stories\/\d+$/.test(path)
                  ? { status: 404, body: { detail: "story not found" } }
                  : { status: 422, body: { detail: [{ msg: "not an integer" }] } }
            : path === "/sources"
              ? {
                  status: 200,
                  body: {
                    sources: [
                      wire,
                      paper,
                      open,
                      { id: "opml-x", name: "Imported", country: null, language: null, type: null, access_policy: "link_only", profile_available: false },
                    ],
                    total: 4,
                  },
                }
              : path === "/read"
                ? { status: 200, body: { url: url.searchParams.get("url"), title: "Open article", text: "First paragraph.\n\nSecond <b>paragraph</b>.", article_id: 3 } }
                : { status: 404, body: { detail: "unknown" } };
    await route.fulfill({ status: result.status, contentType: "application/json", body: JSON.stringify(result.body) });
  });
}
