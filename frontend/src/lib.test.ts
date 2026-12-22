import { afterEach, describe, expect, it, vi } from "vitest";
import { canGoBack, citedSources, claimSources, COVERAGE_ROWS, countriesLabel, coverageOf, formatSpan, outletsLine, paragraphs, parseSection, parseView, readStored, relativeTime, resolveLanguage, safeDecode, resolveSummaryLanguage, countryName, languageName, mergeCloseMarks, splitClaimTail, storyFacts, summarizeSources, safeHttpUrl, SECTIONS, writeStored, staleHours } from "./lib";
import type { Article, Summary } from "./types";

const art = (id: number): Article => ({
  id,
  title: `t${id}`,
  url: `https://x.example/${id}`,
  extract: "",
  published_at: null,
  agency: null,
  source: { id: "s", name: "S", country: null, language: "en", type: null, access_policy: "link_only", profile_available: false },
});

describe("resolveLanguage", () => {
  it("prefers a valid stored choice", () => {
    expect(resolveLanguage("en", "es-CL")).toBe("en");
    expect(resolveLanguage("es", "en-US")).toBe("es");
  });
  it("falls back to the browser, then English", () => {
    expect(resolveLanguage(null, "es-CL")).toBe("es");
    expect(resolveLanguage("fr", "de")).toBe("en");
    expect(resolveLanguage(null, undefined)).toBe("en");
  });
});

describe("relativeTime", () => {
  const now = new Date("2026-12-09T12:00:00Z");
  it("uses the largest sensible unit, in the interface language", () => {
    expect(relativeTime("2026-12-09T10:00:00Z", now, "en")).toBe("2 hours ago");
    expect(relativeTime("2026-12-09T10:00:00Z", now, "es")).toBe("hace 2 horas");
    expect(relativeTime("2026-12-07T12:00:00Z", now, "en")).toBe("2 days ago");
    expect(relativeTime("2026-12-09T11:30:00Z", now, "en")).toBe("30 minutes ago");
  });
  it("treats the future and missing dates safely", () => {
    expect(relativeTime("2026-12-10T12:00:00Z", now, "en")).toBe("now");
    expect(relativeTime(null, now, "en")).toBe("");
  });
  it("returns nothing for a date it cannot read instead of throwing", () => {
    expect(relativeTime("garbage", now, "en")).toBe("");
  });
});

describe("citedSources", () => {
  const articles = [art(1), art(2), art(3), art(4)];
  const summary: Summary = {
    claims: [
      { text: "a", article_ids: [3, 1], supported: true, label: null },
      { text: "b", article_ids: [1, 2], supported: true, label: null },
      { text: "c", article_ids: [99], supported: false, label: "no source" },
    ],
  };
  it("numbers articles in order of first citation and lists the rest apart", () => {
    const result = citedSources(summary, articles);
    expect([...result.numbers]).toEqual([[3, 1], [1, 2], [2, 3]]);
    expect(result.cited.map((a) => a.id)).toEqual([3, 1, 2]);
    expect(result.other.map((a) => a.id)).toEqual([4]);
  });
  it("ignores ids outside the story and unsupported claims", () => {
    const stray: Summary = { claims: [{ text: "x", article_ids: [99], supported: true, label: null }] };
    expect(citedSources(stray, articles).numbers.size).toBe(0);
    expect(citedSources(null, articles).other).toHaveLength(4);
  });
});

describe("claimSources: a claim is cited only if its ids resolve", () => {
  const articles = [art(1), art(2)];
  const claim = (article_ids: number[], supported = true) => ({ text: "x", article_ids, supported, label: null });
  it("resolves ids against the story and counts a repeated id once", () => {
    expect(claimSources(claim([2, 1, 2]), articles).map((a) => a.id)).toEqual([2, 1]);
  });
  it("returns nothing for supported claims whose ids are unknown or empty (shown as no source)", () => {
    expect(claimSources(claim([99]), articles)).toEqual([]);
    expect(claimSources(claim([]), articles)).toEqual([]);
  });
  it("returns nothing for an unsupported claim even if it lists ids", () => {
    expect(claimSources(claim([1], false), articles)).toEqual([]);
  });
  it("does not cite an article whose URL cannot be linked", () => {
    const bad = { ...art(3), url: "javascript:alert(1)" };
    expect(claimSources(claim([3]), [bad])).toEqual([]);
  });
});

