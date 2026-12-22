// Task 34, T2: the story header says outlets, countries and when. Synthetic data only.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { detail, mockApi } from "./fixtures";

const es = (page: Page) => page.addInitScript(() => window.localStorage.setItem("now.interfaceLanguage", "es"));

test.describe("T2 story header", () => {
  const moment = (iso: string, lang: string) =>
    new Intl.DateTimeFormat(lang, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(iso));

  test("it gives the outlets, the countries by name, the first report and why distinct is fewer", async ({ page }) => {
    await mockApi(page);
    await page.goto("/story/1");
    const facts = page.locator(".story-top .facts");
    await expect(facts).toHaveText(
      `5 outlets in 3 countries (United Kingdom, Spain, and Chile), first reported ${moment(detail.first_published_at, "en")}. 3 distinct sources: repeated texts count once.`,
    );
    await expect(page.locator(".story-top .meta").first()).toHaveText(/3 distinct sources, updated 2 hours ago/);
  });

  test("in Spanish", async ({ page }) => {
    await es(page);
    await mockApi(page);
    await page.goto("/story/1");
    await expect(page.locator(".story-top .facts")).toHaveText(
      `5 medios en 3 países (Reino Unido, España y Chile), primer reporte ${moment(detail.first_published_at, "es")}. 3 fuentes distintas: los textos repetidos cuentan una vez.`,
    );
  });

  test("a story whose outlets are all distinct does not mention a wire, and one without the new fields still renders", async ({ page }) => {
    const plain = { ...detail, outlet_count: 3, independent_sources: 3, countries: ["CL"] };
    await mockApi(page, { "/stories/1": () => ({ status: 200, body: plain }) });
    await page.goto("/story/1");
    await expect(page.locator(".story-top .facts")).toHaveText(`3 outlets in Chile, first reported ${moment(detail.first_published_at, "en")}.`);
    const old = { ...detail, outlet_count: undefined, countries: undefined, first_published_at: null };
    await mockApi(page, { "/stories/1": () => ({ status: 200, body: old }) });
    await page.goto("/story/1");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.locator(".story-top .facts")).toHaveCount(0);
  });

  test("the header has nothing for axe to complain about and does not overflow a phone", async ({ page }) => {
    await mockApi(page);
    await page.setViewportSize({ width: 320, height: 800 });
    await page.goto("/story/1");
    await expect(page.locator(".story-top .facts")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
    expect(results.violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => v.id)).toEqual([]);
  });
});

