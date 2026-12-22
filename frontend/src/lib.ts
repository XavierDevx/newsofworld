import type { Article, Claim, CoverageMark, SourceProfile, Summary } from "./types";

export type Lang = "en" | "es";

/** Intl formatters are costly to build and a list builds the same ones for every row: one per language. */
function cached<T>(make: (lang: string) => T): (lang: string) => T {
  const made = new Map<string, T>();
  return (lang) => {
    let value = made.get(lang);
    if (value === undefined) {
      value = make(lang);
      made.set(lang, value);
    }
    return value;
  };
}

const relativeFormat = cached((lang) => new Intl.RelativeTimeFormat(lang, { numeric: "auto" }));
const listFormat = cached((lang) => new Intl.ListFormat(lang, { style: "long", type: "conjunction" }));
const regionNames = cached((lang) => new Intl.DisplayNames(lang, { type: "region" }));
const languageNames = cached((lang) => new Intl.DisplayNames(lang, { type: "language" }));

/** The language the reader wants the summaries in: the stored choice, else the interface language
 *  (Task 16). Once chosen it no longer follows the interface language. */
export function resolveSummaryLanguage(stored: string | null, interfaceLang: Lang): Lang {
  return stored === "en" || stored === "es" ? stored : interfaceLang;
}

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
  const formatter = relativeFormat(lang);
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

/** The views of the Digest (Task 15): `today` is the default and has no `v` in the address. */
export const VIEWS = ["today", "latest", "week"] as const;
export type View = (typeof VIEWS)[number];

/** The view named by `?v=`; anything unknown is the default. */
export function parseView(value: string | null): View {
  return (VIEWS as readonly string[]).includes(value ?? "") ? (value as View) : "today";
}

/** "La Tercera, BBC, ADN, and 4 more" in the interface language; `more` is already translated
 *  ("{n} more"). One outlet is just its name; nothing when the API did not send any. */
export function outletsLine(
  outlets: { name: string }[] | undefined,
  count: number | undefined,
  more: (n: number) => string,
  lang: string,
): string {
  if (!outlets || outlets.length === 0) return "";
  const names = outlets.map((o) => o.name);
  const rest = (count ?? outlets.length) - outlets.length;
  if (rest > 0) names.push(more(rest));
  return listFormat(lang).format(names);
}

/** One country by name ("Chile"), several as a count ("4 countries"), none as nothing. */
export function countriesLabel(
  countries: string[] | undefined,
  many: (n: number) => string,
  lang: string,
): string {
  if (!countries || countries.length === 0) return "";
  if (countries.length > 1) return many(countries.length);
  return countryName(countries[0], lang); // not a valid region code: shown as it came
}

export interface SourcesSummary {
  outlets: number;
  /** ISO codes with their number of outlets, most first (ties by code) */
  countries: { code: string; count: number }[];
  languages: number;
}

/** What the Home says about the registry, counted from `/sources` and never typed in. */
export function summarizeSources(
  sources: { country: string | null; language: string | null; outlet?: string | null }[],
): SourcesSummary {
  const perCountry = new Map<string, number>();
  const languages = new Set<string>();
  // a feed with an `outlet` is a section of another feed's outlet: it is not one more outlet
  const outlets = sources.filter((s) => !s.outlet);
  for (const s of outlets) {
    // "INT" is international, not a country (the API leaves it out of the stories' countries too)
    if (s.country && s.country !== "INT") perCountry.set(s.country, (perCountry.get(s.country) ?? 0) + 1);
    if (s.language) languages.add(s.language);
  }
  const countries = [...perCountry].map(([code, count]) => ({ code, count })).sort((a, b) => b.count - a.count || a.code.localeCompare(b.code));
  return { outlets: outlets.length, countries, languages: languages.size };
}

/** A country's name in the interface language; the code itself when it is not a region code. */
export function countryName(code: string, lang: string): string {
  // the registry's mark for an outlet with no country of its own
  if (code === "INT") return lang === "es" ? "Internacional" : "International";
  try {
    return regionNames(lang).of(code) ?? code;
  } catch {
    return code;
  }
}

