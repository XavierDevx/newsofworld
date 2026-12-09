import { describe, expect, it } from "vitest";
import { citedSources, leadClaim, paragraphs, relativeTime, resolveLanguage } from "./lib";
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

describe("leadClaim and paragraphs", () => {
  it("picks the first supported claim", () => {
    const summary: Summary = {
      claims: [
        { text: "no", article_ids: [], supported: false, label: "no source" },
        { text: "yes", article_ids: [1], supported: true, label: null },
      ],
    };
    expect(leadClaim(summary)?.text).toBe("yes");
    expect(leadClaim(null)).toBeNull();
  });
  it("splits reader text into plain paragraphs", () => {
    expect(paragraphs("One  line.\n\n\nTwo <b>lines</b>.\n\n")).toEqual(["One line.", "Two <b>lines</b>."]);
  });
});
