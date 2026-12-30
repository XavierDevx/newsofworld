import type { Page } from "@playwright/test";

// Invented data: no real outlet or article is described here.
const CATEGORIES = ["chile", "mundo", "tecnologia", "salud", "deporte", "cine-tv", "videojuegos", "economia"];
const hoursAgo = (n: number) => new Date(Date.now() - n * 3_600_000).toISOString();

export const row = (n: number, category = "mundo", language = "en") => ({
  url: `https://outlet.example/${category}/${n}`,
  title: `Headline ${category} ${n}`,
  source: "harbour-post",
  language,
  category,
  published: hoursAgo(n),
  extract: `Excerpt of ${category} ${n}`,
});

export const sources = [
  {
    id: "harbour-post",
    name: "The Harbour Post",
    country: "CL",
    language: "en",
    type: "private",
    quality: "medium",
    category: "mundo",
    ownership: "A family",
    editorial_line: "General.",
    provenance: "test",
    site: "https://outlet.example",
  },
];

type Rows = ReturnType<typeof row>[];

/** Serves the news files. A name in `broken` answers 500; an unknown file gets the app, like a static host. */
export async function mockNews(
  page: Page,
  { rows, broken = [], failed = [] }: { rows?: Rows; broken?: string[]; failed?: string[] } = {},
): Promise<void> {
  const all = rows ?? [
    ...Array.from({ length: 24 }, (_, n) => row(n + 1, n % 2 ? "mundo" : "chile")),
    row(30, "chile", "es"),
  ];
  await page.route("**/news/*.json", async (route) => {
    const name = new URL(route.request().url()).pathname.split("/").pop()!.replace(".json", "");
    if (broken.includes(name)) return route.fulfill({ status: 500, body: "" });
    if (name === "status") return route.fulfill({ json: { at: hoursAgo(1), feeds: 3, failed } });
    if (name === "latest") return route.fulfill({ json: all });
    if (CATEGORIES.includes(name)) return route.fulfill({ json: all.filter((r) => r.category === name) });
    return route.fulfill({ contentType: "text/html", body: "<!doctype html><title>NOW</title>" });
  });
  await page.route("**/sources.json", (route) => route.fulfill({ json: sources }));
}
