// Task 36 audit, the front-end findings (docs/tasks/task-36-audit.md).
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { card, detail, mockApi } from "./fixtures";

const DOWN = "The news service is not answering.";
const ok = (body: unknown) => ({ status: 200, body });

test.describe("I7: the API is down or slow", () => {
  for (const status of [502, 503, 504]) {
    test(`a ${status} blames the service, not the visitor's connection`, async ({ page }) => {
      await mockApi(page, { "/digest": () => ({ status, body: {} }), "/sources": () => ({ status, body: {} }), "/stories/1": () => ({ status, body: {} }) });
      await page.goto("/digest");
      await expect(page.getByRole("alert")).toContainText(DOWN);
      await page.goto("/story/1");
      await expect(page.getByRole("heading", { level: 1, name: DOWN })).toBeVisible();
      await page.goto("/");
      await expect(page.locator(".home-stories [role=alert]")).toContainText(`Could not load today's stories. ${DOWN}`);
      await expect(page.locator(".home-sources [role=alert]")).toContainText(`Could not load the sources summary. ${DOWN}`);
      await expect(page.getByText("Check your connection")).toHaveCount(0);
    });
  }

  test("a 404 that is not the API's own answer is not 'no such story'", async ({ page }) => {
    await mockApi(page);
    await page.route("**/api/**", (route) => route.fulfill({ status: 404, contentType: "text/html", body: "<h1>no such site</h1>" }));
    await page.goto("/story/1");
    await expect(page.getByRole("heading", { level: 1, name: DOWN })).toBeVisible();
    await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
    await expect(page.locator(".not-found")).toHaveCount(0);
  });

  test("the API's own 'story has no articles' is still not found", async ({ page }) => {
    await mockApi(page, { "/stories/1": () => ({ status: 404, body: { detail: "story has no articles" } }) });
    await page.goto("/story/1");
    await expect(page.getByRole("heading", { level: 1, name: "This story does not exist." })).toBeVisible();
  });

  for (const path of ["/digest", "/story/1"]) {
    test(`an API that never answers is given up on after about 15 seconds (${path})`, async ({ page }) => {
      await page.clock.install();
      await mockApi(page);
      await page.route("**/api/**", () => new Promise(() => {}));
      await page.goto(path);
      await expect(page.getByRole("status").filter({ hasText: "Loading" })).toBeVisible();
      await page.clock.runFor(10_000);
      await expect(page.getByRole("alert")).toHaveCount(0);
      await page.clock.runFor(6_000);
      await expect(page.getByRole("alert")).toContainText(DOWN);
    });
  }

  test("offline says so", async ({ page, context }) => {
    await mockApi(page);
    await page.goto("/settings");
    await context.setOffline(true);
    await page.route("**/api/**", (route) => route.abort("internetdisconnected")); // the mock would answer offline
    await page.getByRole("link", { name: "Digest" }).click();
    await expect(page.getByRole("alert")).toContainText("You are offline. Check your connection.");
  });

  test("an empty Today or Latest points to the Week, keeping the section", async ({ page }) => {
    await mockApi(page, { "/digest": () => ok({ stories: [], end: true }) });
    await page.goto("/digest?s=chile&v=latest");
    await page.getByRole("link", { name: "See the last 7 days" }).click();
    await expect(page).toHaveURL(/\/digest\?s=chile&v=week$/);
    await page.goto("/");
    await expect(page.locator(".home-stories").getByRole("link", { name: "See the last 7 days" })).toHaveAttribute("href", "/digest?v=week");
  });

  test("an empty Week offers no link to itself", async ({ page }) => {
    await mockApi(page, { "/stories": () => ok({ stories: [], end: true }) });
    await page.goto("/digest?v=week");
    await expect(page.getByText("No stories in this period.")).toBeVisible();
    await expect(page.getByRole("link", { name: "See the last 7 days" })).toHaveCount(0);
  });
});

