import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { dossier, mockContext } from "./context-fixtures";
import { mockNews } from "./news-fixtures";

const rows = (page: Page) => page.locator(".news > li");

async function inViewport(page: Page, height: number) {
  const bottoms = await rows(page).evaluateAll((items) => items.map((i) => i.getBoundingClientRect().bottom));
  return bottoms.filter((b) => b <= height).length;
}

test.describe("the entry screen: news", () => {
  test.beforeEach(async ({ page }) => {
    await mockContext(page, []);
    await mockNews(page);
  });

  test("ten rows are visible without scrolling on a wide screen", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await expect(rows(page)).toHaveCount(25);
    expect(await inViewport(page, 900)).toBeGreaterThanOrEqual(10);
  });

  test("a category filter is an address that survives a reload", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("navigation", { name: "Categories" }).getByRole("link", { name: "Chile" }).click();
    await expect(page).toHaveURL(/\/\?c=chile$/);
    await expect(rows(page)).toHaveCount(13);
    await expect(page.getByText(/Headline mundo/)).toHaveCount(0);
    await page.reload();
    await expect(rows(page)).toHaveCount(13);
    await expect(page.getByRole("link", { name: "Chile", exact: true })).toHaveAttribute("aria-current", "page");
  });

  test("an excerpt opens under its row, and a title links out", async ({ page }) => {
    await page.goto("/");
    const first = rows(page).first();
    const button = first.getByRole("button", { name: "Excerpt" });
    await expect(button).toHaveAttribute("aria-expanded", "false");
    await button.click();
    await expect(button).toHaveAttribute("aria-expanded", "true");
    await expect(first).toContainText("Excerpt of chile 1");
    const link = first.getByRole("link", { name: "Headline chile 1" });
    await expect(link).toHaveAttribute("href", "https://outlet.example/chile/1");
    await expect(link).toHaveAttribute("rel", "noopener noreferrer");
    await expect(first).toContainText("The Harbour Post");
  });

  test("headlines are set in the reading serif, with section and outlet above them", async ({ page }) => {
    await page.goto("/");
    const first = rows(page).first();
    const title = first.getByRole("heading", { level: 2 });
    await expect(title).toHaveCSS("font-family", /^"?Newsreader Variable/);
    // polled: the style applies before the font file has arrived
    await expect.poll(() => page.evaluate(() => document.fonts.check('550 19px "Newsreader Variable"'))).toBe(true);
    const top = async (l: ReturnType<typeof first.locator>) => (await l.boundingBox())!.y;
    expect(await top(first.locator(".news-meta"))).toBeLessThan(await top(title));
    // the excerpt button stays after the title, in reading and focus order as on screen
    expect(await top(title)).toBeLessThan(await top(first.getByRole("button", { name: "Excerpt" })));
    await first.getByRole("link").focus();
    await page.keyboard.press("Tab");
    await expect(first.getByRole("button", { name: "Excerpt" })).toBeFocused();
  });

  test("the category filters are plain small capitals, the current one underlined", async ({ page }) => {
    await page.goto("/?c=chile");
    const links = page.getByRole("navigation", { name: "Categories" }).getByRole("link");
    for (const link of await links.all()) {
      await expect(link).toHaveCSS("border-top-width", "0px");
      await expect(link).toHaveCSS("text-transform", "uppercase");
      const box = (await link.boundingBox())!;
      expect(Math.min(box.width, box.height)).toBeGreaterThanOrEqual(44);
    }
    await expect(page.getByRole("link", { name: "Chile", exact: true })).not.toHaveCSS("box-shadow", "none");
    await expect(page.getByRole("link", { name: "World", exact: true })).toHaveCSS("box-shadow", "none");
  });

  test("a row in another language says which", async ({ page }) => {
    await page.goto("/?c=chile");
    await expect(rows(page).filter({ hasText: "Headline chile 30" }).locator(".news-lang")).toHaveText("es");
    await expect(rows(page).first().locator(".news-lang")).toHaveCount(0);
  });

  test("the list says when it was updated and where it ends", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByText("Updated 1 hour ago")).toBeVisible();
    await expect(page.getByText("That is everything from the last 7 days.")).toBeVisible();
  });

  test("a category that fails to load says so, not 'no news', and can be retried", async ({ page }) => {
    await mockNews(page, { broken: ["chile"] });
    await page.goto("/?c=chile");
    await expect(page.getByRole("alert")).toContainText("Could not load the news.");
    await expect(page.getByText(/No news/)).toHaveCount(0);
    await mockNews(page);
    await page.getByRole("button", { name: "Try again" }).click();
    await expect(rows(page)).toHaveCount(13);
  });

  test("an empty category says there is no news", async ({ page }) => {
    await page.goto("/?c=deporte");
    await expect(page.getByText("No news in the last 7 days.")).toBeVisible();
  });

  test("events lists the dossiers", async ({ page }) => {
    await mockContext(page);
    await page.goto("/?c=eventos");
    await expect(page.getByRole("main").getByRole("link", { name: "The harbour closes" })).toHaveAttribute("href", "/context/harbour");
  });

  for (const scheme of ["light", "dark"] as const) {
    test(`a phone fits it, ${scheme}, and it passes axe`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: scheme });
      await page.setViewportSize({ width: 360, height: 740 });
      await page.goto("/");
      await expect(rows(page).first()).toBeVisible();
      expect(await inViewport(page, 740)).toBeGreaterThanOrEqual(1);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
      await rows(page).first().getByRole("button", { name: "Excerpt" }).click();
      expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
    });
  }
});

