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

export const articles = [
  article(1, "Quake hits the coast", wire),
  article(2, "Un sismo sacude la costa", paper),
  article(3, "Coastal towns assess damage", open),
  article(4, "Unrelated coverage", wire),
];

const summary = {
  claims: [
    { text: "A strong quake struck the coast.", article_ids: [2, 1], supported: true, label: null },
    { text: "Several towns reported damage.", article_ids: [3], supported: true, label: null },
    { text: "Casualty figures are unconfirmed.", article_ids: [], supported: false, label: "no source" },
  ],
};

const card = (id: number, withSummary: boolean) => ({
  id,
  title: articles[0].title,
  primary_article: articles[0],
  independent_sources: id === 1 ? 3 : 1,
  article_count: 4,
  first_published_at: "2026-12-09T06:00:00Z",
  last_published_at: new Date(Date.now() - 2 * 3600 * 1000).toISOString(),
  score: 1,
  summary: withSummary ? summary : null,
});

export const detail = { ...card(1, true), articles };

export async function mockApi(page: Page, overrides: Record<string, () => { status: number; body: unknown }> = {}) {
  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname.replace(/^\/api/, "");
    const custom = overrides[path];
    const result = custom
      ? custom()
      : path === "/digest" || path === "/stories"
        ? { status: 200, body: { stories: [card(1, true), card(2, false)], end: true } }
        : path === "/stories/1"
          ? { status: 200, body: detail }
          : path.startsWith("/stories/")
            ? { status: 404, body: { detail: "story not found" } }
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