test.describe("I8: a tab left open", () => {
  const back = (page: Page) => page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  const count = async (page: Page, pattern: RegExp) => {
    const seen = { n: 0 };
    page.on("request", (r) => void (pattern.test(new URL(r.url()).pathname) && seen.n++));
    return seen;
  };

  for (const [path, api] of [["/digest", /^\/api\/digest$/], ["/", /^\/api\/digest$/], ["/story/1", /^\/api\/stories\/1$/]] as const) {
    test(`loads again on return after 15 minutes, not before (${path})`, async ({ page }) => {
      await page.clock.install();
      await mockApi(page);
      const seen = await count(page, api);
      await page.goto(path);
      await expect(page.getByText(/2 hours ago/).first()).toBeVisible();
      await page.clock.fastForward("05:00");
      await back(page);
      expect(seen.n).toBe(1);
      await page.clock.fastForward("23:00:00");
      await back(page);
      await expect.poll(() => seen.n).toBe(2);
      // the ages are recomputed: what was 2 hours old is now a day old
      await expect(page.getByText(/yesterday|1 day ago/).first()).toBeVisible();
      await expect(page.getByText(/2 hours ago/)).toHaveCount(0);
    });
  }

  test("a failed reload keeps what was on screen", async ({ page }) => {
    await page.clock.install();
    let fail = false;
    await mockApi(page, { "/digest": () => (fail ? { status: 502, body: {} } : ok({ stories: [card(1, true)], end: true })) });
    await page.goto("/digest");
    await expect(page.locator("a.item")).toHaveCount(1);
    fail = true;
    await page.clock.fastForward("23:00:00");
    const answered = page.waitForResponse(/\/api\/digest/);
    await back(page);
    await answered;
    await expect(page.locator("a.item")).toHaveCount(1);
    await expect(page.getByRole("alert")).toHaveCount(0);
  });
});

test.describe("M1: Home with tracking parameters", () => {
  for (const query of ["?utm_source=linkedin", "?fbclid=abc"]) {
    test(`/${query} is the Home`, async ({ page }) => {
      await mockApi(page);
      await page.goto(`/${query}`);
      await expect(page.getByRole("heading", { level: 1, name: "One story, every source." })).toBeVisible();
    });
  }
  test("an old list bookmark still moves, with its parameters", async ({ page }) => {
    await mockApi(page);
    await page.goto("/?v=week&utm_source=x");
    await expect(page).toHaveURL(/\/digest\?v=week&utm_source=x$/);
  });
});

test.describe("M3: Try again keeps the focus", () => {
  test("on a list, the story page and each block of the Home", async ({ page }) => {
    let fail = true;
    const flaky = (body: unknown) => () => (fail ? { status: 502, body: {} } : ok(body));
    await mockApi(page, { "/digest": flaky({ stories: [card(1, true)], end: true }), "/stories/1": flaky(detail) });
    for (const [path, host, done] of [
      ["/digest", "#content", "a.item"],
      ["/story/1", "#content", "[data-testid=claims]"],
      ["/", ".home-stories", ".home-stories a.item"],
    ] as const) {
      fail = true;
      await page.goto(path);
      const retry = page.getByRole("button", { name: /Try again/ }).first();
      await expect(retry).toBeVisible();
      fail = false;
      await retry.focus();
      await page.keyboard.press("Enter");
      await expect(page.locator(done).first()).toBeVisible();
      await expect(page.locator(host)).toBeFocused();
    }
  });
});

test("M5: the footer licences, timeline outlets and Home links are 24px tall or more", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await mockApi(page);
  for (const [path, selector] of [
    ["/story/1", ".licenses a, .timeline .who a"],
    ["/", ".home-stories > p a, .home-sources > p a"],
  ] as const) {
    await page.goto(path);
    await expect(page.locator(selector).first()).toBeVisible();
    for (const link of await page.locator(selector).all()) expect((await link.boundingBox())!.height).toBeGreaterThanOrEqual(24);
  }
});