const older = { ...dossier, id: "bridge", title: { es: "El puente", en: "The bridge" }, as_of: "2026-12-01" };

test.describe("the entry screen: event block and search", () => {
  test.beforeEach(async ({ page }) => {
    await mockContext(page, [older, dossier]);
    await mockNews(page);
  });
  const block = (page: Page) => page.locator(".event-strip");

  test("the newest dossier is on top: first fact and last fact, with ten rows still in view", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await expect(block(page).getByRole("heading", { name: "The harbour closes" })).toBeVisible();
    for (const text of ["May 2015", "Fact old", "28 December 2026", "Fact today"])
      await expect(block(page).getByText(text)).toBeVisible();
    await expect(block(page).getByText("Nothing gathered in between")).toHaveCount(0);
    await expect(block(page).locator(".event-line li")).toHaveCount(2);
    await expect(rows(page)).toHaveCount(25);
    expect(await inViewport(page, 900)).toBeGreaterThanOrEqual(10);
  });

  test("on a phone the line keeps only the two dates, and the first news is still on screen", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await page.goto("/");
    await expect(block(page).getByText("May 2015")).toBeVisible();
    // kept for screen readers, drawn in a pixel
    expect((await block(page).getByText("Fact old").boundingBox())!.width).toBeLessThanOrEqual(1);
    expect(await inViewport(page, 740)).toBeGreaterThanOrEqual(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  });

  test("it opens in place with every fact and the chosen one's sources", async ({ page }) => {
    await page.goto("/");
    const button = block(page).getByRole("button", { name: "See how we got here" });
    await expect(button).toHaveAttribute("aria-expanded", "false");
    // an action reads as text in the reading serif, not as a box
    await button.hover();
    await expect(button).toHaveCSS("border-top-width", "0px");
    await expect(button).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
    await expect(button).toHaveCSS("font-style", "italic");
    await expect(button).toHaveCSS("text-decoration-line", "underline");
    await button.click();
    await expect(button).toHaveAttribute("aria-expanded", "true");
    await expect(block(page).getByRole("button", { name: /Fact mid/ })).toBeVisible();
    await expect(block(page).getByRole("link", { name: /The current headline/ })).toBeVisible();
    await block(page).getByRole("button", { name: /Fact mid/ }).click();
    await expect(block(page).getByRole("link", { name: /Outlet E2/ })).toBeVisible();
    await expect(block(page).getByRole("link", { name: "Full page" })).toHaveAttribute("href", "/context/harbour");
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  });

  test("no dossier, or one that fails to load, leaves no frame and keeps the news", async ({ page }) => {
    await mockContext(page, []);
    await page.goto("/");
    await expect(rows(page)).toHaveCount(25);
    await expect(block(page)).toHaveCount(0);
    await page.route("**/context/*.json", (route) => route.fulfill({ status: 500, body: "" }));
    await page.reload();
    await expect(rows(page)).toHaveCount(25);
    await expect(block(page)).toHaveCount(0);
    await expect(page.getByRole("alert")).toHaveCount(0);
  });

  test("search finds news, events and facts, says what it searched and lives in the address", async ({ page }) => {
    const asked: string[] = [];
    page.on("request", (r) => asked.push(new URL(r.url()).pathname));
    await page.goto("/");
    await expect(rows(page)).toHaveCount(25);
    expect(asked).not.toContain("/news/economia.json");
    const box = page.getByRole("searchbox", { name: "Search" });
    await box.focus();
    await expect.poll(() => asked).toContain("/news/economia.json");
    await box.fill("chile 3");
    await expect(page).toHaveURL(/q=chile\+3|q=chile%203/);
    await expect(rows(page).filter({ hasText: "Headline chile 3" }).first()).toBeVisible();
    await expect(page.getByText(/^Searched titles, excerpts, outlet names, event titles and facts/)).toBeVisible();
    await box.fill("fact mid");
    await expect(page.locator(`main a[href="/context/harbour"]`, { hasText: "Fact mid" })).toBeVisible();
    await box.fill("zzzz");
    await expect(page.getByText("Nothing matches.")).toBeVisible();
    await box.fill("");
    await expect(rows(page)).toHaveCount(25);
  });

  test("a file the search could not read is named", async ({ page }) => {
    await mockNews(page, { broken: ["economia"] });
    await page.goto("/?q=headline");
    await expect(page.getByRole("searchbox", { name: "Search" })).toHaveValue("headline");
    await expect(page.getByText("Not searched, they could not be loaded: Economy.")).toBeVisible();
    await expect(rows(page)).toHaveCount(25);
  });
});