describe("safeHttpUrl", () => {
  it("accepts http and https only", () => {
    expect(safeHttpUrl("https://news.example/a")).toBe("https://news.example/a");
    expect(safeHttpUrl("http://news.example/a")).toBe("http://news.example/a");
    for (const bad of ["javascript:alert(1)", "data:text/html,x", "vbscript:x", "//evil.example", "not a url", "", null, 3]) {
      expect(safeHttpUrl(bad)).toBeNull();
    }
  });
});

describe("safeDecode", () => {
  it("decodes, and keeps malformed input as it is", () => {
    expect(safeDecode("a%20b")).toBe("a b");
    expect(safeDecode("%E0%A4%A")).toBe("%E0%A4%A");
    expect(safeDecode("100%")).toBe("100%");
  });
});

describe("stored language survives a broken localStorage", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("reads null and writes nothing when storage throws", () => {
    const broken = {
      getItem() {
        throw new Error("SecurityError");
      },
      setItem() {
        throw new Error("QuotaExceededError");
      },
    };
    vi.stubGlobal("window", { localStorage: broken });
    expect(readStored("k")).toBeNull();
    expect(() => writeStored("k", "v")).not.toThrow();
  });
  it("reads null when even reaching localStorage throws", () => {
    vi.stubGlobal("window", {
      get localStorage(): never {
        throw new Error("SecurityError");
      },
    });
    expect(readStored("k")).toBeNull();
  });
});

describe("paragraphs", () => {
  it("splits reader text into plain paragraphs", () => {
    expect(paragraphs("One  line.\n\n\nTwo <b>lines</b>.\n\n")).toEqual(["One line.", "Two <b>lines</b>."]);
  });
});

describe("parseSection", () => {
  it("accepts every section and nothing else", () => {
    for (const section of SECTIONS) expect(parseSection(section)).toBe(section);
    for (const bad of [null, "", "sports", "CHILE", "world ", "__proto__", "constructor"]) expect(parseSection(bad)).toBe("world");
  });
});

describe("coverageOf", () => {
  const at = (id: number, source: string, iso: string | null, agency: string | null = null): Article => ({
    ...art(id),
    published_at: iso,
    agency,
    source: { id: source, name: source, country: null, language: null, type: null, access_policy: "link_only", profile_available: true },
  });

  it("groups by outlet in order of first article, on a 0 to 100 axis", () => {
    const c = coverageOf([
      at(1, "b", "2026-12-09T08:00:00Z"),
      at(2, "a", "2026-12-09T06:00:00Z"),
      at(3, "a", "2026-12-09T07:00:00Z", "Reuters"),
    ])!;
    expect(c.rows.map((r) => r.source.id)).toEqual(["a", "b"]);
    expect(c.rows[0].offsetMs).toBe(0);
    expect(c.rows[1].offsetMs).toBe(2 * 3600 * 1000);
    expect(c.rows[0].dots.map((d) => [d.id, Math.round(d.at), d.wire])).toEqual([[2, 0, false], [3, 50, true]]);
    expect(c.rows[1].dots[0].at).toBe(100);
    expect(c.hasWire).toBe(true);
    expect(c.endMs - c.startMs).toBe(2 * 3600 * 1000);
  });

  it("is null when there is nothing to show", () => {
    expect(coverageOf([])).toBeNull();
    expect(coverageOf([at(1, "a", "2026-12-09T06:00:00Z"), at(2, "a", "2026-12-09T07:00:00Z")])).toBeNull(); // one outlet
    expect(coverageOf([at(1, "a", "2026-12-09T06:00:00Z"), at(2, "b", "2026-12-09T06:00:00Z")])).toBeNull(); // no span
    expect(coverageOf([at(1, "a", "2026-12-09T06:00:00Z"), at(2, "b", null)])).toBeNull(); // undated articles do not count
    expect(coverageOf([at(1, "a", "2026-12-09T06:00:00Z"), at(2, "b", "not a date")])).toBeNull();
  });

  it("draws at most COVERAGE_ROWS outlets and counts the rest", () => {
    const articles = Array.from({ length: COVERAGE_ROWS + 3 }, (_, i) => at(i + 1, `s${i}`, `2026-12-09T0${i % 10}:00:00Z`));
    const c = coverageOf(articles)!;
    expect(c.rows).toHaveLength(COVERAGE_ROWS);
    expect(c.hidden).toBe(3);
  });

  it("does not report a wire key when no shown article is credited", () => {
    const c = coverageOf([at(1, "a", "2026-12-09T06:00:00Z"), at(2, "b", "2026-12-09T07:00:00Z")])!;
    expect(c.hasWire).toBe(false);
  });
});

