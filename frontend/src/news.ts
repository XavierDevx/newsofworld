// The news list: static JSON written by `python -m now.newsfeed`. No API.
import { readJson } from "./context";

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

export const loadNews = (name: "latest" | Category, signal: AbortSignal) =>
  required<NewsItem[]>(`/news/${name}.json`, signal);
export const loadStatus = (signal: AbortSignal) => required<NewsStatus>("/news/status.json", signal);
export const loadSources = (signal: AbortSignal) => required<SourceProfile[]>("/sources.json", signal);
