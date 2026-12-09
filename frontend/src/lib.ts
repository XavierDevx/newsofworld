import type { Article, Claim, Summary } from "./types";

/** Language of the generated summaries. They are English for now; the summaries task changes this. */
export const SUMMARY_LANG = "en";

export type Lang = "en" | "es";

/** The stored choice if valid, otherwise the browser's language, otherwise English. */
export function resolveLanguage(stored: string | null, browser: string | undefined): Lang {
  if (stored === "en" || stored === "es") return stored;
  return browser?.toLowerCase().startsWith("es") ? "es" : "en";
}

/** "2 hours ago" in the interface language; dates in the future are treated as now. */
export function relativeTime(iso: string | null, now: Date, lang: Lang): string {
  if (!iso) return "";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const seconds = Math.max(0, Math.round((now.getTime() - then) / 1000));
  const formatter = new Intl.RelativeTimeFormat(lang, { numeric: "auto" });
  if (seconds < 60) return formatter.format(0, "second");
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return formatter.format(-minutes, "minute");
  const hours = Math.round(minutes / 60);
  if (hours < 24) return formatter.format(-hours, "hour");
  return formatter.format(-Math.round(hours / 24), "day");
}

/** An http(s) URL as a string, or null. Anything else (javascript:, data:, garbage) is never linked. */
export function safeHttpUrl(value: unknown): string | null {
  if (typeof value !== "string") return null;
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

/** decodeURIComponent that returns the input instead of throwing on a malformed escape. */
export function safeDecode(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

/** localStorage can throw (blocked site data, private mode, full quota): the app must still work. */
export function readStored(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function writeStored(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    /* the choice then lasts for this session only */
  }
}

/**
 * The articles a claim really cites: supported claims only, each id resolved against the story's
 * own articles (unknown ids dropped, repeats counted once, unlinkable URLs dropped).
 * An empty result means the claim must be shown as "no source", whatever `supported` says.
 */
export function claimSources(claim: Claim, articles: Article[]): Article[] {
  if (!claim.supported) return [];
  const byId = new Map(articles.map((a) => [a.id, a]));
  const seen = new Set<number>();
  const found: Article[] = [];
  for (const id of claim.article_ids) {
    const article = byId.get(id);
    if (article && !seen.has(id) && safeHttpUrl(article.url)) {
      seen.add(id);
      found.push(article);
    }
  }
  return found;
}

export interface CitedSources {
  /** article id -> marker number, numbered in order of first citation */
  numbers: Map<number, number>;
  cited: Article[];
  other: Article[];
}

/** Number the articles the summary cites, in order of first citation. */
export function citedSources(summary: Summary | null, articles: Article[]): CitedSources {
  const numbers = new Map<number, number>();
  const cited: Article[] = [];
  for (const claim of summary?.claims ?? []) {
    for (const article of claimSources(claim, articles)) {
      if (!numbers.has(article.id)) {
        numbers.set(article.id, numbers.size + 1);
        cited.push(article);
      }
    }
  }
  return { numbers, cited, other: articles.filter((a) => !numbers.has(a.id)) };
}

/** Split reader text into paragraphs for display (text nodes only, never markup). */
export function paragraphs(text: string): string[] {
  return text
    .split(/\n{2,}/)
    .map((p) => p.replace(/\s+/g, " ").trim())
    .filter(Boolean);
}

/** The sections of the Digest and Stories pages (Task 13). `world` is everything and the default. */
export const SECTIONS = ["world", "chile", "business", "tech", "health", "screen", "sport"] as const;
export type Section = (typeof SECTIONS)[number];

/** The section named by `?s=`; anything unknown (an old link, a typo) is the default. */
export function parseSection(value: string | null): Section {
  return (SECTIONS as readonly string[]).includes(value ?? "") ? (value as Section) : "world";
}