describe("formatSpan", () => {
  it("reads minutes, hours and days", () => {
    expect(formatSpan(0)).toBe("0 min");
    expect(formatSpan(35 * 60000)).toBe("35 min");
    expect(formatSpan(60 * 60000)).toBe("1 h");
    expect(formatSpan(130 * 60000)).toBe("2 h 10 min");
    expect(formatSpan(47 * 3600000)).toBe("47 h");
    expect(formatSpan(72 * 3600000)).toBe("3 d");
  });
});

describe("parseView", () => {
  it("knows the three views and defaults to today", () => {
    expect(parseView("latest")).toBe("latest");
    expect(parseView("week")).toBe("week");
    expect(parseView("today")).toBe("today");
    for (const bad of [null, "", "Week", "month", "recent"]) expect(parseView(bad)).toBe("today");
  });
});

describe("outletsLine", () => {
  const more = (n: number) => `${n} more`;
  const three = [{ name: "La Tercera" }, { name: "BBC" }, { name: "ADN" }];
  it("names up to three outlets and counts the rest", () => {
    expect(outletsLine(three, 7, more, "en")).toBe("La Tercera, BBC, ADN, and 4 more");
    expect(outletsLine(three, 7, (n) => `${n} más`, "es")).toBe("La Tercera, BBC, ADN y 4 más");
  });
  it("lists every outlet when there is no rest", () => {
    expect(outletsLine(three, 3, more, "en")).toBe("La Tercera, BBC, and ADN");
    expect(outletsLine(three.slice(0, 2), 2, more, "en")).toBe("La Tercera and BBC");
    expect(outletsLine(three.slice(0, 1), 1, more, "en")).toBe("La Tercera");
  });
  it("is empty when the API sent no outlets", () => {
    expect(outletsLine(undefined, undefined, more, "en")).toBe("");
    expect(outletsLine([], 0, more, "en")).toBe("");
  });
  it("falls back to the length of the list when the count is missing", () => {
    expect(outletsLine(three, undefined, more, "en")).toBe("La Tercera, BBC, and ADN");
  });
});

describe("countriesLabel", () => {
  const many = (n: number) => `${n} countries`;
  it("names one country and counts several", () => {
    expect(countriesLabel(["CL"], many, "en")).toBe("Chile");
    expect(countriesLabel(["CL"], many, "es")).toBe("Chile");
    expect(countriesLabel(["GB"], many, "es")).toBe("Reino Unido");
    expect(countriesLabel(["GB", "CL"], many, "en")).toBe("2 countries");
  });
  it("is empty without countries and survives a code it cannot name", () => {
    expect(countriesLabel(undefined, many, "en")).toBe("");
    expect(countriesLabel([], many, "en")).toBe("");
    expect(countriesLabel(["not a code"], many, "en")).toBe("not a code");
  });
});

describe("resolveSummaryLanguage", () => {
  it("is the stored choice, else the interface language", () => {
    expect(resolveSummaryLanguage("es", "en")).toBe("es");
    expect(resolveSummaryLanguage("en", "es")).toBe("en");
    expect(resolveSummaryLanguage(null, "es")).toBe("es");
    expect(resolveSummaryLanguage(null, "en")).toBe("en");
    for (const bad of ["", "fr", "ES", "undefined"]) expect(resolveSummaryLanguage(bad, "es")).toBe("es");
  });
});

describe("summarizeSources", () => {
  const src = (country: string | null, language: string | null) => ({ country, language });
  it("counts outlets, countries and languages, countries most first", () => {
    const sum = summarizeSources([src("CL", "es"), src("GB", "en"), src("CL", "es"), src("ES", "es"), src("CL", "es"), src("GB", "en"), src("BR", "pt")]);
    expect(sum.outlets).toBe(7);
    expect(sum.languages).toBe(3);
    expect(sum.countries).toEqual([
      { code: "CL", count: 3 },
      { code: "GB", count: 2 },
      { code: "BR", count: 1 }, // ties by code
      { code: "ES", count: 1 },
    ]);
  });
  it("counts an imported feed with no country as an outlet but in no country, and leaves international out", () => {
    const sum = summarizeSources([src(null, null), src("INT", "en"), src("GB", "en")]);
    expect(sum.outlets).toBe(3);
    expect(sum.countries).toEqual([{ code: "GB", count: 1 }]);
    expect(sum.languages).toBe(1);
  });
  it("counts the sections of one outlet once", () => {
    const sec = (country: string, outlet: string | null) => ({ country, language: "en", outlet });
    const sum = summarizeSources([sec("GB", null), sec("GB", "bbc-world"), sec("GB", "bbc-world"), sec("US", null)]);
    expect(sum.outlets).toBe(2);
    expect(sum.countries).toEqual([
      { code: "GB", count: 1 },
      { code: "US", count: 1 },
    ]);
  });
  it("is empty for an empty registry", () => {
    expect(summarizeSources([])).toEqual({ outlets: 0, countries: [], languages: 0 });
  });
});

