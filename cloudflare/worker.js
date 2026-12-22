// @ts-check
// NOW: the Worker that serves the published snapshots (Task 35, design A of Task 33).
// It answers under the API's own paths from rows that backend/now/publish.py stored in D1.
// Read-only by construction: the one statement in this file reads one row by key.
// It reads no request header, keeps no secret and logs only the class name of a D1 failure.

/** @typedef {{ prepare(sql: string): { bind(...values: unknown[]): { first(): Promise<Record<string, unknown> | null> } } }} D1Like */

const READ_ROW = "SELECT body FROM snapshots WHERE key = ?";
const META_KEY = "meta:published";
const STALE_AFTER_S = 9 * 3600; // 7 quiet hours + a 90-minute cadence + slack

const SECTIONS = ["world", "chile", "business", "tech", "health", "screen", "sport"];
const SORTS = ["trend", "recent"];
const LANGS = ["en", "es"];
const MAX_STORY_ID = 2 ** 31 - 1;
const MAX_LIMIT = 500;

const CACHE_OK = "public, max-age=60, s-maxage=600";
const CACHE_MISS = "public, max-age=60, s-maxage=300";
const NO_STORE = "no-store";
const RETRY_S = "300";

// What pydantic reads as an integer from text (probed against FastAPI): optional sign, digits with
// single underscores between them, an optional all-zero fraction, spaces around.
const WHITESPACE = "\\t\\n\\v\\f\\r \\u0085\\u00a0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000";
const INT_TEXT = new RegExp(`^[${WHITESPACE}]*([+-]?)(\\d+(?:_\\d+)*)(?:\\.0+)?[${WHITESPACE}]*$`);
// an ISO 8601 stamp is the only thing copied into a header
const STAMP_TEXT = /^[0-9TZ:.+-]{10,40}$/;

/**
 * One row's body, or null when the key has no row. The key is always a bound value.
 * @param {D1Like} db
 * @param {string} key
 * @returns {Promise<string | null>}
 */
export async function readSnapshot(db, key) {
  const row = await db.prepare(READ_ROW).bind(key).first();
  if (row === null || row === undefined) return null;
  if (typeof row.body !== "string") throw new TypeError("BadRow");
  return row.body;
}

/** @param {string} raw @returns {bigint | null} */
function parseInteger(raw) {
  const m = INT_TEXT.exec(raw);
  if (!m) return null;
  return BigInt(m[1] + m[2].replaceAll("_", ""));
}

/** @param {string} path */
function decodePath(path) {
  try {
    return decodeURIComponent(path);
  } catch {
    return path;
  }
}

/** The last value of a repeated parameter (Starlette's behaviour). @param {URLSearchParams} q @param {string} name */
const param = (q, name) => q.getAll(name).at(-1);

/** @param {string} name @param {string[]} allowed @param {string} value */
function literalError(name, allowed, value) {
  const quoted = allowed.map((a) => `'${a}'`);
  const expected = quoted.length > 1 ? `${quoted.slice(0, -1).join(", ")} or ${quoted.at(-1)}` : quoted[0];
  return {
    type: "literal_error",
    loc: ["query", name],
    msg: `Input should be ${expected}`,
    input: value,
    ctx: { expected },
  };
}

/**
 * Checks a literal parameter; returns its value or pushes the error.
 * @param {URLSearchParams} q @param {string} name @param {string[]} allowed @param {string} fallback @param {object[]} errors
 */
function literal(q, name, allowed, fallback, errors) {
  const value = param(q, name) ?? fallback;
  if (allowed.includes(value)) return value;
  errors.push(literalError(name, allowed, value));
  return fallback;
}

/**
 * Checks an integer parameter against FastAPI's bounds; returns the number or pushes the error.
 * @param {string} where "path" or "query" @param {string} name @param {string | undefined} raw
 * @param {bigint} fallback @param {bigint} min @param {bigint | null} max @param {object[]} errors
 */
function integer(where, name, raw, fallback, min, max, errors) {
  if (raw === undefined) return fallback;
  const loc = [where, name];
  const value = parseInteger(raw);
  if (value === null) {
    errors.push({ type: "int_parsing", loc, msg: "Input should be a valid integer, unable to parse string as an integer", input: raw });
  } else if (value < min) {
    errors.push({ type: "greater_than_equal", loc, msg: `Input should be greater than or equal to ${min}`, input: raw, ctx: { ge: Number(min) } });
  } else if (max !== null && value > max) {
    errors.push({ type: "less_than_equal", loc, msg: `Input should be less than or equal to ${max}`, input: raw, ctx: { le: Number(max) } });
  } else {
    return value;
  }
  return fallback;
}

/**
 * @param {number} status
 * @param {string | null} body
 * @param {{ method: string, cache: string, type?: string, stamp?: string | null, extra?: Record<string, string> }} opts
 */
function reply(status, body, { method, cache, type = "application/json", stamp = null, extra = {} }) {
  const headers = new Headers({
    "Content-Type": type,
    "Cache-Control": cache,
    // Netlify, in front: the whole query string is part of its cache key, or one section's list
    // could be served for another (Task 36)
    "Netlify-Vary": "query",
    "X-Content-Type-Options": "nosniff",
    "X-Robots-Tag": "noindex",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    ...extra,
  });
  if (stamp !== null && STAMP_TEXT.test(stamp)) headers.set("X-Snapshot-Published", stamp);
  return new Response(method === "HEAD" ? null : body, { status, headers });
}

/** @param {number} status @param {unknown} detail @param {Parameters<typeof reply>[2]} opts */
const problem = (status, detail, opts) => reply(status, JSON.stringify({ detail }), opts);

/** @type {Record<string, string>} */
const RETRY = { "Retry-After": RETRY_S };

