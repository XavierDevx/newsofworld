import type { Lang, Section, View } from "./lib";
import type { ReaderPage, SourceList, StoryDetail, StoryList } from "./types";

// No /api prefix on the server: the dev server and the production proxy add and strip it.
const BASE: string = import.meta.env.VITE_API_BASE ?? "/api";

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: unknown,
  ) {
    super(`HTTP ${status}`);
  }
}

/** The API answered 200 with something the screens cannot render (version skew, a proxy error page). */
export class ShapeError extends Error {}

/** No answer within the limit: the browser would otherwise wait for minutes. */
export class TimeoutError extends Error {}

export const TIMEOUT_MS = 15_000;
/** The reader fetches the publisher's page before it answers. */
const READ_TIMEOUT_MS = 30_000;

/** The API's own 404 bodies for a story; any other 404 (a removed host, a proxy) says nothing about it. */
const GONE = ["story not found", "story has no articles"];

/** 404 from the API itself: there is no such story; 422: its id is not even a number. Neither can succeed on retry. */
export function isGone(error: Error): boolean {
  if (!(error instanceof ApiError)) return false;
  return error.status === 422 || (error.status === 404 && GONE.includes(error.detail as string));
}

/** Why a load failed, as far as the visitor can act on it: their connection, our service, or anything else. */
export function failureOf(error: Error, online: boolean): "offline" | "down" | "other" {
  if (!online) return "offline";
  if (error instanceof ApiError) return error.status >= 500 || error.status === 404 ? "down" : "other";
  // fetch rejects with a TypeError when there is no answer at all
  return error instanceof TimeoutError || error instanceof TypeError ? "down" : "other";
}

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);

function check(ok: boolean, what: string): asserts ok {
  if (!ok) throw new ShapeError(`unexpected response: ${what}`);
}

function checkArticle(a: unknown): void {
  check(isObj(a) && typeof a.id === "number" && typeof a.title === "string" && typeof a.url === "string", "article");
  const source = (a as Obj).source;
  check(isObj(source) && typeof source.id === "string" && typeof source.name === "string", "article source");
}

function checkCard(c: unknown): void {
  check(isObj(c) && typeof c.id === "number" && typeof c.title === "string", "story");
  checkArticle(c.primary_article);
  check(typeof c.independent_sources === "number", "independent_sources");
  // Task 15 fields: absent on an older API, but never malformed
  check(c.outlets === undefined || (Array.isArray(c.outlets) && c.outlets.every((o) => isObj(o) && typeof o.name === "string")), "outlets");
  check(c.outlet_count === undefined || typeof c.outlet_count === "number", "outlet_count");
  check(c.wire_outlet_count === undefined || typeof c.wire_outlet_count === "number", "wire_outlet_count");
  check(c.countries === undefined || (Array.isArray(c.countries) && c.countries.every((x) => typeof x === "string")), "countries");
  check(
    c.coverage === undefined ||
      c.coverage === null ||
      (Array.isArray(c.coverage) && c.coverage.every((m) => isObj(m) && typeof m.at === "number" && typeof m.wire === "boolean")),
    "coverage",
  );
  const summary = c.summary;
  if (summary !== null && summary !== undefined) {
    check(isObj(summary) && Array.isArray(summary.claims), "summary");
    for (const claim of summary.claims as unknown[]) {
      check(
        isObj(claim) &&
          typeof claim.text === "string" &&
          typeof claim.supported === "boolean" &&
          Array.isArray(claim.article_ids) &&
          claim.article_ids.every((id) => typeof id === "number"),
        "claim",
      );
    }
  }
}

const checkList = (v: unknown): void => {
  check(isObj(v) && Array.isArray(v.stories), "stories");
  (v.stories as unknown[]).forEach(checkCard);
};

const checkStory = (v: unknown): void => {
  checkCard(v);
  const articles = (v as Obj).articles;
  check(Array.isArray(articles), "articles");
  (articles as unknown[]).forEach(checkArticle);
};

const checkSources = (v: unknown): void => {
  check(isObj(v) && Array.isArray(v.sources) && typeof v.total === "number", "sources");
  for (const s of v.sources as unknown[]) {
    check(isObj(s) && typeof s.id === "string" && typeof s.name === "string", "source");
  }
};

const checkRead = (v: unknown): void => {
  check(isObj(v) && typeof v.text === "string" && (v.title === null || typeof v.title === "string"), "reader page");
};

async function getJson<T>(
  path: string,
  signal?: AbortSignal,
  validate?: (value: unknown) => void,
  annotate?: (body: T, headers: Headers) => void,
  limit: number = TIMEOUT_MS,
): Promise<T> {
  // one controller for both ways out: the page was left, or the answer (body included) took too long
  const controller = new AbortController();
  let late = false;
  const leave = () => controller.abort();
  signal?.addEventListener("abort", leave);
  if (signal?.aborted) leave();
  const timer = setTimeout(() => {
    late = true;
    controller.abort();
  }, limit);
  try {
    return await request(path, controller.signal, validate, annotate);
  } catch (error) {
    throw late ? new TimeoutError("timed out") : error;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", leave);
  }
}

async function request<T>(
  path: string,
  signal: AbortSignal,
  validate?: (value: unknown) => void,
  annotate?: (body: T, headers: Headers) => void,
): Promise<T> {
  const response = await fetch(`${BASE}${path}`, { signal, headers: { accept: "application/json" } });
  if (!response.ok) {
    let detail: unknown = null;
    try {
      detail = (await response.json())?.detail ?? null;
    } catch {
      /* the body is not JSON: the status is enough */
    }
    throw new ApiError(response.status, detail);
  }
  const body: unknown = await response.json();
  validate?.(body);
  annotate?.(body as T, response.headers);
  return body as T;
}

const SOURCES_PAGE = 500;

/** The address of a list: `world` and `trend` are the API's defaults and stay out of the query. */
function listPath(view: View, section: Section): string {
  const params = new URLSearchParams();
  if (section !== "world") params.set("section", section);
  if (view === "latest") params.set("sort", "recent");
  const query = params.toString();
  return `${view === "week" ? "/stories" : "/digest"}${query ? `?${query}` : ""}`;
}

export const api = {
  /** Today = the last 24 h by coverage, Latest = the last 24 h newest first, Week = 7 days by coverage. */
  list: (view: View, section: Section, signal?: AbortSignal) =>
    getJson<StoryList>(listPath(view, section), signal, checkList, (body, headers) => {
      body.published_at = headers.get("x-snapshot-published"); // only the snapshot Worker sends it
    }),
  /** `lang` is the summary language asked for; English is the API's default. */
  story: (id: string, lang: Lang, signal?: AbortSignal) =>
    getJson<StoryDetail>(`/stories/${encodeURIComponent(id)}${lang === "en" ? "" : `?lang=${lang}`}`, signal, checkStory),
  /** Every page of the registry: the list is complete, never silently cut. */
  sources: async (signal?: AbortSignal): Promise<SourceList> => {
    const all: SourceList["sources"] = [];
    let total = 0;
    for (let page = 0; page < 20; page++) {
      const part = await getJson<SourceList>(`/sources?limit=${SOURCES_PAGE}&offset=${all.length}`, signal, checkSources);
      all.push(...part.sources);
      total = part.total;
      if (part.sources.length === 0 || all.length >= total) break;
    }
    return { sources: all, total };
  },
  read: (url: string, signal?: AbortSignal) =>
    getJson<ReaderPage>(`/read?url=${encodeURIComponent(url)}`, signal, checkRead, undefined, READ_TIMEOUT_MS),
};