/** A language's name in the interface language ("Spanish", "español"); the code itself when it is not a language code. */
export function languageName(code: string, lang: string): string {
  try {
    return languageNames(lang).of(code) ?? code;
  } catch {
    return code;
  }
}

/** Marks closer than this (percent of the bar, about one dot) are drawn as one dot. */
const MARK_GAP = 4;

/** The marks of a row's mini bar with the ones that would overlap merged: a merged dot sits at the mean
 *  of its marks and is hollow only when every mark in it is a wire copy. */
export function mergeCloseMarks(marks: CoverageMark[] | null | undefined): CoverageMark[] {
  const sorted = [...(marks ?? [])].sort((a, b) => a.at - b.at);
  const groups: CoverageMark[][] = [];
  for (const mark of sorted) {
    const group = groups[groups.length - 1];
    if (group && mark.at - group[0].at < MARK_GAP) group.push(mark);
    else groups.push([mark]);
  }
  return groups.map((g) => ({ at: g.reduce((sum, m) => sum + m.at, 0) / g.length, wire: g.every((m) => m.wire) }));
}

/** A claim's text cut before its last word, so the word and the markers after it can be kept on one line.
 *  A word too long to pin (a URL, a long compound) is left in the head: it may wrap like any other. */
export function splitClaimTail(text: string): [head: string, tail: string] {
  const match = /(\S+)(\s*)$/.exec(text);
  if (!match || match[1].length > 24) return [text, ""];
  return [text.slice(0, match.index), match[0]];
}

export interface StoryFactsText {
  outlets: (n: number) => string;
  /** "10 outlets in 5 countries (Chile, …)" */
  outletsIn: (outlets: string, place: string) => string;
  countries: (n: number) => string;
  firstReported: (moment: string) => string;
  /** "8 distinct sources: repeated texts count once" */
  republished: (distinct: string) => string;
  /** "2 outlets used a wire" */
  wire: (n: number) => string;
  distinct: (n: number) => string;
}

/**
 * What a story's header says beyond its title: how many outlets, from which countries, when the first
 * one reported, and, only when the numbers differ, why there are fewer distinct sources than outlets.
 * Everything comes from the API's own counts; a part the API did not send is left out.
 */
export function storyFacts(
  story: {
    outlet_count?: number;
    wire_outlet_count?: number;
    independent_sources: number;
    countries?: string[];
    first_published_at: string | null;
  },
  text: StoryFactsText,
  lang: string,
  moment: (ms: number, lang: string) => string = formatMoment,
): string {
  const countries = story.countries ?? [];
  const names = countries.map((code) => countryName(code, lang));
  const place =
    countries.length === 0
      ? ""
      : countries.length === 1
        ? names[0]
        : `${text.countries(countries.length)} (${listFormat(lang).format(names)})`;
  const ms = story.first_published_at ? Date.parse(story.first_published_at) : Number.NaN;
  const first = Number.isFinite(ms) ? text.firstReported(moment(ms, lang)) : "";
  const outlets = story.outlet_count ? text.outlets(story.outlet_count) : "";
  const where = place ? (outlets ? text.outletsIn(outlets, place) : place) : outlets;
  const sentences: string[] = [];
  const reach = [where, first].filter(Boolean).join(", ");
  if (reach) sentences.push(`${reach}.`);
  // The wire count is the API's; it is never derived from the two numbers. Without one, fewer distinct
  // sources than outlets is explained by what is known: repeated texts count once.
  const fewer = (story.outlet_count ?? 0) > story.independent_sources;
  const distinct = text.distinct(story.independent_sources);
  const wired = story.wire_outlet_count ?? 0;
  if (wired > 0) sentences.push(`${fewer ? `${distinct}: ` : ""}${text.wire(wired)}.`);
  else if (fewer) sentences.push(`${text.republished(distinct)}.`);
  return sentences.join(" ");
}

