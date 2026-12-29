// What the final review of the entry screen found, and audit findings that had lost their test.
import { expect, test, type Page } from "@playwright/test";
import { mockContext } from "./context-fixtures";
import { mockNews, row, sources } from "./news-fixtures";

test.beforeEach(async ({ page }) => {
  await mockContext(page);
  await mockNews(page);
});

const status = (page: Page, value: unknown) =>
  page.route("**/news/status.json", (route) => (value ? route.fulfill({ json: value }) : route.fulfill({ status: 500 })));
const end = (page: Page) => page.locator("main .end");

test("typing in the search box never loses a letter, with a full week loaded on a slow phone", async ({ page }) => {
  const all = ["chile", "mundo", "tecnologia", "salud", "deporte", "cine-tv", "videojuegos", "economia"];
  const rows = all.flatMap((c) =>
    Array.from({ length: 200 }, (_, n) => ({
      ...row((n % 100) + 1, c),
      url: `https://outlet.example/${c}/${n}`,
      extract: "headline chile economy report of the day",
    })),
  );
  await mockNews(page, { rows });
  await page.goto("/");
  await (await page.context().newCDPSession(page)).send("Emulation.setCPUThrottlingRate", { rate: 6 });
  const box = page.getByRole("searchbox");
  await box.click();
  await page.waitForLoadState("networkidle");
  await box.pressSequentially("headline chile economy report", { delay: 60 });
  await expect(box).toHaveValue("headline chile economy report");
  await expect(page).toHaveURL(/q=headline\+chile\+economy\+report$/);
});

test("back from another screen restores what had been searched", async ({ page }) => {
  await page.goto("/?q=harbour");
  await page.getByRole("link", { name: "Settings" }).click();
  await page.goBack();
  await expect(page.getByRole("searchbox")).toHaveValue("harbour");
  await page.getByRole("link", { name: "NOW" }).click();
  await expect(page.getByRole("searchbox")).toHaveValue("");
});

test("on the event line the facts are solid and the gap dashed", async ({ page }) => {
  await page.goto("/");
  const line = page.locator(".event-line");
  await expect(line).toHaveCSS("border-top-style", "none");
  await expect(line).toHaveCSS("column-gap", "normal");
  await expect(line.locator(".event-gap").first()).toHaveCSS("border-top-style", "dashed");
  await expect(line.locator("li").first()).toHaveCSS("border-top-style", "solid");
});

test("the end of the list says only what is known", async ({ page }) => {
  await page.goto("/");
  await expect(end(page)).toHaveText("That is everything from the last 7 days.");
  await mockNews(page, { failed: ["harbour-post", "other"] });
  await page.goto("/");
  await expect(end(page)).toHaveText("2 feeds were not reached in the last update. See which");
  await end(page).getByRole("link").click();
  await expect(page).toHaveURL(/\/sources$/);
  await mockNews(page, { rows: Array.from({ length: 100 }, (_, n) => row(n + 1)) });
  await page.goto("/");
  await expect(end(page)).toHaveText("Only the newest 100 are listed.");
});

test("an old publication is called old, and nothing older than seven days is shown", async ({ page }) => {
  await mockNews(page, { rows: [row(2), row(24 * 8)] });
  await status(page, { at: new Date(Date.now() - 20 * 3_600_000).toISOString(), feeds: 3, failed: [] });
  await page.goto("/");
  await expect(page.locator(".news > li")).toHaveCount(1);
  await expect(page.getByText("The news has not been updated for a while.")).toBeVisible();
});

test("an unknown update time is said, and nothing claims the list is complete", async ({ page }) => {
  await status(page, null);
  await page.goto("/");
  await expect(page.getByText("The time of the last update is not known.")).toBeVisible();
  await expect(end(page)).toHaveCount(0);
});

test("search says when outlet names or a dossier could not be searched", async ({ page }) => {
  await page.route("**/sources.json", (route) => route.fulfill({ status: 500 }));
  await page.route("**/context/harbour.json", (route) => route.fulfill({ contentType: "text/html", body: "<!doctype html>" }));
  await page.goto("/?q=harbour");
  await expect(page.locator(".state.error")).toContainText("Events");
  await expect(page.locator(".state.error")).toContainText("Outlet names");
});

test("a browser without AbortSignal.any still gets the news", async ({ page }) => {
  await page.addInitScript(() => Reflect.deleteProperty(AbortSignal, "any"));
  await page.goto("/");
  await expect(page.locator(".news > li").first()).toBeVisible();
});

