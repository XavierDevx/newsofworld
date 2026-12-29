import { afterEach, describe, expect, it, vi } from "vitest";
import { loadNews, parseFilter } from "./news";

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