export interface CoverageDot {
  id: number;
  /** 0 to 100 along the shared time axis */
  at: number;
  /** the article is credited to a wire agency: a republished wire, not the outlet's own text */
  wire: boolean;
}

export interface CoverageRow {
  source: SourceProfile;
  /** ms after the story's first report */
  offsetMs: number;
  dots: CoverageDot[];
  /** only section feeds reported it here: `source.name` is a section's, not the outlet's */
  unnamed: boolean;
}

export interface Coverage {
  rows: CoverageRow[];
  startMs: number;
  endMs: number;
  /** outlets beyond the cap, not drawn */
  hidden: number;
  hasWire: boolean;
}

export const COVERAGE_ROWS = 10;

/**
 * How a story's coverage spread: the dated articles grouped by outlet on one time axis (DESIGN.md
 * 5.12). Undated articles are left out. Null when there is nothing to show: fewer than two outlets
 * with a dated article, or every article at the same instant.
 */
export function coverageOf(articles: Article[]): Coverage | null {
  const dated = articles
    .map((a) => ({ a, ms: a.published_at ? Date.parse(a.published_at) : Number.NaN }))
    .filter((x) => Number.isFinite(x.ms))
    .sort((x, y) => x.ms - y.ms || x.a.id - y.a.id);
  // a section feed belongs to its outlet, as in the header's count (the API's `outlet`)
  const keyOf = (a: Article) => a.source.outlet ?? a.source.id;
  const outlets = new Set(dated.map((x) => keyOf(x.a)));
  if (outlets.size < 2) return null;
  const startMs = dated[0].ms;
  const endMs = dated[dated.length - 1].ms;
  if (endMs === startMs) return null;
  const rows = new Map<string, CoverageRow>();
  for (const { a, ms } of dated) {
    const key = keyOf(a);
    const row = rows.get(key) ?? { source: { ...a.source, id: key }, offsetMs: ms - startMs, dots: [], unnamed: true };
    if (a.source.id === key) {
      row.source = a.source; // the main feed, so its name
      row.unnamed = false;
    }
    row.dots.push({ id: a.id, at: ((ms - startMs) / (endMs - startMs)) * 100, wire: Boolean(a.agency) });
    rows.set(key, row);
  }
  const all = [...rows.values()]; // insertion order = order of first article
  const shown = all.slice(0, COVERAGE_ROWS);
  return {
    rows: shown,
    startMs,
    endMs,
    hidden: all.length - shown.length,
    hasWire: shown.some((r) => r.dots.some((d) => d.wire)),
  };
}

/** "35 min", "2 h", "2 h 10 min", "3 d": a span of time, the same in English and Spanish. */
export function formatSpan(ms: number): string {
  const minutes = Math.max(0, Math.round(ms / 60000));
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return minutes % 60 === 0 ? `${hours} h` : `${hours} h ${minutes % 60} min`;
  return `${Math.round(hours / 24)} d`;
}

/** A moment as "9 Dec, 13:34" in the interface language. */
export function formatMoment(ms: number, lang: string): string {
  return new Intl.DateTimeFormat(lang, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(ms));
}

/**
 * Whether the page has an earlier page of this app to go back to. React Router numbers its history
 * entries from 0 in `history.state.idx`; entry 0 is where this tab started (a pasted link, a bookmark,
 * a new tab), and going back from it would leave the site or do nothing.
 */
export function canGoBack(historyState: unknown): boolean {
  const idx = (historyState as { idx?: unknown } | null)?.idx;
  return typeof idx === "number" && idx > 0;
}

/** A snapshot older than this is worth saying: 7 quiet hours, the 90-minute cadence and slack. */
export const STALE_AFTER_H = 9;

/** The whole hours since the snapshot was published when it is older than that; else null. A missing
 *  or unreadable stamp (a live API sends none) is null too. */
export function staleHours(published: string | null | undefined, now: number): number | null {
  if (!published) return null;
  const age = now - Date.parse(published);
  return age > STALE_AFTER_H * 3_600_000 ? Math.floor(age / 3_600_000) : null; // NaN compares false
}
