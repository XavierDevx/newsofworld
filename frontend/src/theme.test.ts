import { describe, expect, it } from "vitest";
import { nextTheme, parseTheme } from "./theme";

// What touches <html>, the browser bar colour and localStorage is tested in the browser (tests/app.spec.ts).
describe("theme", () => {
  it("accepts the three choices and falls back to the system for anything else", () => {
    for (const t of ["system", "light", "dark"]) expect(parseTheme(t)).toBe(t);
    for (const bad of [null, "", "Dark", "auto", "__proto__", "constructor"]) expect(parseTheme(bad)).toBe("system");
  });

  it("cycles system, light, dark and back", () => {
    expect(nextTheme("system")).toBe("light");
    expect(nextTheme("light")).toBe("dark");
    expect(nextTheme("dark")).toBe("system");
  });
});
