import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { mockApi } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await mockApi(page);
});

test("today shows the stories and the end-of-digest marker", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "Digest" })).toBeVisible();
  await expect(page.getByRole("link", { name: /Quake hits the coast/ }).first()).toBeVisible();
  await expect(page.getByText("3 independent sources, 2 hours ago")).toBeVisible();
  await expect(page.getByText("That is everything for the last 24 hours.")).toBeVisible();
  // the lead of a story with a summary is its first supported claim
  await expect(page.getByText("A strong quake struck the coast.").first()).toBeVisible();
});

test("every claim links to a source article or says no source", async ({ page }) => {
  await page.goto("/story/1");
  const claims = page.getByTestId("claims").locator("p.read");
  await expect(claims).toHaveCount(3);

  const first = claims.nth(0);
  const markers = first.locator("a.marker");
  await expect(markers).toHaveCount(2);
  await expect(markers.nth(0)).toHaveText("[1]");
  await expect(markers.nth(0)).toHaveAttribute("href", "https://news.example/2"); // numbered by first citation
  await expect(markers.nth(0)).toHaveAttribute("aria-label", /Source 1: Paper Two, Un sismo/);

  await expect(claims.nth(1).locator("a.marker")).toHaveText("[3]");
  await expect(claims.nth(2).locator("a.marker")).toHaveCount(0);
  await expect(claims.nth(2).getByText("no source")).toBeVisible();

  // the panel lists the cited articles under their numbers, the rest apart
  const panel = page.getByRole("region", { name: "Sources" });
  await expect(panel.getByRole("link", { name: "Un sismo sacude la costa" })).toHaveAttribute("lang", "es");
  await expect(page.getByRole("region", { name: "Other coverage" }).getByText("Unrelated coverage")).toBeVisible();
});

test("a reader-enabled source offers reading here and link_only does not", async ({ page }) => {
  await page.goto("/story/1");
  await expect(page.getByRole("link", { name: "Read here" })).toHaveCount(1);
  await page.getByRole("link", { name: "Read here" }).click();
  await expect(page).toHaveURL(/\/read\?url=/);
  await expect(page.getByRole("heading", { name: "Open article" })).toBeVisible();
  await expect(page.getByText("Shown on demand and not stored.")).toBeVisible();
  // text is rendered as text, never as markup
  await expect(page.getByText("Second <b>paragraph</b>.")).toBeVisible();
});

test("reader shows a refusal and the original link for a link_only source", async ({ page }) => {
  await mockApi(page, { "/read": () => ({ status: 403, body: { detail: { reason: "source wire is link_only", original_url: "https://news.example/1" } } }) });
  await page.goto("/read?url=https%3A%2F%2Fnews.example%2F1");
  await expect(page.getByText("This source does not allow reading here.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Open the original" })).toHaveAttribute("href", "https://news.example/1");
});

test("sources show profiles with provenance and no score", async ({ page }) => {
  await page.goto("/sources");
  await expect(page.getByRole("heading", { name: "Wire One" })).toBeVisible();
  await expect(page.getByText("Fixture provenance").first()).toBeVisible();
  await expect(page.getByText("No editorial profile yet.")).toBeVisible();
  await expect(page.getByText(/\b(left|right)\b/i)).toHaveCount(0); // no left-right placement
  await expect(page.getByText("There is no score.")).toBeVisible();
});

test("errors say what happened and offer a retry", async ({ page }) => {
  let fail = true;
  await mockApi(page, { "/digest": () => (fail ? { status: 500, body: {} } : { status: 200, body: { stories: [], end: true } }) });
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("Could not load this page. Try again.");
  fail = false;
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("No stories in this period. Check again later.")).toBeVisible();
});

test("an unknown story says so", async ({ page }) => {
  await page.goto("/story/99");
  await expect(page.getByText("This story does not exist.")).toBeVisible();
});

test("the interface language is switchable and stored, and the lang attribute follows it", async ({ page }) => {
  await page.goto("/settings");
  await page.getByLabel("Español").check();
  await expect(page.getByRole("heading", { name: "Ajustes" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "es");
  await page.getByRole("link", { name: "Resumen" }).click();
  await expect(page.getByText("3 fuentes independientes, hace 2 horas")).toBeVisible();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "es"); // stored on the device
  await page.goto("/story/1");
  await expect(page.getByText("sin fuente")).toBeVisible();
  await expect(page.getByText("Por ahora los resúmenes están en inglés.")).toBeVisible();
});

test("the browser language is the default interface language", async ({ browser }) => {
  const context = await browser.newContext({ locale: "es-CL" });
  const page = await context.newPage();
  await mockApi(page);
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "Resumen" })).toBeVisible();
  await context.close();
});

test("nothing leaves the page except the API", async ({ page }) => {
  const foreign: string[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.hostname !== "127.0.0.1") foreign.push(request.url());
  });
  for (const path of ["/", "/stories", "/story/1", "/sources", "/settings"]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
  }
  expect(foreign).toEqual([]);
});

test("keyboard: skip link and visible focus", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#content")).toBeFocused();
});

for (const scheme of ["light", "dark"] as const) {
  for (const locale of ["en-US", "es-CL"]) {
    test(`axe: no serious violations on every screen (${scheme}, ${locale})`, async ({ browser }) => {
      const context = await browser.newContext({ colorScheme: scheme, locale });
      const page = await context.newPage();
      await mockApi(page);
      for (const path of ["/", "/stories", "/story/1", "/sources", "/settings", "/read?url=https%3A%2F%2Fnews.example%2F3", "/story/99"]) {
        await page.goto(path);
        await page.waitForLoadState("networkidle");
        const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
        const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
        expect(serious.map((v) => `${path}: ${v.id}`), JSON.stringify(serious.map((v) => v.nodes.map((n) => n.html)))).toEqual([]);
      }
      await context.close();
    });
  }
}

test("the palettes follow the system setting", async ({ browser }) => {
  for (const [scheme, expected] of [["light", "rgb(242, 237, 224)"], ["dark", "rgb(30, 30, 30)"]] as const) {
    const context = await browser.newContext({ colorScheme: scheme });
    const page = await context.newPage();
    await mockApi(page);
    await page.goto("/");
    await expect(page.locator("body")).toHaveCSS("background-color", expected);
    await context.close();
  }
});
