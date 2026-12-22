import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { mockApi } from "./fixtures";

test.describe("T36 not found", () => {
  test.beforeEach(async ({ page }) => {
    await mockApi(page);
  });

  for (const path of ["/nothing-here", "/story/1/extra", "/digest/nope"]) {
    test(`an unknown address (${path}) says so, sets the title and offers the ways on`, async ({ page }) => {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1, name: "This page does not exist." })).toBeVisible();
      await expect(page).toHaveTitle("Page not found, NOW");
      const main = page.getByRole("main");
      await expect(main.getByRole("link", { name: "Read today's digest" })).toHaveAttribute("href", "/digest");
      await expect(main.getByRole("link", { name: "Go to Home" })).toHaveAttribute("href", "/");
      await expect(main.locator(".lost-line")).toHaveAttribute("aria-hidden", "true");
    });
  }

  for (const id of ["99", "abc"]) {
    test(`an unknown story (${id}) is the same state, with Back and no retry`, async ({ page }) => {
      await page.goto(`/story/${id}`);
      await expect(page.getByRole("heading", { level: 1, name: "This story does not exist." })).toBeVisible();
      await expect(page).toHaveTitle("Story not found, NOW");
      await expect(page.locator(".not-found .lost-line")).toBeVisible();
      await expect(page.getByRole("link", { name: "Back" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(0);
    });
  }

  test("a story that fails for another reason keeps the retry, not the not-found state", async ({ page }) => {
    await mockApi(page, { "/stories/1": () => ({ status: 500, body: { detail: "boom" } }) });
    await page.goto("/story/1");
    await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
    await expect(page.locator(".not-found")).toHaveCount(0);
    await expect(page).toHaveTitle("NOW");
  });

  test("the links lead on and the title follows", async ({ page }) => {
    await page.goto("/story/99");
    await page.getByRole("main").getByRole("link", { name: "Read today's digest" }).click();
    await expect(page).toHaveURL(/\/digest$/);
    await expect(page).toHaveTitle("Digest, NOW");
    await page.goto("/nothing-here");
    await page.getByRole("link", { name: "Go to Home" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "One story, every source." })).toBeVisible();
  });

  test("in Spanish", async ({ page }) => {
    await page.addInitScript(() => window.localStorage.setItem("now.interfaceLanguage", "es"));
    await page.goto("/nothing-here");
    await expect(page.getByRole("heading", { level: 1, name: "Esta página no existe." })).toBeVisible();
    await expect(page).toHaveTitle("Página no encontrada, NOW");
    await expect(page.getByRole("link", { name: "Ir al inicio" })).toBeVisible();
    await page.goto("/story/99");
    await expect(page.getByRole("heading", { level: 1, name: "Esta historia no existe." })).toBeVisible();
    await expect(page).toHaveTitle("Historia no encontrada, NOW");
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

  test("on a wide screen the story state sits in the reading column, under Back", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto("/story/99");
    const back = (await page.getByRole("link", { name: "Back" }).boundingBox())!;
    const box = (await page.locator(".not-found").boundingBox())!;
    expect(box.y).toBeGreaterThanOrEqual(back.y + back.height);
    expect(box.y - (back.y + back.height)).toBeLessThan(32);
    expect(Math.abs(box.x - back.x)).toBeLessThanOrEqual(5);
    expect(box.width).toBeLessThanOrEqual(38 * 16);
  });

  test("axe: no violations in both palettes", async ({ page }) => {
    for (const colorScheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme });
      for (const path of ["/nothing-here", "/story/99"]) {
        await page.goto(path);
        await expect(page.locator(".not-found")).toBeVisible();
        expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
      }
    }
  });
});
