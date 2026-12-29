import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { mockNews } from "./news-fixtures";

test.describe("T36 not found", () => {
  test.beforeEach(async ({ page }) => {
    await mockNews(page);
  });

  for (const path of ["/nothing-here", "/story/1/extra", "/digest/nope"]) {
    test(`an unknown address (${path}) says so, sets the title and offers the ways on`, async ({ page }) => {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1, name: "This page does not exist." })).toBeVisible();
      await expect(page).toHaveTitle("Page not found, NOW");
      const main = page.getByRole("main");
      await expect(main.getByRole("link", { name: "Go to Home" })).toHaveAttribute("href", "/");
      await expect(main.locator(".lost-line")).toHaveAttribute("aria-hidden", "true");
    });
  }

  test("in Spanish", async ({ page }) => {
    await page.addInitScript(() => window.localStorage.setItem("now.interfaceLanguage", "es"));
    await page.goto("/nothing-here");
    await expect(page.getByRole("heading", { level: 1, name: "Esta página no existe." })).toBeVisible();
    await expect(page).toHaveTitle("Página no encontrada, NOW");
    await expect(page.getByRole("link", { name: "Ir al inicio" })).toBeVisible();
  });

  test("nothing moves, with or without reduced motion, and nothing overflows a narrow phone", async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 640 });
    for (const reducedMotion of ["no-preference", "reduce"] as const) {
      await page.emulateMedia({ reducedMotion });
      await page.goto("/nothing-here");
      await expect(page.locator(".not-found")).toBeVisible();
      expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
    }
  });

  test("axe: no violations in both palettes", async ({ page }) => {
    for (const colorScheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme });
      for (const path of ["/nothing-here"]) {
        await page.goto(path);
        await expect(page.locator(".not-found")).toBeVisible();
        expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
      }
    }
  });
});
