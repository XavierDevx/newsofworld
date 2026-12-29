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

const regionNames = cached((lang) => new Intl.DisplayNames(lang, { type: "region" }));

const languageNames = cached((lang) => new Intl.DisplayNames(lang, { type: "language" }));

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

/**
 * Whether the page has an earlier page of this app to go back to. React Router numbers its history
 * entries from 0 in `history.state.idx`; entry 0 is where this tab started (a pasted link, a bookmark,
 * a new tab), and going back from it would leave the site or do nothing.
 */
export function canGoBack(historyState: unknown): boolean {
  const idx = (historyState as { idx?: unknown } | null)?.idx;
  return typeof idx === "number" && idx > 0;
}
