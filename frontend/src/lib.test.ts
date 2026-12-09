import { afterEach, describe, expect, it, vi } from "vitest";
import { citedSources, claimSources, paragraphs, parseSection, readStored, relativeTime, resolveLanguage, safeDecode, safeHttpUrl, SECTIONS, writeStored } from "./lib";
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