test("M6: every link that opens a new tab says so", async ({ page }) => {
  await mockApi(page);
  for (const path of ["/story/1", "/read?url=https%3A%2F%2Fnews.example%2F3"]) {
    await page.goto(path);
    await expect(page.locator("main a[target=_blank]").first()).toBeVisible();
    for (const link of await page.locator("a[target=_blank]").all()) await expect(link).toHaveAccessibleName(/\(opens in a new tab\)/);
  }
});

test("M7: from a story, Sources has Back and focus on the profile asked for", async ({ page }) => {
  await mockApi(page);
  await page.goto("/story/1");
  await page.locator(".panel").getByRole("link", { name: "Paper Two" }).click();
  await expect(page.locator("h2#paper")).toBeFocused();
  await expect(page.locator("h2#paper")).toBeInViewport();
  const head = (await page.locator(".header").boundingBox())!;
  expect((await page.locator("h2#paper").boundingBox())!.y).toBeGreaterThanOrEqual(head.y + head.height);
  await page.getByRole("link", { name: "Back" }).click();
  await expect(page).toHaveURL(/\/story\/1$/);
});

test("M8: Shift+Tab never leaves a row under the header", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 500 });
  const stories = Array.from({ length: 12 }, (_, i) => ({ ...card(1, true), id: i + 1 }));
  await mockApi(page, { "/digest": () => ok({ stories, end: true }) });
  await page.goto("/digest");
  await expect(page.locator("a.item")).toHaveCount(12);
  await page.locator("a.item").last().focus();
  for (let i = 0; i < 11; i++) {
    await page.keyboard.press("Shift+Tab");
    const [row, head] = await page.evaluate(() => [
      document.activeElement!.getBoundingClientRect().top,
      document.querySelector(".header")!.getBoundingClientRect().bottom,
    ]);
    expect(row).toBeGreaterThanOrEqual(head);
  }
});

test("M9: no axe landmark or heading violation on a phone, also while a story loads", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await mockApi(page);
  const check = async () =>
    expect((await new AxeBuilder({ page }).withRules(["region", "page-has-heading-one"]).analyze()).violations).toEqual([]);
  for (const path of ["/", "/digest", "/story/1", "/settings"]) {
    await page.goto(path);
    await expect(page.locator("main h1")).toBeVisible();
    await check();
  }
  await page.route("**/api/**", () => new Promise(() => {}));
  await page.goto("/story/1");
  await expect(page.locator(".loading")).toBeVisible();
  await check();
});

test("M11: offline works after a single visit", async ({ page, context }) => {
  await page.goto("/settings");
  await page.evaluate(async () => void (await navigator.serviceWorker.ready));
  await context.setOffline(true);
  await page.goto("/settings");
  await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
});

test("M10: opening the font licence does not replace the offline app", async ({ page, context }) => {
  await page.goto("/settings");
  await page.evaluate(async () => void (await navigator.serviceWorker.ready));
  await page.reload();
  await page.goto("/third-party/source-serif-4-OFL.txt");
  await context.setOffline(true);
  await page.goto("/settings");
  await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
});

test.describe("M12: without the script", () => {
  test("JavaScript off says why, in place of an endless Loading", async ({ browser, baseURL }) => {
    const context = await browser.newContext({ javaScriptEnabled: false, baseURL });
    const page = await context.newPage();
    await page.goto("/");
    const note = page.locator("noscript > p"); // getByText does not look inside <noscript>
    await expect(note).toBeVisible();
    await expect(note).toContainText("NOW needs JavaScript.");
    await expect(page.locator(".splash")).toBeHidden();
    await context.close();
  });
  for (const reducedMotion of ["no-preference", "reduce"] as const) {
    test(`a script that fails leaves advice after a while (${reducedMotion})`, async ({ page }) => {
      await page.emulateMedia({ reducedMotion });
      await page.route("**/assets/*.js", (route) => route.abort());
      await page.goto("/");
      const advice = page.getByText("Still loading? Reload the page.");
      await expect(advice).toBeHidden();
      await expect(advice).toBeVisible({ timeout: 25_000 });
    });
  }
});

