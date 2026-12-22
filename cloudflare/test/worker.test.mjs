import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { beforeEach, afterEach, describe, it, mock } from "node:test";
import { fileURLToPath } from "node:url";

import worker, { readSnapshot } from "../worker.js";
import { SCHEMA, brokenD1, fakeD1, makeDb } from "./d1.mjs";

const NOW = Date.parse("2026-12-21T12:00:00Z");
const FRESH = "2026-12-21T11:30:00+00:00"; // 30 minutes old
const STORY_EN = '{"id":5,"title":"Ça va très bien — 北京 ünïcode \\u00e9","independent_sources":3}';
const STORY_ES = '{"id":5,"title":"Hola, señor","independent_sources":3}';
const LIST = '{"end":true,"stories":[{"id":5,"title":"Ça va"}]}';
const SOURCES = {
  sources: Array.from({ length: 138 }, (_, i) => ({ id: `s${i}`, name: `Source ${i}`, feed_url: `https://e.test/${i}` })),
  total: 138,
};

const JSON_CT = "application/json";
const CC_OK = "public, max-age=60, s-maxage=600";
const CC_MISS = "public, max-age=60, s-maxage=300";

const here = (p) => fileURLToPath(new URL(p, import.meta.url));
const WORKER_SRC = readFileSync(here("../worker.js"), "utf8");

function rows(extra = {}, { stamp = FRESH } = {}) {
  const r = {
    "list:digest:world:trend": LIST,
    "list:digest:tech:recent": '{"end":true,"stories":[]}',
    "list:stories:chile:trend": '{"end":true,"stories":[{"id":9}]}',
    "story:5:en": STORY_EN,
    "story:5:es": STORY_ES,
    "story:12:en": '{"id":12}',
    sources: JSON.stringify(SOURCES),
    ...extra,
  };
  if (stamp !== null) r["meta:published"] = stamp;
  return r;
}

/** Runs one request against the Worker with a D1 over the given rows. */
async function call(path, { method = "GET", headers = {}, db = fakeD1(makeDb(rows())) } = {}) {
  const request = new Request(`https://now-api.test${path}`, { method, headers });
  const res = await worker.fetch(request, { DB: db }, {});
  const bytes = Buffer.from(await res.arrayBuffer());
  return { res, text: bytes.toString("utf8"), bytes, db };
}

const json = (t) => JSON.parse(t);

beforeEach(() => mock.timers.enable({ apis: ["Date"], now: NOW }));
afterEach(() => mock.timers.reset());

describe("schema", () => {
  it("is the one publish.py writes", () => {
    const py = here("../../backend/now/publish.py");
    if (!existsSync(py)) return;
    const src = readFileSync(py, "utf8");
    const block = src.match(/^SCHEMA = \(\n([\s\S]*?)\n\)/m)[1];
    const text = [...block.matchAll(/"((?:[^"\\]|\\.)*)"/g)].map((m) => m[1]).join("");
    assert.equal(text, SCHEMA);
  });
});

