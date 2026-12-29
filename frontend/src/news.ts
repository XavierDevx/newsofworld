// The news list: static JSON written by `python -m now.newsfeed`. No API.
import { loadDossier, loadIndex, readJson, type Dossier } from "./context";

export const CATEGORIES = [
  "chile",
  "mundo",
  "tecnologia",
  "salud",
  "deporte",
  "cine-tv",
  "videojuegos",
  "economia",
] as const;
export type Category = (typeof CATEGORIES)[number];
/** What the address bar asks for: everything, the dossiers, or one category. */
export type Filter = "all" | "eventos" | Category;

export interface NewsItem {
  url: string;
  title: string;
  source: string;
  language: string;
  category: Category;
  published: string;
  extract: string;
}
export interface NewsStatus {
  at: string;
  feeds: number;
  failed: string[];
}
export interface SourceProfile {
  id: string;
  name: string;
  country: string;
  language: string;
  type: string;
  quality: string;
  category: Category | null;
  ownership: string;
  editorial_line: string;
  provenance: string;
  site: string;
}

export function parseFilter(value: string | null): Filter {
  return value === "eventos" || (CATEGORIES as readonly string[]).includes(value ?? "")
    ? (value as Filter)
    : "all";
}

/** A missing file is a failure here: the job writes every one of them. */
async function required<T>(path: string, signal: AbortSignal): Promise<T> {
  const found = await readJson<T>(path, signal);
  if (found === null) throw new Error(`${path} is missing`);
  return found;
}

/** An item leaves after seven days even when the job that drops it has stopped. */
const KEEP_MS = 7 * 24 * 3_600_000;
export const loadNews = async (name: "latest" | Category, signal: AbortSignal) =>
  (await required<NewsItem[]>(`/news/${name}.json`, signal)).filter((i) => Date.now() - Date.parse(i.published) < KEEP_MS);
export const loadStatus = (signal: AbortSignal) => required<NewsStatus>("/news/status.json", signal);
export const loadSources = (signal: AbortSignal) => required<SourceProfile[]>("/sources.json", signal);

const fold = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** Every word of the query is somewhere in the text, whatever the case or the accents. */
export function matches(text: string, query: string): boolean {
  const words = fold(query).split(/\s+/).filter(Boolean);
  const folded = fold(text);
  return words.length > 0 && words.every((word) => folded.includes(word));
}

export function search(query: string, items: NewsItem[], names: Map<string, string>, dossiers: Dossier[]) {
  return {
    news: items.filter((i) => matches(`${i.title} ${i.extract} ${names.get(i.source) ?? i.source}`, query)),
    events: dossiers.filter((d) => matches(`${d.title.es} ${d.title.en}`, query)),
    facts: dossiers.flatMap((dossier) =>
      dossier.events.filter((e) => matches(`${e.line.es} ${e.line.en}`, query)).map((event) => ({ dossier, event })),
    ),
  };
}

export interface Everything {
  items: NewsItem[];
  names: Map<string, string>;
  dossiers: Dossier[];
  /** What could not be loaded, and so was not searched. */
  failed: (Category | "eventos" | "sources")[];
}

async function loadEverything(): Promise<Everything> {
  const { signal } = new AbortController(); // shared by the box and the results: nobody cancels it
  const failed: Everything["failed"] = [];
  const files = await Promise.all(
    CATEGORIES.map((c) => loadNews(c, signal).catch(() => (failed.push(c), [] as NewsItem[]))),
  );
  const names = await loadSources(signal).then(
    (all) => new Map(all.map((s) => [s.id, s.name])),
    () => (failed.push("sources"), new Map<string, string>()),
  );
  // each dossier on its own: one that cannot be loaded does not take the others out of the search
  const lost = () => (failed.push("eventos"), null);
  const index = await loadIndex(signal).catch(() => (lost(), []));
  const loaded = await Promise.all(index.map((d) => loadDossier(d.id, signal).then((x) => x ?? lost(), lost)));
  const dossiers = loaded.filter((d) => d !== null);
  const items = files.flat().sort((a, b) => b.published.localeCompare(a.published));
  const order = [...CATEGORIES, "eventos", "sources"] as const;
  return { items, names, dossiers, failed: order.filter((name) => failed.includes(name)) };
}

const FRESH_MS = 5 * 60_000;
let held: { at: number; all: Promise<Everything> } | null = null;

/** Every category file, fetched when the search box is first used and held for a few minutes. */
export function everything(): Promise<Everything> {
  if (!held || Date.now() - held.at > FRESH_MS) {
    const mine = (held = { at: Date.now(), all: loadEverything() });
    // something missing is asked for again next time
    mine.all.then((got) => {
      if (got.failed.length && held === mine) held = null;
    });
  }
  return held.all;
}