test("M13: shared links have a preview", async ({ request }) => {
  const html = await (await request.get("/")).text();
  for (const name of ["og:title", "og:description", "og:image"]) expect(html).toContain(`property="${name}"`);
});

test("M14: a topic the front end does not know is left out, not fatal", async ({ page }) => {
  await mockApi(page, { "/digest": () => ok({ stories: [{ ...card(1, true), topic: "gardening" }], end: true }) });
  await page.goto("/digest");
  await expect(page.locator("a.item")).toHaveCount(1);
  await expect(page.locator("a.item")).not.toContainText("gardening");
});

test("M15: in Spanish the page is Portada, not Resumen", async ({ page }) => {
  await page.addInitScript(() => window.localStorage.setItem("now.interfaceLanguage", "es"));
  await mockApi(page);
  await page.goto("/digest");
  await expect(page.getByRole("heading", { level: 1, name: "Portada" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Principal" }).getByRole("link", { name: "Portada" })).toBeVisible();
});

test("I6: the header and the timeline count an outlet's section feeds once", async ({ page }) => {
  const [first, second, ...rest] = detail.articles;
  const section = { ...first.source, id: "paper-world", name: "Paper Two World", outlet: "paper" };
  const articles = [first, second, ...rest, { ...second, id: 9, published_at: "2026-12-09T09:00:00Z", source: section }];
  await mockApi(page, { "/stories/1": () => ok({ ...detail, outlet_count: 3, articles }) });
  await page.goto("/story/1");
  const timeline = page.locator(".timeline");
  await expect(timeline.getByText("3 outlets reported it")).toBeVisible();
  await expect(timeline.getByRole("listitem")).toHaveCount(3);
  await expect(timeline.getByRole("link", { name: "Paper Two", exact: true })).toHaveAttribute("href", "/sources#paper");
});

test("I6: a row made of section feeds only carries the outlet's name, not the section's", async ({ page }) => {
  const [first, second, ...rest] = detail.articles;
  const section = { ...second.source, id: "paper-world", name: "Paper Two World", outlet: "paper" };
  const articles = [first, { ...second, source: section }, ...rest];
  // once from the story's own list of outlets, once (not among its first three) from the registry
  for (const outlets of [[{ id: "paper", name: "Paper Two" }], []]) {
    await mockApi(page, { "/stories/1": () => ok({ ...detail, outlets, articles }) });
    await page.goto("/story/1");
    await expect(page.locator(".timeline").getByRole("link", { name: "Paper Two", exact: true })).toHaveAttribute("href", "/sources#paper");
    await expect(page.locator(".timeline")).not.toContainText("Paper Two World");
  }
});

for (const [lang, one, many, none] of [
  ["en", "1 outlet used a wire.", "2 outlets used a wire.", "3 distinct sources: repeated texts count once."],
  ["es", "1 medio usó una agencia.", "2 medios usaron una agencia.", "3 fuentes distintas: los textos repetidos cuentan una vez."],
] as const) {
  test(`I5: the header gives the API's wire count, and no wire without one (${lang})`, async ({ page }) => {
    await page.addInitScript((l) => window.localStorage.setItem("now.interfaceLanguage", l), lang);
    for (const [wire, expected] of [[1, one], [2, many], [0, none], [undefined, none]] as const) {
      await mockApi(page, { "/stories/1": () => ok({ ...detail, wire_outlet_count: wire }) });
      await page.goto("/story/1");
      await expect(page.locator(".facts")).toContainText(expected);
      if (expected === none) await expect(page.locator(".facts")).not.toContainText(/wire|agencia/);
    }
  });
}

test("I5: a malformed wire count is an unexpected response, not a sentence", async ({ page }) => {
  await mockApi(page, { "/stories/1": () => ok({ ...detail, wire_outlet_count: "many" }) });
  await page.goto("/story/1");
  await expect(page.getByRole("heading", { level: 1, name: "Could not load this page. Try again." })).toBeVisible();
});