describe("happy paths", () => {
  it("GET /digest defaults to world/trend and returns the stored row", async () => {
    const { res, text } = await call("/digest");
    assert.equal(res.status, 200);
    assert.equal(text, LIST);
    assert.equal(res.headers.get("content-type"), JSON_CT);
  });

  it("GET /digest?section=tech&sort=recent reads that row", async () => {
    const { res, text } = await call("/digest?section=tech&sort=recent");
    assert.equal(res.status, 200);
    assert.equal(text, '{"end":true,"stories":[]}');
  });

  it("GET /stories reads the trend row of the section; the default section is world", async () => {
    const a = await call("/stories?section=chile");
    assert.equal(a.res.status, 200);
    assert.equal(a.text, '{"end":true,"stories":[{"id":9}]}');
    const b = await call("/stories?sort=trend");
    assert.equal(b.res.status, 503); // list:stories:world:trend is not in the fixture
  });

  it("GET /stories/5 reads the English page, ?lang=es the Spanish one", async () => {
    assert.equal((await call("/stories/5")).text, STORY_EN);
    assert.equal((await call("/stories/5?lang=es")).text, STORY_ES);
    assert.equal((await call("/stories/5?lang=en")).text, STORY_EN);
  });

  it("the story key uses the parsed number: /stories/05 and /stories/+12.0", async () => {
    assert.equal((await call("/stories/05")).text, STORY_EN);
    assert.equal((await call("/stories/%2B12.0")).text, '{"id":12}');
    assert.equal((await call("/stories/%205")).text, STORY_EN);
    assert.equal((await call("/stories/1_2")).text, '{"id":12}');
  });

  it("GET /sources slices the stored registry and echoes limit and offset", async () => {
    const { res, text } = await call("/sources");
    assert.equal(res.status, 200);
    const body = json(text);
    assert.deepEqual(Object.keys(body), ["sources", "total", "limit", "offset"]);
    assert.equal(body.sources.length, 100);
    assert.equal(body.total, 138);
    assert.equal(body.limit, 100);
    assert.equal(body.offset, 0);
    assert.deepEqual(body.sources, SOURCES.sources.slice(0, 100));
  });

  it("/sources edges: offset 0, 137, 138, 1000; limit 1 and 500", async () => {
    const at = async (q) => json((await call(`/sources?${q}`)).text);
    assert.equal((await at("limit=1&offset=0")).sources.length, 1);
    assert.deepEqual((await at("limit=1&offset=137")).sources, [SOURCES.sources[137]]);
    assert.deepEqual((await at("limit=5&offset=138")).sources, []);
    const far = await at("limit=5&offset=1000");
    assert.deepEqual(far.sources, []);
    assert.equal(far.total, 138);
    assert.equal(far.offset, 1000);
    assert.equal((await at("limit=500&offset=0")).sources.length, 138);
    assert.equal((await at("limit=500&offset=100")).sources.length, 38);
    // an offset beyond any safe integer still answers, echoing the number as written
    const huge = (await call("/sources?offset=99999999999999999999")).text;
    assert.match(huge, /"offset":99999999999999999999\}$/);
  });

  it("GET /robots.txt disallows everything and is text/plain", async () => {
    const { res, text } = await call("/robots.txt");
    assert.equal(res.status, 200);
    assert.equal(text, "User-agent: *\nDisallow: /\n");
    assert.equal(res.headers.get("content-type"), "text/plain; charset=utf-8");
    assert.equal(res.headers.get("x-robots-tag"), "noindex");
  });

  it("GET /read is paused (404) and never echoes the url", async () => {
    const { res, text } = await call("/read?url=https%3A%2F%2Fevil.test%2Fx");
    assert.equal(res.status, 404);
    assert.deepEqual(json(text), { detail: "reader mode is paused" });
    assert.ok(!text.includes("evil"));
    assert.equal(res.headers.get("cache-control"), CC_MISS);
  });
});