test.describe("the header, the old addresses and what is left", () => {
  test.beforeEach(async ({ page }) => {
    await mockContext(page);
    await mockNews(page, { failed: ["harbour-post"] });
  });

  for (const [from, to] of [
    ["/context", "/?c=eventos"],
    ["/digest", "/"],
    ["/stories", "/"],
    ["/story/12", "/"],
    ["/read?url=https%3A%2F%2Fnews.example%2F3", "/"],
  ]) {
    test(`the old address ${from} lands on ${to}`, async ({ page }) => {
      await page.goto(from!);
      await expect.poll(() => new URL(page.url()).pathname + new URL(page.url()).search).toBe(to);
    });
  }

  test("the header has no page names and fits one row on a phone, in Spanish", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await page.goto("/");
    await page.getByRole("button", { name: "Cambiar a español" }).click();
    await expect(page.getByRole("searchbox", { name: "Buscar" })).toBeVisible();
    const header = page.locator(".header");
    await expect(header.getByRole("link", { name: "Ajustes" })).toBeVisible();
    await expect(header.getByRole("link")).toHaveCount(2); // the logo and settings
    expect((await header.boundingBox())!.height).toBeLessThanOrEqual(64);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
    await expect(page.getByRole("button", { name: "Switch to English" })).toBeVisible();
  });

  test("no screen asks the old API for anything", async ({ page }) => {
    const asked: string[] = [];
    page.on("request", (r) => asked.push(new URL(r.url()).pathname));
    for (const path of ["/", "/sources", "/settings", "/context/harbour"]) {
      await page.goto(path);
      await expect(page.getByRole("main").getByRole("heading").first()).toBeVisible();
      await page.waitForLoadState("networkidle");
    }
    expect(asked.filter((p) => p.startsWith("/api"))).toEqual([]);
  });

  test("sources shows each profile and names the feeds that failed", async ({ page }) => {
    await page.goto("/sources");
    const profile = page.getByRole("region", { name: "The Harbour Post" });
    await expect(profile).toContainText("A family");
    await expect(profile).toContainText("test");
    await expect(page.getByText("Not reached in the last update: The Harbour Post.")).toBeVisible();
  });

  test("settings holds the language, the weather and what this is", async ({ page }) => {
    await page.goto("/settings");
    await expect(page.getByRole("group", { name: "Interface language" })).toBeVisible();
    await expect(page.getByRole("group", { name: /summar/i })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Add weather" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "About" })).toBeVisible();
    await expect(page.getByRole("main").getByRole("link", { name: "All sources and their profiles" })).toHaveAttribute("href", "/sources");
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  });
});
