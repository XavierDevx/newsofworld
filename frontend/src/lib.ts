import type { Article, Claim, Summary } from "./types";

export type Lang = "en" | "es";

/** The stored choice if valid, otherwise the browser's language, otherwise English. */
export function resolveLanguage(stored: string | null, browser: string | undefined): Lang {
  if (stored === "en" || stored === "es") return stored;
  return browser?.toLowerCase().startsWith("es") ? "es" : "en";
}

/** "2 hours ago" in the interface language; dates in the future are treated as now. */
export function relativeTime(iso: string | null, now: Date, lang: Lang): string {
  if (!iso) return "";
  const seconds = Math.max(0, Math.round((now.getTime() - new Date(iso).getTime()) / 1000));
  const formatter = new Intl.RelativeTimeFormat(lang, { numeric: "auto" });
  if (seconds < 60) return formatter.format(0, "second");
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return formatter.format(-minutes, "minute");
  const hours = Math.round(minutes / 60);
  if (hours < 24) return formatter.format(-hours, "hour");
  return formatter.format(-Math.round(hours / 24), "day");
}

export interface CitedSources {
  /** article id -> marker number, numbered in order of first citation */
  numbers: Map<number, number>;
  cited: Article[];
  other: Article[];
}

/** Number the articles a summary cites (only ids that belong to the story count). */
export function citedSources(summary: Summary | null, articles: Article[]): CitedSources {
  const byId = new Map(articles.map((a) => [a.id, a]));
  const numbers = new Map<number, number>();
  const cited: Article[] = [];
  for (const claim of summary?.claims ?? []) {
    if (!claim.supported) continue;
    for (const id of claim.article_ids) {
      const article = byId.get(id);
      if (article && !numbers.has(id)) {
        numbers.set(id, numbers.size + 1);
        cited.push(article);
      }
    }
  }
  return { numbers, cited, other: articles.filter((a) => !numbers.has(a.id)) };
}

/** The sentence shown under a headline in a list: the first supported claim, if any. */
export function leadClaim(summary: Summary | null): Claim | null {
  return summary?.claims.find((c) => c.supported) ?? null;
}

/** Split reader text into paragraphs for display (text nodes only, never markup). */
export function paragraphs(text: string): string[] {
  return text
    .split(/\n{2,}/)
    .map((p) => p.replace(/\s+/g, " ").trim())
    .filter(Boolean);
}