describe("validation (422, FastAPI's shape)", () => {
  const detail = async (path) => {
    const { res, text, db } = await call(path);
    assert.equal(res.status, 422, path);
    assert.equal(db.log.length, 0, "D1 untouched on a 422");
    return json(text).detail;
  };

  it("bad section, sort and lang are literal errors with the input and ctx", async () => {
    const [d] = await detail("/digest?section=moon");
    assert.deepEqual(d, {
      type: "literal_error",
      loc: ["query", "section"],
      msg: "Input should be 'world', 'chile', 'business', 'tech', 'health', 'screen' or 'sport'",
      input: "moon",
      ctx: { expected: "'world', 'chile', 'business', 'tech', 'health', 'screen' or 'sport'" },
    });
    const [s] = await detail("/stories?sort=hot");
    assert.deepEqual(s, {
      type: "literal_error",
      loc: ["query", "sort"],
      msg: "Input should be 'trend' or 'recent'",
      input: "hot",
      ctx: { expected: "'trend' or 'recent'" },
    });
    const [l] = await detail("/stories/5?lang=fr");
    assert.deepEqual(l, {
      type: "literal_error",
      loc: ["query", "lang"],
      msg: "Input should be 'en' or 'es'",
      input: "fr",
      ctx: { expected: "'en' or 'es'" },
    });
  });

  it("an empty value is a literal error too, and case matters", async () => {
    assert.equal((await detail("/digest?section="))[0].input, "");
    assert.equal((await detail("/digest?section=World"))[0].type, "literal_error");
  });

  it("several bad parameters give one entry each, in signature order", async () => {
    const d = await detail("/digest?sort=hot&section=moon");
    assert.deepEqual(d.map((e) => e.loc[1]), ["section", "sort"]);
    const e = await detail("/stories/0?lang=fr");
    assert.deepEqual(e.map((x) => x.loc.join(".")), ["path.story_id", "query.lang"]);
    const f = await detail("/sources?offset=-1&limit=0");
    assert.deepEqual(f.map((x) => x.loc.join(".")), ["query.limit", "query.offset"]);
  });

  it("repeated parameters take the last value", async () => {
    assert.equal((await call("/digest?section=moon&section=world")).text, LIST);
    assert.equal((await call("/digest?section=world&section=moon")).res.status, 422);
    assert.equal(json((await call("/sources?limit=1&limit=7")).text).limit, 7);
  });

  it("story id: int_parsing, greater_than_equal, less_than_equal with FastAPI's text", async () => {
    const [a] = await detail("/stories/abc");
    assert.deepEqual(a, {
      type: "int_parsing",
      loc: ["path", "story_id"],
      msg: "Input should be a valid integer, unable to parse string as an integer",
      input: "abc",
    });
    const [b] = await detail("/stories/0");
    assert.deepEqual(b, {
      type: "greater_than_equal",
      loc: ["path", "story_id"],
      msg: "Input should be greater than or equal to 1",
      input: "0",
      ctx: { ge: 1 },
    });
    assert.equal((await detail("/stories/-1"))[0].type, "greater_than_equal");
    assert.equal((await detail("/stories/-0"))[0].type, "greater_than_equal");
    const [c] = await detail("/stories/2147483648");
    assert.deepEqual(c, {
      type: "less_than_equal",
      loc: ["path", "story_id"],
      msg: "Input should be less than or equal to 2147483647",
      input: "2147483648",
      ctx: { le: 2147483647 },
    });
    assert.equal((await detail("/stories/99999999999999999999"))[0].type, "less_than_equal");
  });

  it("what pydantic does not read as an integer is rejected (probed against FastAPI)", async () => {
    for (const v of ["5.5", "1e2", "5.", ".0", "0x5", "_5", "5_", "1__0", "5.0_0", "5.10", "nan", "inf", "5%200", "%2B", "%E0%A5%A9", "%EF%BC%90%EF%BC%95"]) {
      assert.equal((await detail(`/stories/${v}`))[0].type, "int_parsing", v);
    }
  });

  it("the largest id passes the range check (and misses in D1 with a 404)", async () => {
    const { res, db } = await call("/stories/2147483647");
    assert.equal(res.status, 404);
    assert.equal(db.log[0].params[0], "story:2147483647:en");
  });

  it("limit: 1..500; offset >= 0; values as pydantic reads them", async () => {
    assert.equal((await detail("/sources?limit=0"))[0].type, "greater_than_equal");
    assert.deepEqual((await detail("/sources?limit=0"))[0].ctx, { ge: 1 });
    const [hi] = await detail("/sources?limit=501");
    assert.deepEqual(hi, {
      type: "less_than_equal",
      loc: ["query", "limit"],
      msg: "Input should be less than or equal to 500",
      input: "501",
      ctx: { le: 500 },
    });
    assert.equal((await detail("/sources?limit=abc"))[0].type, "int_parsing");
    assert.equal((await detail("/sources?limit="))[0].type, "int_parsing");
    const [off] = await detail("/sources?offset=-1");
    assert.deepEqual(off, {
      type: "greater_than_equal",
      loc: ["query", "offset"],
      msg: "Input should be greater than or equal to 0",
      input: "-1",
      ctx: { ge: 0 },
    });
    assert.equal((await detail("/sources?limit=1_000"))[0].type, "less_than_equal");
    for (const ok of ["05", "%2B5", "%205", "5.0", "5.00", "1_0", "%095"]) {
      assert.equal((await call(`/sources?limit=${ok}`)).res.status, 200, ok);
    }
    assert.equal((await call("/sources?offset=-0")).res.status, 200);
  });

  it("an SQL-looking value is a plain 422 and D1 is never touched", async () => {
    const evil = encodeURIComponent("world'; DROP TABLE snapshots; --");
    const { res, db } = await call(`/digest?section=${evil}`);
    assert.equal(res.status, 422);
    assert.equal(db.log.length, 0);
  });
});

