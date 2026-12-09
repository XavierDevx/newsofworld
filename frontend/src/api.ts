import type { Section } from "./lib";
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

async function getJson<T>(path: string, signal?: AbortSignal, validate?: (value: unknown) => void): Promise<T> {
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
  return body as T;
}

const SOURCES_PAGE = 500;

/** `world` is the API's default: the address stays the same as before the sections existed. */
const withSection = (path: string, section: Section): string =>
  section === "world" ? path : `${path}?section=${section}`;

export const api = {
  digest: (section: Section, signal?: AbortSignal) => getJson<StoryList>(withSection("/digest", section), signal, checkList),
  stories: (section: Section, signal?: AbortSignal) =>
    getJson<StoryList>(withSection("/stories", section), signal, checkList),
  story: (id: string, signal?: AbortSignal) =>
    getJson<StoryDetail>(`/stories/${encodeURIComponent(id)}`, signal, checkStory),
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
    getJson<ReaderPage>(`/read?url=${encodeURIComponent(url)}`, signal, checkRead),
};
