import { afterEach, describe, expect, it, vi } from "vitest";
import { canGoBack, countryName, languageName, readStored, relativeTime, resolveLanguage, safeDecode, safeHttpUrl, writeStored } from "./lib";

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