describe("D1 reads", () => {
  it("every statement is the one parameterised SELECT, key bound, never in the SQL text", async () => {
    const d1 = fakeD1(makeDb(rows()));
    await call("/digest?section=tech&sort=recent", { db: d1 });
    await call("/stories/5?lang=es", { db: d1 });
    await call("/sources", { db: d1 });
    await call("/health", { db: d1 });
    assert.ok(d1.log.length >= 7);
    for (const { sql, params } of d1.log) {
      assert.equal(sql, "SELECT body FROM snapshots WHERE key = ?");
      assert.equal(params.length, 1);
    }
    const keys = d1.log.map((s) => s.params[0]);
    assert.ok(keys.includes("list:digest:tech:recent"));
    assert.ok(keys.includes("story:5:es"));
    assert.ok(keys.includes("sources"));
    assert.ok(keys.includes("meta:published"));
  });

  it("a key with SQL characters is data: bound, not executed", async () => {
    const evil = "x'; DROP TABLE snapshots; --";
    const db = makeDb({ [evil]: "planted" });
    const d1 = fakeD1(db);
    assert.equal(await readSnapshot(d1, evil), "planted");
    assert.equal(await readSnapshot(d1, "x' OR '1'='1"), null);
    assert.equal(d1.log[0].sql, "SELECT body FROM snapshots WHERE key = ?");
    assert.ok(!d1.log[0].sql.includes("DROP"));
    assert.deepEqual(d1.log[0].params, [evil]);
    assert.equal(db.prepare("SELECT count(*) AS n FROM snapshots").get().n, 1); // table still there
  });

  it("the Worker source has no write or schema statement and one SELECT", () => {
    assert.doesNotMatch(WORKER_SRC, /\b(INSERT|UPDATE|DELETE|CREATE|DROP|ALTER|PRAGMA|REPLACE|ATTACH|VACUUM)\b/);
    assert.equal(WORKER_SRC.match(/SELECT/g).length, 1);
    assert.equal(WORKER_SRC.match(/\.prepare\(/g).length, 1);
    assert.doesNotMatch(WORKER_SRC, /\.(batch|run|raw|dump)\(/);
  });

  it("the Worker never reads Authorization, nor any request header", () => {
    assert.doesNotMatch(WORKER_SRC, /authorization/i);
    assert.doesNotMatch(WORKER_SRC, /request\.headers|\.headers\.get\(/);
  });
});

describe("store states", () => {
  it("row missing and no stamp: 503 snapshot not published yet, Retry-After", async () => {
    const { res, text } = await call("/digest", { db: fakeD1(makeDb({})) });
    assert.equal(res.status, 503);
    assert.deepEqual(json(text), { detail: "snapshot not published yet" });
    assert.equal(res.headers.get("retry-after"), "300");
    assert.equal(res.headers.get("cache-control"), "no-store");
    assert.equal(res.headers.get("x-snapshot-published"), null);
  });

  it("the same for a story page and for sources on an empty table", async () => {
    for (const p of ["/stories/5", "/sources", "/stories"]) {
      const { res, text } = await call(p, { db: fakeD1(makeDb({})) });
      assert.equal(res.status, 503, p);
      assert.deepEqual(json(text), { detail: "snapshot not published yet" });
    }
  });

  it("row present but stamp missing (first publish stopped partial): still 200", async () => {
    const db = fakeD1(makeDb(rows({}, { stamp: null })));
    const { res, text } = await call("/stories/5", { db });
    assert.equal(res.status, 200);
    assert.equal(text, STORY_EN);
    assert.equal(res.headers.get("x-snapshot-published"), null);
  });

  it("row missing with a stamp: story 404, list and sources 503 incomplete", async () => {
    const story = await call("/stories/777");
    assert.equal(story.res.status, 404);
    assert.deepEqual(json(story.text), { detail: "story not found" });
    assert.equal(story.res.headers.get("cache-control"), CC_MISS);
    assert.equal(story.res.headers.get("x-snapshot-published"), FRESH);
    const list = await call("/digest?section=health");
    assert.equal(list.res.status, 503);
    assert.deepEqual(json(list.text), { detail: "snapshot incomplete" });
    assert.equal(list.res.headers.get("cache-control"), "no-store");
    const noSources = await call("/sources", { db: fakeD1(makeDb({ "meta:published": FRESH })) });
    assert.equal(noSources.res.status, 503);
    assert.deepEqual(json(noSources.text), { detail: "snapshot incomplete" });
  });

  it("a story page missing in lang es but present in en is 404 for es", async () => {
    const db = fakeD1(makeDb({ "story:5:en": STORY_EN, "meta:published": FRESH }));
    assert.equal((await call("/stories/5?lang=es", { db })).res.status, 404);
  });

  it("a sources row that is not the expected JSON is 503 incomplete", async () => {
    for (const bad of ["not json", '{"total":3}', '{"sources":"x","total":1}', '{"sources":[],"total":"a"}', "null"]) {
      const db = fakeD1(makeDb({ sources: bad, "meta:published": FRESH }));
      const { res, text } = await call("/sources", { db });
      assert.equal(res.status, 503, bad);
      assert.deepEqual(json(text), { detail: "snapshot incomplete" });
    }
  });

  for (const mode of ["async", "sync"]) {
    it(`D1 throwing (${mode}): 503 store unavailable, Retry-After, one console.error with the class name only`, async () => {
      class D1Error extends Error {}
      const secret = "https://account.secret.example/token-abc";
      const err = new D1Error(`failed ${secret}`);
      const spy = mock.method(console, "error", () => {});
      try {
        const { res, text } = await call("/digest?section=tech", {
          db: brokenD1(err, mode),
          headers: { authorization: "Bearer topsecret" },
        });
        assert.equal(res.status, 503);
        assert.deepEqual(json(text), { detail: "snapshot store unavailable" });
        assert.equal(res.headers.get("retry-after"), "300");
        assert.equal(res.headers.get("cache-control"), "no-store");
        assert.equal(spy.mock.callCount(), 1);
        assert.deepEqual(spy.mock.calls[0].arguments, ["D1Error"]);
        const all = JSON.stringify([text, [...res.headers]]);
        assert.ok(!all.includes("secret") && !all.includes("tech") && !all.includes("topsecret"));
      } finally {
        spy.mock.restore();
      }
    });
  }

  it("a stored body that is not a string counts as unavailable", async () => {
    const odd = { prepare: () => ({ bind: () => ({ first: async () => ({ body: null }) }) }) };
    const spy = mock.method(console, "error", () => {});
    try {
      const { res } = await call("/digest", { db: odd });
      assert.equal(res.status, 503);
    } finally {
      spy.mock.restore();
    }
  });

  it("a missing binding is reported as unavailable, not a crash", async () => {
    const spy = mock.method(console, "error", () => {});
    try {
      const res = await worker.fetch(new Request("https://now-api.test/digest"), {}, {});
      assert.equal(res.status, 503);
    } finally {
      spy.mock.restore();
    }
  });
});

describe("body passthrough", () => {
  it("serves the stored text byte for byte: no re-serialisation", async () => {
    const odd = '{ "b" : 1,\n  "a":  [1 , 2],"t":"caf\u00e9 \u2014 \u5317\u4eac \ud83d\ude00","u":"\\u00e9\\/"}\n';
    const db = fakeD1(makeDb({ "list:digest:world:trend": odd, "meta:published": FRESH }));
    const { bytes } = await call("/digest", { db });
    assert.ok(bytes.equals(Buffer.from(odd, "utf8")));
  });

  it("the body of a story with non-ASCII text is identical to the stored row", async () => {
    const { bytes } = await call("/stories/5");
    assert.ok(bytes.equals(Buffer.from(STORY_EN, "utf8")));
  });
});

describe("headers", () => {
  const security = (res) => {
    assert.equal(res.headers.get("x-content-type-options"), "nosniff");
    assert.equal(res.headers.get("x-robots-tag"), "noindex");
    assert.equal(res.headers.get("referrer-policy"), "no-referrer");
    assert.equal(res.headers.get("content-security-policy"), "default-src 'none'; frame-ancestors 'none'");
    assert.equal(res.headers.get("access-control-allow-origin"), null);
    assert.equal(res.headers.get("set-cookie"), null);
    assert.equal(res.headers.get("age"), null);
  };

  it("200: cache, stamp, security headers, FastAPI's content type", async () => {
    for (const p of ["/digest", "/stories/5", "/sources"]) {
      const { res } = await call(p, { headers: { authorization: "Bearer x", cookie: "a=b" } });
      assert.equal(res.status, 200, p);
      assert.equal(res.headers.get("cache-control"), CC_OK);
      assert.equal(res.headers.get("x-snapshot-published"), FRESH);
      assert.equal(res.headers.get("content-type"), JSON_CT);
      security(res);
    }
  });

  it("404 (unknown path, story, read, stories sort=recent) and 422: s-maxage 300", async () => {
    for (const p of ["/nope", "/stories/777", "/read?url=x", "/stories?sort=recent", "/digest?section=moon"]) {
      const { res } = await call(p);
      assert.equal(res.headers.get("cache-control"), CC_MISS, p);
      assert.equal(res.headers.get("content-type"), JSON_CT, p);
      security(res);
    }
  });

  it("tells Netlify that the query string is part of the cache key, on every answer", async () => {
    for (const p of ["/digest", "/digest?section=chile", "/stories/5?lang=es", "/sources", "/nope", "/digest?section=moon", "/health"]) {
      const { res } = await call(p);
      assert.equal(res.headers.get("netlify-vary"), "query", p);
    }
  });

  it("an old snapshot is still served, with its old stamp and no Age header", async () => {
    const old = "2026-12-19T01:00:00+00:00";
    const db = fakeD1(makeDb(rows({}, { stamp: old })));
    const { res, text } = await call("/digest", { db });
    assert.equal(res.status, 200);
    assert.equal(text, LIST);
    assert.equal(res.headers.get("x-snapshot-published"), old);
    assert.equal(res.headers.get("age"), null);
    assert.equal(res.headers.get("cache-control"), CC_OK);
  });

  it("a stamp that is not header-safe is not copied into a header", async () => {
    const db = fakeD1(makeDb(rows({}, { stamp: "bad\nstamp: evil" })));
    const { res } = await call("/digest", { db });
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("x-snapshot-published"), null);
  });

  it("503: no-store", async () => {
    const { res } = await call("/digest?section=health");
    assert.equal(res.headers.get("cache-control"), "no-store");
    security(res);
  });
});

describe("/health", () => {
  const health = async (stamp) => call("/health", { db: fakeD1(makeDb(stamp === null ? {} : { "meta:published": stamp })) });

  it("ok with the stamp and its age in seconds", async () => {
    const { res, text } = await health(FRESH);
    assert.equal(res.status, 200);
    assert.deepEqual(json(text), { status: "ok", published_at: FRESH, age_s: 1800 });
    assert.equal(res.headers.get("cache-control"), "no-store");
    assert.equal(res.headers.get("content-type"), JSON_CT);
  });

  it("exactly 9 hours is still ok, one second more is stale (503)", async () => {
    const nine = new Date(NOW - 9 * 3600_000).toISOString();
    assert.equal((await health(nine)).res.status, 200);
    const over = new Date(NOW - 9 * 3600_000 - 1000).toISOString();
    const { res, text } = await health(over);
    assert.equal(res.status, 503);
    assert.deepEqual(json(text), { status: "stale", published_at: over, age_s: 32401 });
    assert.equal(res.headers.get("cache-control"), "no-store");
  });

  it("empty table: 503 empty", async () => {
    const { res, text } = await health(null);
    assert.equal(res.status, 503);
    assert.deepEqual(json(text), { status: "empty", published_at: null, age_s: null });
  });

  it("a stamp that is not a date counts as empty; a future stamp has age 0", async () => {
    assert.equal(json((await health("garbage")).text).status, "empty");
    const future = new Date(NOW + 60_000).toISOString();
    assert.equal(json((await health(future)).text).age_s, 0);
  });

  it("D1 failing: 503 unavailable", async () => {
    const spy = mock.method(console, "error", () => {});
    try {
      const { res, text } = await call("/health", { db: brokenD1() });
      assert.equal(res.status, 503);
      assert.deepEqual(json(text), { status: "unavailable", published_at: null, age_s: null });
      assert.equal(res.headers.get("cache-control"), "no-store");
    } finally {
      spy.mock.restore();
    }
  });

  it("a database without the table (never published to) is empty, and logs nothing", async () => {
    const spy = mock.method(console, "error", () => {});
    try {
      const { res, text } = await call("/health", { db: fakeD1(new DatabaseSync(":memory:")) });
      assert.equal(res.status, 503);
      assert.deepEqual(json(text), { status: "empty", published_at: null, age_s: null });
      assert.equal(spy.mock.callCount(), 0);
    } finally {
      spy.mock.restore();
    }
  });

  it("reads one row only", async () => {
    const { db } = await health(FRESH);
    assert.equal(db.log.length, 1);
  });
});

// Error answers must never be cached for minutes unless they are the deliberate 300 s negative cache
// (404 and 422 are the same for everyone until the next publish; anything that may heal is no-store).
describe("Cache-Control on every class of answer", () => {
  const BAD_SOURCES = () => fakeD1(makeDb({ sources: "not json", "meta:published": FRESH }));
  const classes = [
    ["200 snapshot", "/digest", {}, 200, CC_OK],
    ["200 robots.txt", "/robots.txt", {}, 200, CC_OK],
    ["404 unknown path", "/nope", {}, 404, CC_MISS],
    ["404 story not found", "/stories/777", {}, 404, CC_MISS],
    ["404 reader paused", "/read", {}, 404, CC_MISS],
    ["405 wrong method", "/digest", { method: "POST" }, 405, "no-store"],
    ["405 GET /sources/opml", "/sources/opml", {}, 405, "no-store"],
    ["422 validation", "/digest?section=moon", {}, 422, CC_MISS],
    ["503 empty (never published)", "/digest", { db: () => fakeD1(makeDb({})) }, 503, "no-store"],
    ["503 unavailable", "/digest", { db: () => brokenD1(new Error("x")) }, 503, "no-store"],
    ["503 incomplete (no list row)", "/digest?section=health", {}, 503, "no-store"],
    ["503 incomplete (bad sources row)", "/sources", { db: BAD_SOURCES }, 503, "no-store"],
    ["503 health", "/health", { db: () => fakeD1(makeDb({})) }, 503, "no-store"],
  ];
  for (const [name, path, opts, status, cache] of classes) {
    it(`${name}: ${status}, ${cache}`, async () => {
      const spy = mock.method(console, "error", () => {});
      try {
        const { db, ...rest } = opts;
        const { res } = await call(path, { ...rest, ...(db ? { db: db() } : {}) });
        assert.equal(res.status, status);
        assert.equal(res.headers.get("cache-control"), cache);
      } finally {
        spy.mock.restore();
      }
    });
  }

  it("X-Snapshot-Published is copied only when it is an ISO-like stamp of 10 to 40 safe characters", async () => {
    const stampOf = async (stamp) => (await call("/digest", { db: fakeD1(makeDb(rows({}, { stamp }))) })).res.headers.get("x-snapshot-published");
    assert.equal(await stampOf("2026-12-21T11:30:00+00:00"), "2026-12-21T11:30:00+00:00");
    assert.equal(await stampOf("2026-12-21"), "2026-12-21"); // 10 characters: the lower bound
    assert.equal(await stampOf("2026-12-2"), null); // 9
    assert.equal(await stampOf("2".repeat(40)), "2".repeat(40)); // 40: the upper bound
    assert.equal(await stampOf("2".repeat(41)), null);
    assert.equal(await stampOf("2026-12-21 11:30:00"), null); // a space is not in the safe set
  });
});

describe("methods and unknown paths", () => {
  const known = ["/digest", "/stories", "/stories/5", "/sources", "/sources/opml", "/read", "/health", "/robots.txt"];

  it("anything but GET on a known path is 405 with Allow: GET and no D1 read", async () => {
    for (const method of ["HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"]) {
      for (const p of known) {
        const { res, text, db } = await call(p, { method });
        assert.equal(res.status, 405, `${method} ${p}`);
        assert.equal(res.headers.get("allow"), "GET");
        assert.equal(res.headers.get("cache-control"), "no-store");
        assert.deepEqual(json(text.length ? text : "{}"), method === "HEAD" ? {} : { detail: "Method Not Allowed" });
        assert.equal(db.log.length, 0);
      }
    }
  });

  it("GET /sources/opml is 405 with Allow: POST like FastAPI (the route exists for POST only)", async () => {
    const { res, text } = await call("/sources/opml");
    assert.equal(res.status, 405);
    assert.equal(res.headers.get("allow"), "POST");
    assert.equal(res.headers.get("cache-control"), "no-store");
    assert.deepEqual(json(text), { detail: "Method Not Allowed" });
  });

  it("a bad id on a known path with a bad method is 405 before validation, as in FastAPI", async () => {
    assert.equal((await call("/stories/abc", { method: "POST" })).res.status, 405);
  });

  it("unknown paths are 404 {detail: Not Found}, whatever the method, D1 untouched", async () => {
    for (const p of ["/", "/openapi.json", "/docs", "/stories/1/", "/digest/", "/stories/", "/stories/1/2", "/health/x", "/api/digest", "/Digest", "/sources/opml/x", "/stories/%2F5"]) {
      for (const method of ["GET", "POST", "HEAD"]) {
        const { res, text, db } = await call(p, { method });
        assert.equal(res.status, 404, `${method} ${p}`);
        if (method !== "HEAD") assert.deepEqual(json(text), { detail: "Not Found" });
        assert.equal(db.log.length, 0);
      }
    }
  });

  it("GET /stories?sort=recent is 404 (not published), after sort is validated", async () => {
    const { res, text, db } = await call("/stories?sort=recent");
    assert.equal(res.status, 404);
    assert.deepEqual(json(text), { detail: "Not Found" });
    assert.equal(db.log.length, 0);
    assert.equal((await call("/stories?sort=hot")).res.status, 422);
    assert.equal((await call("/stories?section=moon&sort=recent")).res.status, 422);
  });

  it("unknown parameters are ignored", async () => {
    assert.equal((await call("/digest?foo=bar&section=world")).text, LIST);
  });
});