/**
 * Reads the route's row and the publish stamp, then answers. `ok` builds the 200 body from the row.
 * @param {D1Like} db @param {string} method @param {string} key @param {"story" | "list"} kind
 * @param {(body: string) => string | null} [shape]
 */
async function serve(db, method, key, kind, shape) {
  let body, stamp;
  try {
    [body, stamp] = await Promise.all([readSnapshot(db, key), readSnapshot(db, META_KEY)]);
  } catch (err) {
    console.error(String(err?.constructor?.name ?? "Error"));
    return problem(503, "snapshot store unavailable", { method, cache: NO_STORE, extra: RETRY });
  }
  if (body !== null) {
    const out = shape ? shape(body) : body;
    if (out !== null) return reply(200, out, { method, cache: CACHE_OK, stamp });
    return problem(503, "snapshot incomplete", { method, cache: NO_STORE, stamp });
  }
  if (stamp === null) return problem(503, "snapshot not published yet", { method, cache: NO_STORE, extra: RETRY });
  if (kind === "story") return problem(404, "story not found", { method, cache: CACHE_MISS, stamp });
  return problem(503, "snapshot incomplete", { method, cache: NO_STORE, stamp });
}

/** @param {D1Like} db @param {string} method */
async function health(db, method) {
  const opts = { method, cache: NO_STORE };
  const state = (/** @type {string} */ status, /** @type {string | null} */ at = null, /** @type {number | null} */ age = null) =>
    JSON.stringify({ status, published_at: at, age_s: age });
  let stamp;
  try {
    stamp = await readSnapshot(db, META_KEY);
  } catch (err) {
    // a database that exists but was never published to has no table yet (publish.py creates it):
    // that is "empty", not a fault. The message is read only to tell the two apart, never logged.
    if (/no such table/i.test(String(err?.message))) return reply(503, state("empty"), opts);
    console.error(String(err?.constructor?.name ?? "Error"));
    return reply(503, state("unavailable"), opts);
  }
  const t = stamp === null ? NaN : Date.parse(stamp);
  if (stamp === null || Number.isNaN(t)) return reply(503, state("empty"), opts);
  const age = Math.max(0, Math.floor((Date.now() - t) / 1000));
  if (age > STALE_AFTER_S) return reply(503, state("stale", stamp, age), opts);
  return reply(200, state("ok", stamp, age), opts);
}

/** The registry page, built from the stored row; FastAPI's key order and no more. @param {string} limit @param {string} offset */
const sourcesPage = (limit, offset) => (/** @type {string} */ stored) => {
  let data;
  try {
    data = JSON.parse(stored);
  } catch {
    return null;
  }
  if (data === null || typeof data !== "object" || !Array.isArray(data.sources) || typeof data.total !== "number") return null;
  const start = Math.min(Number(offset), data.sources.length);
  const page = data.sources.slice(start, start + Number(limit));
  return `{"sources":${JSON.stringify(page)},"total":${JSON.stringify(data.total)},"limit":${limit},"offset":${offset}}`;
};

const KNOWN = [/^\/(digest|stories|sources|read|health|robots\.txt)$/, /^\/stories\/[^/]+$/, /^\/sources\/opml$/];

export default {
  /**
   * @param {Request} request
   * @param {{ DB: D1Like }} env
   */
  async fetch(request, env) {
    const method = request.method;
    const url = new URL(request.url);
    const path = decodePath(url.pathname);
    const q = url.searchParams;

    if (!KNOWN.some((re) => re.test(path))) {
      return problem(404, "Not Found", { method, cache: CACHE_MISS });
    }
    if (method !== "GET") {
      return problem(405, "Method Not Allowed", { method, cache: NO_STORE, extra: { Allow: "GET" } });
    }
    if (path === "/health") return health(env.DB, method);
    if (path === "/robots.txt") {
      return reply(200, "User-agent: *\nDisallow: /\n", { method, cache: CACHE_OK, type: "text/plain; charset=utf-8" });
    }
    if (path === "/read") return problem(404, "reader mode is paused", { method, cache: CACHE_MISS });
    // the API's route is POST-only, so FastAPI answers a GET with Allow: POST (the Worker never serves the POST)
    if (path === "/sources/opml") return problem(405, "Method Not Allowed", { method, cache: NO_STORE, extra: { Allow: "POST" } });

    /** @type {object[]} */
    const errors = [];
    const invalid = () => problem(422, errors, { method, cache: CACHE_MISS });

    if (path === "/digest" || path === "/stories") {
      const section = literal(q, "section", SECTIONS, "world", errors);
      const sort = literal(q, "sort", SORTS, "trend", errors);
      if (errors.length) return invalid();
      if (path === "/digest") return serve(env.DB, method, `list:digest:${section}:${sort}`, "list");
      // only the trend order of the week list is published
      if (sort !== "trend") return problem(404, "Not Found", { method, cache: CACHE_MISS });
      return serve(env.DB, method, `list:stories:${section}:trend`, "list");
    }

    if (path === "/sources") {
      const limit = integer("query", "limit", param(q, "limit"), 100n, 1n, BigInt(MAX_LIMIT), errors);
      const offset = integer("query", "offset", param(q, "offset"), 0n, 0n, null, errors);
      if (errors.length) return invalid();
      return serve(env.DB, method, "sources", "list", sourcesPage(String(limit), String(offset)));
    }

    // /stories/{id}
    const id = integer("path", "story_id", path.slice("/stories/".length), 0n, 1n, BigInt(MAX_STORY_ID), errors);
    const lang = literal(q, "lang", LANGS, "en", errors);
    if (errors.length) return invalid();
    return serve(env.DB, method, `story:${id}:${lang}`, "story");
  },
};