test("a server error is told apart from being offline", async ({ page, context }) => {
  await mockNews(page, { broken: ["latest", "chile"] });
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("The news service is not answering");
  await context.setOffline(true);
  await page.getByRole("navigation", { name: "Categories" }).getByRole("link", { name: "Chile" }).click();
  await expect(page.getByRole("alert")).toContainText("offline");
});

test("try again keeps the focus where the result appears", async ({ page }) => {
  await mockNews(page, { broken: ["latest"] });
  await page.goto("/");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.locator("#content")).toBeFocused();
});

test("coming back after 15 minutes loads the news again, and a failure keeps the rows", async ({ page }) => {
  await page.clock.install();
  let asked = 0;
  await page.route("**/news/latest.json", (route) =>
    ++asked < 3 ? route.fulfill({ json: [{ ...row(1), title: `Load ${asked}` }] }) : route.fulfill({ status: 500 }),
  );
  await page.goto("/");
  const back = () => page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await expect(page.getByRole("link", { name: "Load 1" })).toBeVisible();
  await page.clock.fastForward("16:00");
  await back();
  await expect(page.getByRole("link", { name: "Load 2" })).toBeVisible();
  await page.clock.fastForward("16:00");
  await back();
  await expect.poll(() => asked).toBe(3);
  await expect(page.getByRole("link", { name: "Load 2" })).toBeVisible();
});

test("a profile asked for by address gets the focus, below the header", async ({ page }) => {
  await page.goto("/sources#harbour-post");
  await expect(page.locator("h2#harbour-post")).toBeFocused();
  const head = (await page.locator(".header").boundingBox())!;
  expect((await page.locator("h2#harbour-post").boundingBox())!.y).toBeGreaterThanOrEqual(head.y + head.height);
});

test("an international source is not given a country code", async ({ page }) => {
  await page.route("**/sources.json", (route) => route.fulfill({ json: [{ ...sources[0], country: "INT" }] }));
  await page.goto("/sources");
  await expect(page.locator(".profile dd").first()).toHaveText("International");
});

test("Shift+Tab never leaves a row under the header", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 500 });
  await page.goto("/");
  await page.locator(".news h2 a").last().focus();
  for (let i = 0; i < 20; i++) {
    await page.keyboard.press("Shift+Tab");
    const [top, head] = await page.evaluate(() => [
      document.activeElement!.getBoundingClientRect().top,
      document.querySelector(".header")!.getBoundingClientRect().bottom,
    ]);
    expect(top).toBeGreaterThanOrEqual(head);
  }
});

test("a script that fails to load leaves advice on the page", async ({ page }) => {
  await page.route("**/assets/*.js", (route) => route.abort());
  await page.goto("/");
  await expect(page.locator(".splash-slow")).toBeVisible({ timeout: 20_000 });
});

test("a dossier the page cannot draw shows the error screen, not a blank one", async ({ page }) => {
  await page.route("**/context/harbour.json", (route) => route.fulfill({ json: { id: "harbour" } }));
  await page.goto("/context/harbour");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
});

test("opening the news sends nothing to the weather service", async ({ page }) => {
  await page.addInitScript(() =>
    window.localStorage.setItem("now.place", JSON.stringify({ name: "Santiago", lat: -33.45, lon: -70.66 })),
  );
  const asked: string[] = [];
  page.on("request", (request) => asked.push(new URL(request.url()).hostname));
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  expect(asked.filter((h) => h !== "127.0.0.1")).toEqual([]);
});

test("each excerpt button says which headline it is about", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".news-more").first()).toHaveAccessibleDescription("Headline chile 1");
});

test("the header lines up with the page on a wide screen", async ({ page }) => {
  await page.setViewportSize({ width: 1600, height: 900 });
  await page.goto("/");
  const inner = (await page.locator(".header-inner").boundingBox())!;
  const main = (await page.locator("main").boundingBox())!;
  expect(Math.abs(inner.x - main.x)).toBeLessThan(2);
});

test("a missing script is never stored as the app", async ({ page }) => {
  await page.goto("/");
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload();
  const stored = await page.evaluate(async () => {
    await fetch("/assets/index-gone.js"); // the test server, like the host, answers with the app
    await new Promise((r) => setTimeout(r, 200));
    return !!(await caches.match("/assets/index-gone.js"));
  });
  expect(stored).toBe(false);
});
