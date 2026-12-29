import { afterEach, describe, expect, it, vi } from "vitest";
import type { Dossier } from "./context";
import { loadNews, matches, parseFilter, search } from "./news";

const signal = new AbortController().signal;
const answer = (body: string, type: string) =>
  vi.stubGlobal("fetch", async () => new Response(body, { headers: { "content-type": type } }));

afterEach(() => vi.unstubAllGlobals());

describe("parseFilter", () => {
  it("accepts the categories and events, and reads anything else as everything", () => {
    expect(parseFilter("cine-tv")).toBe("cine-tv");
    expect(parseFilter("eventos")).toBe("eventos");
    expect(parseFilter("../x")).toBe("all");
    expect(parseFilter(null)).toBe("all");
  });
});

describe("loadNews", () => {
  it("treats the app's own page in place of a file as a failure, never as no news", async () => {
    answer("<!doctype html>", "text/html");
    await expect(loadNews("chile", signal)).rejects.toThrow("chile");
  });

  it("returns the rows of the file", async () => {
    answer("[]", "application/json");
    await expect(loadNews("latest", signal)).resolves.toEqual([]);
  });
});

describe("matches", () => {
  it("ignores case and accents, and wants every word", () => {
    expect(matches("Economía y bolsa", "economia")).toBe(true);
    expect(matches("Economía y bolsa", "BOLSA econo")).toBe(true);
    expect(matches("Economía y bolsa", "bolsa cobre")).toBe(false);
    expect(matches("anything", "   ")).toBe(false);
  });
});

describe("search", () => {
  const item = { url: "u", title: "A title", source: "hp", language: "en", category: "mundo" as const, published: "", extract: "about copper" };
  const dossier = {
    title: { es: "El puerto", en: "The harbour" },
    events: [{ id: "a", line: { es: "Huelga de estibadores", en: "Dockers strike" } }],
  } as unknown as Dossier;

  it("looks at titles, excerpts, outlet names, event titles and facts", () => {
    const names = new Map([["hp", "Harbour Post"]]);
    expect(search("copper", [item], names, [dossier]).news).toEqual([item]);
    expect(search("harbour post", [item], names, [dossier]).news).toEqual([item]);
    expect(search("puerto", [item], names, [dossier]).events).toEqual([dossier]);
    expect(search("strike", [item], names, [dossier]).facts.map((f) => f.event.id)).toEqual(["a"]);
  });
});