describe("countryName", () => {
  it("names a country in the interface language and survives a code it cannot name", () => {
    expect(countryName("CL", "en")).toBe("Chile");
    expect(countryName("GB", "es")).toBe("Reino Unido");
    expect(countryName("not a code", "en")).toBe("not a code");
  });
});

describe("canGoBack", () => {
  it("is true only when the router's history index says there is an earlier page of the app", () => {
    expect(canGoBack({ idx: 1, key: "a" })).toBe(true);
    expect(canGoBack({ idx: 7 })).toBe(true);
  });
  it("is false on the entry the tab started with and on anything unexpected", () => {
    expect(canGoBack({ idx: 0 })).toBe(false);
    expect(canGoBack(null)).toBe(false);
    expect(canGoBack(undefined)).toBe(false);
    expect(canGoBack({})).toBe(false);
    expect(canGoBack({ idx: "3" })).toBe(false);
    expect(canGoBack({ idx: -1 })).toBe(false);
    expect(canGoBack("idx")).toBe(false);
  });
});

describe("languageName", () => {
  it("names a language in the interface language", () => {
    expect(languageName("es", "en")).toBe("Spanish");
    expect(languageName("es", "es")).toBe("español");
    expect(languageName("en", "es")).toBe("inglés");
    expect(languageName("pt", "en")).toBe("Portuguese");
  });
  it("shows the code itself when it is not a language code", () => {
    expect(languageName("not a code!", "en")).toBe("not a code!");
    expect(languageName("", "en")).toBe("");
  });
});

describe("mergeCloseMarks", () => {
  const m = (at: number, wire = false) => ({ at, wire });
  it("keeps marks that are apart and the order", () => {
    expect(mergeCloseMarks([m(0), m(30), m(100, true)])).toEqual([m(0), m(30), m(100, true)]);
  });
  it("merges marks closer than a dot into one, at their mean", () => {
    expect(mergeCloseMarks([m(0), m(1), m(2), m(50)])).toEqual([m(1), m(50)]);
  });
  it("is hollow only when every merged mark is a wire", () => {
    expect(mergeCloseMarks([m(10, true), m(11, true)])[0].wire).toBe(true);
    expect(mergeCloseMarks([m(10, true), m(11, false)])[0].wire).toBe(false);
  });
  it("sorts unsorted input and handles empty and null", () => {
    expect(mergeCloseMarks([m(50), m(0)]).map((x) => x.at)).toEqual([0, 50]);
    expect(mergeCloseMarks([])).toEqual([]);
    expect(mergeCloseMarks(null)).toEqual([]);
  });
});

describe("splitClaimTail", () => {
  it("splits the last word from the rest, keeping the space with the head", () => {
    expect(splitClaimTail("A strong quake struck the coast.")).toEqual(["A strong quake struck the ", "coast."]);
  });
  it("has no head for a single word", () => {
    expect(splitClaimTail("Quake.")).toEqual(["", "Quake."]);
  });
  it("does not pin a very long unbroken word, so it can still wrap", () => {
    const long = "x".repeat(60);
    expect(splitClaimTail(`See ${long}`)).toEqual([`See ${long}`, ""]);
  });
  it("ignores trailing white space", () => {
    expect(splitClaimTail("One two  ")).toEqual(["One ", "two  "]);
  });
});

describe("storyFacts", () => {
  const text = {
    outlets: (n: number) => (n === 1 ? "1 outlet" : `${n} outlets`),
    outletsIn: (outlets: string, place: string) => `${outlets} in ${place}`,
    countries: (n: number) => `${n} countries`,
    firstReported: (moment: string) => `first reported ${moment}`,
    republished: (distinct: string) => `${distinct}: repeated texts count once`,
    wire: (n: number) => `${n} used a wire`,
    distinct: (n: number) => (n === 1 ? "1 distinct source" : `${n} distinct sources`),
  };
  const base = { outlet_count: 10, independent_sources: 8, countries: ["CL", "AR", "ES"], first_published_at: "2026-12-19T05:44:00Z" };
  const moment = (ms: number) => `M${ms}`;
  it("says outlets, the countries by name, the first report and why distinct is lower", () => {
    expect(storyFacts(base, text, "en", moment)).toBe(
      `10 outlets in 3 countries (Chile, Argentina, and Spain), first reported M${Date.parse(base.first_published_at)}. 8 distinct sources: repeated texts count once.`,
    );
  });
  it("names a single country and does not repeat it as a count", () => {
    expect(storyFacts({ ...base, countries: ["CL"], outlet_count: 8 }, text, "en", moment)).toMatch(/^8 outlets in Chile, first reported M\d+\.$/);
  });
  it("states the wire difference only when it is greater than zero", () => {
    expect(storyFacts({ ...base, outlet_count: 8 }, text, "en", moment)).not.toContain("wire");
    expect(storyFacts({ ...base, outlet_count: 5, independent_sources: 8 }, text, "en", moment)).not.toContain("wire");
  });
  it("uses the interface language for the country names and the list", () => {
    expect(storyFacts({ ...base, countries: ["GB", "CL"] }, text, "es", moment)).toContain("2 countries (Reino Unido y Chile)");
  });
  it("leaves out what the API did not send", () => {
    expect(storyFacts({ ...base, countries: undefined }, text, "en", moment)).toMatch(/^10 outlets, first reported/);
    expect(storyFacts({ ...base, first_published_at: null }, text, "en", moment)).not.toContain("first reported");
    expect(storyFacts({ ...base, outlet_count: undefined, first_published_at: null, countries: [] }, text, "en", moment)).toBe("");
  });
  it("does not break on an unreadable date", () => {
    expect(storyFacts({ ...base, first_published_at: "not a date" }, text, "en", moment)).not.toContain("first reported");
  });
});

describe("staleHours", () => {
  const now = Date.parse("2026-12-22T12:00:00Z");
  const ago = (ms: number) => new Date(now - ms).toISOString();
  const H = 3_600_000;

  it("is null up to 9 hours and whole hours after", () => {
    expect(staleHours(ago(0), now)).toBeNull();
    expect(staleHours(ago(9 * H), now)).toBeNull();
    expect(staleHours(ago(9 * H + 1), now)).toBe(9);
    expect(staleHours(ago(10.9 * H), now)).toBe(10);
    expect(staleHours(ago(50 * H), now)).toBe(50);
  });

  it("reads the stamp as publish.py writes it (microseconds, +00:00)", () => {
    expect(staleHours("2026-12-22T01:00:00.123456+00:00", now)).toBe(10);
  });

  it("is null without a usable stamp, or for one in the future", () => {
    for (const stamp of [null, undefined, "", "not a date", ago(-H)]) expect(staleHours(stamp, now)).toBeNull();
  });
});

describe("audit M4 and I6", () => {
  it("names INT as international, in both languages", () => {
    expect(countryName("INT", "en")).toBe("International");
    expect(countryName("INT", "es")).toBe("Internacional");
  });

  it("draws one row per outlet, not per section feed, under the main feed's name when it is there", () => {
    const from = (id: number, source: string, name: string, outlet: string | null, hour: number): Article => ({
      ...art(id),
      published_at: `2026-12-09T0${hour}:00:00Z`,
      source: { ...art(id).source, id: source, name, outlet },
    });
    const rows = coverageOf([
      from(1, "bbc-world", "BBC World", "bbc", 1),
      from(2, "wire", "Wire", null, 2),
      from(3, "bbc", "BBC", null, 3),
    ])!.rows;
    expect(rows.map((r) => [r.source.id, r.source.name, r.dots.length])).toEqual([["bbc", "BBC", 2], ["wire", "Wire", 1]]);
  });
});

describe("storyFacts: the wire count is the API's own (I5)", () => {
  const text = {
    outlets: (n: number) => `${n} outlets`,
    outletsIn: (o: string, p: string) => `${o} in ${p}`,
    countries: (n: number) => `${n} countries`,
    firstReported: (m: string) => `first ${m}`,
    republished: (d: string) => `${d}: repeated texts count once`,
    wire: (n: number) => `${n} used a wire`,
    distinct: (n: number) => `${n} distinct`,
  };
  const facts = (distinct: number, wire?: number) =>
    storyFacts({ outlet_count: 7, independent_sources: distinct, wire_outlet_count: wire, first_published_at: null }, text, "en");

  it("says how many outlets used a wire only when the API counted some", () => {
    expect(facts(5, 3)).toBe("7 outlets. 5 distinct: 3 used a wire.");
    expect(facts(7, 1)).toBe("7 outlets. 1 used a wire.");
  });

  it("says only that repeated texts count once when the count is zero or missing", () => {
    for (const wire of [0, undefined]) {
      expect(facts(5, wire)).toBe("7 outlets. 5 distinct: repeated texts count once.");
      expect(facts(7, wire)).toBe("7 outlets.");
    }
  });
});
