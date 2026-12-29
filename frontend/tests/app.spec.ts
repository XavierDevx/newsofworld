import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { card, detail, mockApi, mockWeather, SANTIAGO, withPlace } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await mockApi(page);
});

test("today shows the stories and the end-of-digest marker", async ({ page }) => {
  await page.goto("/digest");
  await expect(page.getByRole("heading", { level: 1, name: "Digest" })).toBeVisible();
  await expect(page.getByRole("link", { name: /Quake hits the coast/ }).first()).toBeVisible();
  await expect(page.getByText("3 distinct sources, 2 hours ago")).toBeVisible();
  await expect(page.getByText("That is everything for the last 24 hours.")).toBeVisible();
  // a list shows the primary article's own extract, never a model claim without its marker
  await expect(page.getByText("Extract of article 1.").first()).toBeVisible();
  await expect(page.getByText("A strong quake struck the coast.")).toHaveCount(0);
});

test("the section row filters the list through the address and the API", async ({ page }) => {
  const asked: string[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.pathname === "/api/digest") asked.push(url.search);
  });
  await page.goto("/digest");
  const row = page.getByRole("navigation", { name: "Sections" });
  await expect(row.getByRole("link")).toHaveText(["World", "Chile", "Business", "Technology", "Health & Science", "Film & TV", "Sports"]);
  await expect(row.getByRole("link", { name: "World" })).toHaveAttribute("aria-current", "page");
  expect(asked).toEqual([""]); // the default is asked as before the sections existed

  await row.getByRole("link", { name: "Business" }).click();
  await expect(page).toHaveURL(/\/digest\?s=business$/);
  await expect(row.getByRole("link", { name: "Business" })).toHaveAttribute("aria-current", "page");
  await expect(row.getByRole("link", { name: "World" })).not.toHaveAttribute("aria-current", "page");
  await expect.poll(() => asked).toContain("?section=business");

  await page.reload(); // the choice lives in the address
  await expect(row.getByRole("link", { name: "Business" })).toHaveAttribute("aria-current", "page");
  await row.getByRole("link", { name: "World" }).click();
  await expect(page).toHaveURL(/\/digest$/);
  await expect(row.getByRole("link", { name: "World" })).toHaveAttribute("aria-current", "page");
});

test("the old /stories address is the Week view of the Digest, with its section", async ({ page }) => {
  const asked: string[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.pathname === "/api/stories") asked.push(url.search);
  });
  await page.goto("/stories?s=chile");
  await expect(page).toHaveURL(/\/digest\?s=chile&v=week$/);
  const row = page.getByRole("navigation", { name: "Sections" });
  await expect(row.getByRole("link", { name: "Chile" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("navigation", { name: "View" }).getByRole("link", { name: "Week" })).toHaveAttribute("aria-current", "page");
  await expect.poll(() => asked).toEqual(["?section=chile"]);
  await page.goto("/stories/");
  await expect(page).toHaveURL(/\/digest\?v=week$/);
});

test.describe("the view selector (Today, Latest, Week)", () => {
  const views = (page: import("@playwright/test").Page) => page.getByRole("navigation", { name: "View" });

  test("three links, Today by default, and each asks the API for its own list", async ({ page }) => {
    const asked: string[] = [];
    page.on("request", (request) => {
      const url = new URL(request.url());
      if (/^\/api\/(digest|stories)$/.test(url.pathname)) asked.push(url.pathname.slice(5) + url.search);
    });
    await page.goto("/digest");
    await expect(views(page).getByRole("link")).toHaveText(["Today", "Latest", "Week"]);
    await expect(views(page).getByRole("link", { name: "Today" })).toHaveAttribute("aria-current", "page");
    await expect(page.getByText("ranked by how widely and how recently each story is reported")).toBeVisible();
    await expect(page.getByText("That is everything for the last 24 hours.")).toBeVisible();
    await views(page).getByRole("link", { name: "Latest" }).click();
    await expect(page).toHaveURL(/\/digest\?v=latest$/);
    await expect(page.getByText("The last 24 hours, the newest report first.")).toBeVisible();
    await expect(page.getByText("That is everything for the last 24 hours.")).toBeVisible();
    await views(page).getByRole("link", { name: "Week" }).click();
    await expect(page).toHaveURL(/\/digest\?v=week$/);
    await expect(page.getByText("The last 7 days, ranked by")).toBeVisible();
    await expect(page.getByText("That is everything for the last 7 days.")).toBeVisible();
    await views(page).getByRole("link", { name: "Today" }).click();
    await expect(page).toHaveURL(/\/digest$/);
    await expect.poll(() => asked).toEqual(["digest", "digest?sort=recent", "stories", "digest"]);
  });

  test("changing the view keeps the section and changing the section keeps the view", async ({ page }) => {
    const asked: string[] = [];
    page.on("request", (request) => {
      const url = new URL(request.url());
      if (/^\/api\/(digest|stories)$/.test(url.pathname)) asked.push(url.pathname.slice(5) + url.search);
    });
    await page.goto("/digest?s=tech");
    await views(page).getByRole("link", { name: "Latest" }).click();
    await expect(page).toHaveURL(/\/digest\?s=tech&v=latest$/);
    await page.getByRole("navigation", { name: "Sections" }).getByRole("link", { name: "Chile" }).click();
    await expect(page).toHaveURL(/\/digest\?s=chile&v=latest$/);
    await expect(views(page).getByRole("link", { name: "Latest" })).toHaveAttribute("aria-current", "page");
    await expect.poll(() => asked).toEqual(["digest?section=tech", "digest?section=tech&sort=recent", "digest?section=chile&sort=recent"]);
  });

  test("an unknown or default view in the address becomes the canonical one, and is never sent to the API", async ({ page }) => {
    const asked: string[] = [];
    page.on("request", (request) => {
      const url = new URL(request.url());
      if (/^\/api\/(digest|stories)$/.test(url.pathname)) asked.push(url.pathname.slice(5) + url.search);
    });
    await page.goto("/digest?v=month&s=health");
    await expect(page).toHaveURL(/\/digest\?s=health$/);
    await page.goto("/digest?v=today");
    await expect(page).toHaveURL(/\/digest$/);
    await expect(views(page).getByRole("link", { name: "Today" })).toHaveAttribute("aria-current", "page");
    await expect(page.locator("a.item").first()).toBeVisible();
    expect(asked.every((a) => !a.includes("month") && !a.includes("today"))).toBe(true);
  });

  test("it keeps keyboard focus on the link that was activated and is in Spanish", async ({ page }) => {
    await page.goto("/settings");
    await page.locator("fieldset").first().getByLabel("Español").check();
    await page.goto("/digest");
    const bar = page.getByRole("navigation", { name: "Vista" });
    await expect(bar.getByRole("link")).toHaveText(["Hoy", "Últimas", "Semana"]);
    await bar.getByRole("link", { name: "Últimas" }).focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/v=latest$/);
    await expect(bar.getByRole("link", { name: "Últimas" })).toBeFocused();
    await expect(page.getByText("Las últimas 24 horas, lo más reciente primero.")).toBeVisible();
  });

  test("the header has no Stories link any more", async ({ page }) => {
    await page.goto("/digest");
    await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link")).toHaveText(["Home", "Digest", "Context", "Settings"]);
  });
});

test.describe("a list row says who covers the story", () => {
  test("the outlets, the section, the countries and the coverage bar", async ({ page }) => {
    await page.goto("/digest");
    const first = page.locator("a.item").first();
    await expect(first.locator(".outlets")).toHaveText("Covered by Wire One, Paper Two, Open Three, and 2 more");
    await expect(first.locator(".meta")).toHaveText("3 distinct sources, 2 hours ago, Business, 3 countries");
    const bar = first.locator(".mini");
    await expect(bar).toHaveAttribute("aria-hidden", "true");
    await expect(bar.locator(".dot")).toHaveCount(3);
    await expect(bar.locator(".dot.wire")).toHaveCount(1);
    // a single outlet and a single country: the name, and nothing to draw
    const second = page.locator("a.item").nth(1);
    await expect(second.locator(".outlets")).toHaveText("Covered by Paper Two");
    await expect(second.locator(".meta")).toHaveText("1 distinct source, 2 hours ago, Chile");
    await expect(second.locator(".mini")).toHaveCount(0);
  });

  test("the section is named only when the page is not that section already", async ({ page }) => {
    await mockApi(page, { "/digest": () => ({ status: 200, body: { stories: [card(1, false)], end: true } }) });
    await page.goto("/digest?s=business");
    await expect(page.locator("a.item .meta")).toHaveText("3 distinct sources, 2 hours ago, 3 countries");
    await page.goto("/digest?s=chile");
    await expect(page.locator("a.item .meta")).toContainText("Business");
  });

  test("in Spanish, with the names of the countries and sections in Spanish", async ({ page }) => {
    await page.goto("/settings");
    await page.locator("fieldset").first().getByLabel("Español").check();
    await page.goto("/digest");
    const first = page.locator("a.item").first();
    await expect(first.locator(".outlets")).toHaveText("Cubierta por Wire One, Paper Two, Open Three y 2 más");
    await expect(first.locator(".meta")).toHaveText("3 fuentes distintas, hace 2 horas, Negocios, 3 países");
  });

  test("an older API without the new fields still renders the row", async ({ page }) => {
    await mockApi(page, {
      "/digest": () => {
        const { outlets, outlet_count, countries, coverage, topic, ...old } = card(1, false);
        void [outlets, outlet_count, countries, coverage, topic];
        return { status: 200, body: { stories: [old], end: true } };
      },
    });
    await page.goto("/digest");
    await expect(page.locator("a.item .meta")).toHaveText("3 distinct sources, 2 hours ago");
    await expect(page.locator("a.item .outlets, a.item .mini")).toHaveCount(0);
  });

  test("a malformed new field is the error state, not a blank row", async ({ page }) => {
    await mockApi(page, { "/digest": () => ({ status: 200, body: { stories: [{ ...card(1, false), coverage: "oops" }], end: true } }) });
    await page.goto("/digest");
    await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  });

  test("it does not overflow a phone, with a long outlet list", async ({ page }) => {
    const long = { ...card(1, false), outlets: ["Aaaaaaaaaaaaaaaaaaaa", "Bbbbbbbbbbbbbbbbbbbbbb", "Cccccccccccccccccccc"].map((name, i) => ({ id: `o${i}`, name })) };
    await mockApi(page, { "/digest": () => ({ status: 200, body: { stories: [long], end: true } }) });
    for (const width of [320, 390]) {
      await page.setViewportSize({ width, height: 800 });
      await page.goto("/digest");
      await expect(page.locator(".outlets")).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${width}px`).toBeLessThanOrEqual(0);
    }
  });
});

test("an unknown section in the address falls back to the world", async ({ page }) => {
  const asked: string[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.pathname === "/api/digest") asked.push(url.search);
  });
  await page.goto("/digest?s=sports");
  await expect(page.getByRole("navigation", { name: "Sections" }).getByRole("link", { name: "World" })).toHaveAttribute("aria-current", "page");
  await expect.poll(() => asked).toEqual([""]); // never forwarded to the API
  await expect(page).toHaveURL(/\/digest$/); // and the address is made canonical
});

test("the section row keeps keyboard focus and the other query parameters when a section is chosen", async ({ page }) => {
  await page.goto("/digest?x=1");
  const row = page.getByRole("navigation", { name: "Sections" });
  await row.getByRole("link", { name: "Business" }).focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/digest\?x=1&s=business$/);
  // the row was not rebuilt: focus is still on the link that was activated
  await expect(row.getByRole("link", { name: "Business" })).toBeFocused();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter"); // the next link, Technology
  await expect(page).toHaveURL(/s=tech$/);
  await expect(row.getByRole("link", { name: "Technology" })).toBeFocused();
  await row.getByRole("link", { name: "World" }).click();
  await expect(page).toHaveURL(/\/digest\?x=1$/);
});

test("an empty section says so, and the row is in the interface language", async ({ page }) => {
  await mockApi(page, {
    "/digest": (url) => ({ status: 200, body: { stories: url.searchParams.get("section") === "health" ? [] : [card(1, true)], end: true } }),
  });
  await page.goto("/settings");
  await page.locator("fieldset").first().getByLabel("Español").check();
  await page.goto("/digest?s=health");
  const row = page.getByRole("navigation", { name: "Secciones" });
  await expect(row.getByRole("link")).toHaveText(["Mundo", "Chile", "Negocios", "Tecnología", "Salud y ciencia", "Cine y TV", "Deportes"]);
  await expect(page.getByText("No hay historias en Salud y ciencia para este periodo.")).toBeVisible();
  await row.getByRole("link", { name: "Mundo" }).click();
  await expect(page.getByRole("link", { name: /Quake hits the coast/ }).first()).toBeVisible();
});

test.describe("screen width", () => {
  const seven = { "/digest": () => ({ status: 200, body: { stories: [1, 2, 3, 4, 5, 6, 7].map((i) => card(i, false)), end: true } }) };
  const boxes = (page: import("@playwright/test").Page, selector: string) =>
    page.locator(selector).evaluateAll((els) => els.map((el) => el.getBoundingClientRect()).map((r) => ({ x: r.x, y: r.y, right: r.right })));
  const overflow = (page: import("@playwright/test").Page) =>
    page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

  test("a phone keeps one column, a laptop two, a wide screen three", async ({ page }) => {
    await mockApi(page, seven);
    for (const [width, columns] of [[390, 1], [1280, 2], [1440, 3], [1920, 3]] as const) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/digest");
      await expect(page.locator(".items > li")).toHaveCount(7);
      const rows = await boxes(page, ".items > li");
      expect(new Set(rows.map((r) => Math.round(r.x))).size, `${width}px`).toBe(columns);
      expect(await overflow(page), `${width}px overflow`).toBeLessThanOrEqual(0);
    }
  });

  test("the story keeps its reading column and puts the sources beside it on a wide screen, in the same document order", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/story/1");
    const claims = page.getByTestId("claims");
    const panel = page.locator(".panel");
    await expect(panel).toBeVisible();
    const [c, p] = [await claims.boundingBox(), await panel.boundingBox()];
    expect(p!.x).toBeGreaterThan(c!.x + c!.width); // beside, not below
    expect(c!.width).toBeLessThanOrEqual(38 * 16 + 1); // the reading measure survives
    const claimsFirst = await page.evaluate(() => {
      const a = document.querySelector("[data-testid=claims]")!;
      const b = document.querySelector(".panel")!;
      return Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
    });
    expect(claimsFirst).toBe(true); // screen readers still get the claims before their sources
    await page.setViewportSize({ width: 390, height: 900 });
    const [c2, p2] = [await claims.boundingBox(), await panel.boundingBox()];
    expect(p2!.y).toBeGreaterThan(c2!.y + c2!.height - 1); // a phone stacks them
    expect(await overflow(page)).toBeLessThanOrEqual(0);
  });

  test("on a phone the section row is one scrollable line with the next chip cut off at the edge, and the current one is centred", async ({ page }) => {
    await page.goto("/settings");
    await page.locator("fieldset").first().getByLabel("Español").check();
    for (const width of [320, 360, 390, 600]) {
      await page.setViewportSize({ width, height: 800 });
      await page.goto("/digest");
      const links = page.getByRole("navigation", { name: "Secciones" }).getByRole("link");
      await expect(links).toHaveCount(7);
      expect(await overflow(page), `${width}px page overflow`).toBeLessThanOrEqual(0);
      const info = await links.evaluateAll((els) => {
        const rects = els.map((el) => el.getBoundingClientRect());
        const row = els[0].closest("ul")!;
        return { tops: new Set(rects.map((r) => Math.round(r.top))).size, heights: rects.map((r) => r.height), scrolls: row.scrollWidth > row.clientWidth + 1, lastRight: rects[rects.length - 1].right, rowRight: row.getBoundingClientRect().right };
      });
      expect(info.tops, `${width}px: one line`).toBe(1);
      expect(Math.min(...info.heights)).toBeGreaterThanOrEqual(44);
      expect(info.scrolls, `${width}px: it scrolls`).toBe(true);
      expect(info.lastRight, `${width}px: something is cut off at the edge`).toBeGreaterThan(info.rowRight);
    }
    // choosing a late section scrolls the row so that it is in the middle, and it stays in view
    await page.setViewportSize({ width: 390, height: 800 });
    await page.goto("/digest?s=sport");
    const sport = page.getByRole("navigation", { name: "Secciones" }).getByRole("link", { name: "Deportes" });
    await expect(sport).toHaveAttribute("aria-current", "page");
    const box = await sport.evaluate((el) => {
      const r = el.getBoundingClientRect();
      const row = el.closest("ul")!.getBoundingClientRect();
      return { left: r.left - row.left, right: row.right - r.right };
    });
    expect(box.left).toBeGreaterThanOrEqual(0);
    expect(box.right).toBeGreaterThanOrEqual(0);
    await page.goto("/digest?s=health");
    const first = await page.getByRole("navigation", { name: "Secciones" }).locator("ul").evaluate((el) => el.scrollLeft);
    expect(first).toBeGreaterThan(0); // Salud is fifth: the row moved to centre it
  });

  test("from the wide layout all seven chips are visible and wrap rather than scroll", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto("/digest");
    const scrolls = await page.getByRole("navigation", { name: "Sections" }).locator("ul").evaluate((el) => el.scrollWidth > el.clientWidth + 1);
    expect(scrolls).toBe(false);
  });

  test("the layout does not depend on a trailing slash", async ({ page }) => {
    await mockApi(page, { "/stories": seven["/digest"] });
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto("/stories/"); // redirects to the Week view of the Digest
    await expect(page.locator(".items > li")).toHaveCount(7);
    const rows = await boxes(page, ".items > li");
    expect(new Set(rows.map((r) => Math.round(r.x))).size).toBe(2);
  });

  test("the pieces of the wide layout are in place: header aligned with the page, hairlines, spacing, sticky panel", async ({ page }) => {
    await mockApi(page, seven);
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto("/digest");
    await expect(page.locator(".items > li")).toHaveCount(7);
    // the header content starts where the page starts (both widen together)
    const edge = async (selector: string) => Math.round((await page.locator(selector).first().boundingBox())!.x);
    expect(await edge(".header-inner")).toBe(await edge("main"));
    const widths = await page.evaluate(() => [".header-inner", "main"].map((s) => document.querySelector(s)!.getBoundingClientRect().width));
    expect(widths[0]).toBe(widths[1]);
    expect(widths[1]).toBeGreaterThan(36 * 16 + 1); // wider than the phone measure
    // every item of the grid closes with its own hairline
    const borders = await page.locator(".items > li").evaluateAll((els) => els.map((el) => getComputedStyle(el).borderBottomWidth + "/" + getComputedStyle(el).borderTopWidth));
    expect(new Set(borders)).toEqual(new Set(["1px/0px"]));

    await page.goto("/story/1");
    const panel = page.locator(".panel");
    await expect(panel).toBeVisible();
    const style = await panel.evaluate((el) => {
      const s = getComputedStyle(el);
      return { position: s.position, top: s.top };
    });
    expect(style).toEqual({ position: "sticky", top: "80px" }); // stays in view beside the claims
    const gaps = await page.locator(".story-top > * + *").evaluateAll((els) => els.map((el) => parseFloat(getComputedStyle(el).marginTop)));
    expect(gaps.length).toBeGreaterThan(0);
    expect(gaps.every((g) => g > 0)).toBe(true);
  });

  test("reading pages keep the measure on a wide screen", async ({ page }) => {
    await page.setViewportSize({ width: 1920, height: 900 });
    for (const path of ["/settings", "/read?url=https%3A%2F%2Fnews.example%2F3"]) {
      await page.goto(path);
      const box = await page.locator("main").boundingBox();
      expect(box!.width, path).toBeLessThanOrEqual(36 * 16 + 1);
    }
  });

  test("the sources are in columns on a wide screen", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/sources");
    await expect(page.locator(".profile")).toHaveCount(4); // loaded before measuring
    const rows = await boxes(page, ".profile");
    expect(new Set(rows.map((r) => Math.round(r.x))).size).toBe(3);
    expect(await overflow(page)).toBeLessThanOrEqual(0);
  });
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

test("a claim whose citations cannot be resolved says no source, and a repeated id is one marker", async ({ page }) => {
  await page.goto("/story/5");
  const claims = page.getByTestId("claims").locator("p.read");
  await expect(claims).toHaveCount(4);
  for (const index of [0, 1, 3]) {
    await expect(claims.nth(index).locator("a.marker")).toHaveCount(0);
    await expect(claims.nth(index).getByText("no source")).toBeVisible();
  }
  await expect(claims.nth(2).locator("a.marker")).toHaveCount(1);
  await expect(claims.nth(2).getByText("no source")).toHaveCount(0);
  // an article whose URL is not http(s) is shown as text, never as a link
  await expect(page.getByRole("link", { name: "Hostile link" })).toHaveCount(0);
  await expect(page.getByText("Hostile link")).toBeVisible();
});

test.describe("the language of the summaries", () => {
  const groups = (page: import("@playwright/test").Page) => ({
    ui: page.locator("fieldset").nth(0),
    summaries: page.locator("fieldset").nth(1),
  });
  const claims = (page: import("@playwright/test").Page) => page.getByTestId("claims").locator("p.read");

  test("Settings asks for it, separately from the interface language, and it starts as the interface language", async ({ page }) => {
    await page.goto("/settings");
    const { ui, summaries } = groups(page);
    await expect(page.getByRole("group", { name: "Summary language" })).toBeVisible();
    await expect(summaries.getByLabel("English")).toBeChecked();
    await ui.getByLabel("Español").check();
    // nothing chosen yet: the summaries follow the interface language
    await expect(page.getByRole("group", { name: "Idioma de los resúmenes" }).getByLabel("Español")).toBeChecked();
    await expect(page.getByText("Una historia que aún no tiene resumen en este idioma se muestra en inglés.")).toBeVisible();
  });

  test("a chosen summary language is stored, survives a reload and no longer follows the interface", async ({ page }) => {
    await page.goto("/settings");
    const { ui, summaries } = groups(page);
    await summaries.getByLabel("Español").check();
    await expect(ui.getByLabel("English")).toBeChecked(); // the interface did not move
    await page.reload();
    await expect(groups(page).summaries.getByLabel("Español")).toBeChecked();
    await ui.getByLabel("Español").check();
    await groups(page).summaries.getByLabel("English").check();
    await ui.getByLabel("English").check(); // back to an English interface...
    await expect(groups(page).summaries.getByLabel("English")).toBeChecked();
    await ui.getByLabel("Español").check(); // ...and a Spanish one: the choice stays English
    await expect(groups(page).summaries.getByLabel("English")).toBeChecked();
  });

  test("the story asks for the chosen language and marks the claims with the one the API says", async ({ page }) => {
    const asked: string[] = [];
    page.on("request", (request) => {
      const url = new URL(request.url());
      if (url.pathname === "/api/stories/1") asked.push(url.search);
    });
    await page.goto("/story/1");
    await expect(claims(page).first()).toContainText("A strong quake struck the coast.");
    await expect(claims(page).first()).toHaveAttribute("lang", "en");
    await expect(page.getByText("is not available in Spanish yet")).toHaveCount(0);
    await page.goto("/settings");
    await groups(page).summaries.getByLabel("Español").check();
    await page.goto("/story/1");
    await expect(claims(page).first()).toContainText("Un fuerte sismo golpeó la costa.");
    await expect(claims(page).first()).toHaveAttribute("lang", "es");
    await expect(page.locator(".no-source")).toHaveText("no source"); // the interface is still English
    await expect(page.getByText("is not available in Spanish yet")).toHaveCount(0);
    expect(asked).toEqual(["", "?lang=es"]);
  });

  test("a Spanish interface with English summaries chosen: English claims, Spanish labels", async ({ page }) => {
    await page.goto("/settings");
    await groups(page).ui.getByLabel("Español").check();
    await groups(page).summaries.getByLabel("English").check();
    await page.goto("/story/1");
    await expect(page.locator("html")).toHaveAttribute("lang", "es");
    await expect(claims(page).first()).toHaveAttribute("lang", "en");
    await expect(page.getByText("sin fuente")).toHaveAttribute("lang", "es");
    await expect(page.getByText("no está disponible en español")).toHaveCount(0);
  });

  test("when the story has no Spanish summary yet the English one is shown and it says so", async ({ page }) => {
    await mockApi(page, { "/stories/1": () => ({ status: 200, body: detail }) }); // always English
    await page.goto("/settings");
    await groups(page).ui.getByLabel("Español").check();
    await page.goto("/story/1");
    await expect(claims(page).first()).toHaveAttribute("lang", "en");
    await expect(page.getByText("Este resumen aún no está disponible en español, por eso se muestra en inglés.")).toBeVisible();
    // an older API that sends no `lang` at all is English too
    await mockApi(page, { "/stories/1": () => ({ status: 200, body: { ...detail, summary: { claims: detail.summary!.claims } } }) });
    await page.goto("/story/1");
    await expect(claims(page).first()).toHaveAttribute("lang", "en");
    await expect(page.getByText("no está disponible en español")).toBeVisible();
  });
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

test("the reader never links a URL taken from the query string", async ({ page }) => {
  // the API says the article is unknown (404) or the URL invalid (400): nothing is offered
  for (const status of [404, 400]) {
    await mockApi(page, { "/read": () => ({ status, body: { detail: "nope" } }) });
    await page.goto("/read?url=https%3A%2F%2Fevil.example%2Fphish");
    await expect(page.getByRole("heading", { name: "The article could not be loaded." })).toBeVisible();
    await expect(page.getByRole("link", { name: "Open the original" })).toHaveCount(0);
  }
  // a refusal links the stored article's URL from the API body, not the query string
  await mockApi(page, {
    "/read": () => ({ status: 403, body: { detail: { reason: "link_only", original_url: "https://news.example/1" } } }),
  });
  await page.goto("/read?url=https%3A%2F%2Fevil.example%2Fphish");
  await expect(page.getByRole("link", { name: "Open the original" })).toHaveAttribute("href", "https://news.example/1");
  // and a non-http original is dropped
  await mockApi(page, { "/read": () => ({ status: 403, body: { detail: { original_url: "javascript:alert(1)" } } }) });
  await page.goto("/read?url=javascript%3Aalert(1)");
  await expect(page.getByRole("link", { name: "Open the original" })).toHaveCount(0);
});

test("the reader text takes the article language from the story page", async ({ page }) => {
  await page.goto("/story/1");
  await page.getByRole("link", { name: "Read here" }).click();
  await expect(page.locator(".reader-text")).toHaveAttribute("lang", "en");
});

test("sources show profiles with provenance and no score", async ({ page }) => {
  await page.goto("/sources");
  await expect(page.getByRole("heading", { name: "Wire One" })).toBeVisible();
  await expect(page.getByText("Fixture provenance").first()).toBeVisible();
  await expect(page.getByText("No editorial profile yet.")).toBeVisible();
  // every profile field is a labelled, descriptive one: there is no left-right placement or numeric score
  const terms = await page.locator("dt").allTextContents();
  expect(new Set(terms)).toEqual(new Set(["Country", "Language", "Type", "Ownership", "Editorial line", "Quality", "Where this comes from"]));
  await expect(page.getByText("There is no left-right rating.")).toBeVisible();
});

test("the whole registry is loaded, not just the first page", async ({ page }) => {
  const filler = (i: number) => ({ id: `s${i}`, name: `Filler ${i}`, country: null, language: null, type: null, access_policy: "link_only", profile_available: false });
  const requested: string[] = [];
  await mockApi(page, {
    "/sources": (url) => {
      requested.push(url.search);
      const offset = Number(url.searchParams.get("offset"));
      const sources = offset === 0 ? Array.from({ length: 500 }, (_, i) => filler(i)) : [filler(500)];
      return { status: 200, body: { sources, total: 501 } };
    },
  });
  await page.goto("/sources");
  await expect(page.getByRole("heading", { name: "Filler 500" })).toBeAttached();
  expect(requested).toEqual(["?limit=500&offset=0", "?limit=500&offset=500"]);
});

test("errors say what happened and offer a retry", async ({ page }) => {
  let fail = true;
  await mockApi(page, { "/digest": () => (fail ? { status: 500, body: {} } : { status: 200, body: { stories: [], end: true } }) });
  await page.goto("/digest");
  await expect(page.getByRole("alert")).toContainText("The news service is not answering.");
  fail = false;
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("No stories in this period. Check again later.")).toBeVisible();
});

test("an unknown story says so", async ({ page }) => {
  await page.goto("/story/99");
  await expect(page.getByText("This story does not exist.")).toBeVisible();
});

test("a malformed story id is reported as not found, without a pointless retry", async ({ page }) => {
  await page.goto("/story/abc");
  await expect(page.getByRole("heading", { level: 1, name: "This story does not exist." })).toBeVisible();
  await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(0);
});

test("an unexpected payload shows the error state, not a blank page", async ({ page }) => {
  await mockApi(page, { "/digest": () => ({ status: 200, body: {} }) });
  await page.goto("/digest");
  await expect(page.getByRole("alert")).toContainText("Could not load this page. Try again.");
  await mockApi(page, { "/stories/1": () => ({ status: 200, body: { ...detail, articles: undefined } }) });
  await page.goto("/story/1");
  await expect(page.getByRole("heading", { level: 1, name: "Could not load this page. Try again." })).toBeVisible();
});

test("an unreadable date does not crash the page", async ({ page }) => {
  await mockApi(page, { "/digest": () => ({ status: 200, body: { stories: [{ ...detail, independent_sources: 1, last_published_at: "garbage" }], end: true } }) });
  await page.goto("/digest");
  await expect(page.getByText("1 distinct source")).toBeVisible();
});

test("a render error shows the error state and navigation still works", async ({ page }) => {
  // a claim with a non-array article_ids passes the shape check only if the check is wrong
  await mockApi(page, { "/stories/1": () => ({ status: 200, body: { ...detail, summary: { claims: [{ text: "x", article_ids: "oops", supported: true }] } } }) });
  await page.goto("/story/1");
  await expect(page.getByRole("heading", { level: 1, name: "Could not load this page. Try again." })).toBeVisible();
  await page.getByRole("link", { name: "Digest" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Digest" })).toBeVisible();
});

test("a malformed fragment on /sources does not crash the page", async ({ page }) => {
  await page.goto("/sources#%E0%A4%A");
  await expect(page.getByRole("heading", { level: 1, name: "Sources" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Wire One" })).toBeVisible();
});

test("the app works when localStorage throws, and the language still switches for the session", async ({ page }) => {
  await page.addInitScript(() => {
    const fail = () => {
      throw new DOMException("blocked", "SecurityError");
    };
    Object.defineProperty(window, "localStorage", { get: fail });
  });
  await page.goto("/settings");
  await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
  await page.locator("fieldset").first().getByLabel("Español").check();
  await expect(page.getByRole("heading", { name: "Ajustes" })).toBeVisible();
});

test("long unbroken strings do not widen the page", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 700 });
  await page.goto("/story/6");
  await expect(page.getByTestId("claims")).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});

test("the document title uses a comma, never a middle dot", async ({ page }) => {
  await page.goto("/story/1");
  await expect(page).toHaveTitle("Quake hits the coast, NOW");
});

test("the interface language is switchable and stored, and the lang attribute follows it", async ({ page }) => {
  await page.goto("/settings");
  await page.locator("fieldset").first().getByLabel("Español").check();
  await expect(page.getByRole("heading", { name: "Ajustes" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "es");
  await page.getByRole("link", { name: "Portada" }).click();
  await expect(page.getByText("3 fuentes distintas, hace 2 horas")).toBeVisible();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "es"); // stored on the device
  await page.goto("/story/1");
  await expect(page.getByText("sin fuente")).toBeVisible();
  // the summaries follow the interface language until the reader chooses one (Task 16)
  await expect(page.getByText("Un fuerte sismo golpeó la costa.")).toBeVisible();
  await expect(page.getByText("Por ahora los resúmenes")).toHaveCount(0);
});

test("the browser language is the default interface language", async ({ browser }) => {
  const context = await browser.newContext({ locale: "es-CL" });
  const page = await context.newPage();
  await mockApi(page);
  await page.goto("/digest");
  await expect(page.getByRole("heading", { level: 1, name: "Portada" })).toBeVisible();
  await context.close();
});

test("nothing leaves the page except the API", async ({ page }) => {
  const foreign: string[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.hostname !== "127.0.0.1") foreign.push(request.url());
  });
  for (const path of ["/", "/?s=business", "/?v=latest", "/?v=week", "/story/1", "/sources", "/settings", "/read?url=https%3A%2F%2Fnews.example%2F3"]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
  }
  await page.goto("/settings");
  await page.locator("fieldset").first().getByLabel("Español").check();
  await page.goto("/story/1");
  await page.waitForLoadState("networkidle");
  expect(foreign).toEqual([]);
});

test("the production CSP is served and nothing on any screen violates it", async ({ page }) => {
  await page.addInitScript(() => {
    const seen: string[] = [];
    (window as unknown as { __csp: string[] }).__csp = seen;
    document.addEventListener("securitypolicyviolation", (e) => seen.push(`${e.violatedDirective} ${e.blockedURI}`));
  });
  const response = await page.goto("/digest");
  expect(response?.headers()["content-security-policy"]).toContain("default-src 'none'");
  expect(response?.headers()["referrer-policy"]).toBe("no-referrer");
  const violations: string[] = [];
  const consoleErrors: string[] = [];
  page.on("console", (message) => message.type() === "error" && consoleErrors.push(message.text()));
  for (const path of ["/", "/?s=business", "/?v=latest", "/?v=week", "/story/1", "/story/5", "/sources", "/settings", "/read?url=https%3A%2F%2Fnews.example%2F3", "/story/99"]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    violations.push(...(await page.evaluate(() => (window as unknown as { __csp: string[] }).__csp)));
  }
  await page.getByRole("link", { name: "Settings" }).click(); // client-side navigation too
  await page.locator("fieldset").first().getByLabel("Español").check();
  violations.push(...(await page.evaluate(() => (window as unknown as { __csp: string[] }).__csp)));
  expect(violations).toEqual([]);
  expect(consoleErrors.filter((m) => /Content Security Policy/i.test(m))).toEqual([]);
});

test.describe("service worker", () => {
  test("is stamped per build and caches the shell only, never the API or reader text", async ({ page }) => {
    await page.goto("/digest");
    await page.evaluate(() => navigator.serviceWorker.ready);
    await page.reload(); // now controlled by the worker
    await page.goto("/story/1");
    await page.evaluate(() => fetch("/api/digest").then((r) => r.text()));
    await page.evaluate(() => fetch("/api/read?url=https%3A%2F%2Fnews.example%2F3").then((r) => r.text()));
    const cached = await page.evaluate(async () => {
      const out: Record<string, string[]> = {};
      for (const name of await caches.keys()) {
        out[name] = (await (await caches.open(name)).keys()).map((r) => new URL(r.url).pathname);
      }
      return out;
    });
    const names = Object.keys(cached);
    expect(names).toHaveLength(1);
    expect(names[0]).toMatch(/^now-shell-[0-9a-f]{12}$/); // the build placeholder was replaced
    const paths = cached[names[0]];
    expect(paths).toContain("/");
    expect(paths.some((p) => p.startsWith("/api"))).toBe(false);
    expect(paths.every((p) => p === "/" || p.startsWith("/assets/") || /\.(svg|webmanifest)$/.test(p))).toBe(true);
  });
});

test("keyboard: skip link, visible focus, and focus moves to the page on a route change", async ({ page }) => {
  await page.goto("/digest");
  await expect(page.locator("a.item").first()).toBeVisible(); // settled: a Tab before that can restart from the top
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#content")).toBeFocused();

  // a focused control shows a real outline
  await page.goto("/digest");
  await expect(page.locator("a.item").first()).toBeVisible();
  await page.keyboard.press("Tab"); // skip link
  await page.keyboard.press("Tab"); // logo
  const outline = await page.evaluate(() => {
    const style = getComputedStyle(document.activeElement as Element);
    return { style: style.outlineStyle, width: style.outlineWidth };
  });
  expect(outline).toEqual({ style: "solid", width: "2px" });

  // opening a story with the keyboard leaves focus on the new page, not on <body>
  await page.getByRole("link", { name: /Quake hits the coast/ }).first().focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: "Quake hits the coast" })).toBeVisible();
  await expect(page.locator("#content")).toBeFocused();
});

test("a pressed list row keeps its metadata readable (AA on the pressed tone)", async ({ browser }) => {
  for (const scheme of ["light", "dark"] as const) {
    const context = await browser.newContext({ colorScheme: scheme });
    const page = await context.newPage();
    await mockApi(page);
    await page.goto("/digest");
    const item = page.locator("a.item").first();
    await item.hover();
    await page.waitForTimeout(250); // past the 120 ms transition
    const colours = await item.evaluate((el) => ({
      bg: getComputedStyle(el).backgroundColor,
      fg: getComputedStyle(el.querySelector(".meta") as Element).color,
    }));
    const channels = (css: string) => (css.match(/\d+(\.\d+)?/g) ?? []).slice(0, 3).map(Number);
    const lum = ([r, g, b]: number[]) => {
      const [x, y, z] = [r, g, b].map((v) => {
        const c = v / 255;
        return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * x + 0.7152 * y + 0.0722 * z;
    };
    const [l1, l2] = [lum(channels(colours.bg)), lum(channels(colours.fg))].sort((p, q) => q - p);
    expect((l1 + 0.05) / (l2 + 0.05)).toBeGreaterThanOrEqual(4.5);
    await context.close();
  }
});

for (const scheme of ["light", "dark"] as const) {
  for (const locale of ["en-US", "es-CL"]) {
    test(`axe: no serious violations on every screen (${scheme}, ${locale})`, async ({ browser }) => {
      const context = await browser.newContext({ colorScheme: scheme, locale });
      const page = await context.newPage();
      await mockApi(page);
      const paths = [
        "/", "/?s=business", "/?v=latest&s=chile", "/stories?s=chile", "/story/1", "/story/5", "/sources", "/settings",
        "/read?url=https%3A%2F%2Fnews.example%2F3", "/story/99", "/story/abc", "/nowhere",
      ];
      const audit = async (label: string) => {
        const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
        const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
        expect(serious.map((v) => `${label}: ${v.id}`), JSON.stringify(serious.map((v) => v.nodes.map((n) => n.html)))).toEqual([]);
      };
      for (const path of paths) {
        await page.goto(path);
        await page.waitForLoadState("networkidle");
        await audit(path);
      }
      // error, refused and empty states too
      await mockApi(page, { "/digest": () => ({ status: 500, body: {} }) });
      await page.goto("/digest");
      await expect(page.getByRole("alert")).toBeVisible();
      await audit("error state");
      await mockApi(page, { "/read": () => ({ status: 403, body: { detail: { original_url: "https://news.example/1" } } }) });
      await page.goto("/read?url=https%3A%2F%2Fnews.example%2F1");
      await expect(page.getByRole("alert")).toBeVisible();
      await audit("refused state");
      await mockApi(page, { "/digest": () => ({ status: 200, body: { stories: [], end: true } }) });
      await page.goto("/digest");
      await expect(page.getByText(/No stories|No hay historias/)).toBeVisible();
      await audit("empty state");
      await context.close();
    });
  }
}

test("the palettes follow the system setting", async ({ browser }) => {
  for (const [scheme, expected] of [["light", "rgb(242, 237, 224)"], ["dark", "rgb(30, 30, 30)"]] as const) {
    const context = await browser.newContext({ colorScheme: scheme });
    const page = await context.newPage();
    await mockApi(page);
    await page.goto("/digest");
    await expect(page.locator("body")).toHaveCSS("background-color", expected);
    await context.close();
  }
});

test.describe("header, theme button and footer", () => {
  const ROUTES = ["/", "/digest?v=week", "/sources", "/story/1", "/settings", "/read?url=https%3A%2F%2Fnews.example%2F3"];
  const many = { "/digest": () => ({ status: 200, body: { stories: Array.from({ length: 12 }, (_, i) => card(i + 1, false)), end: true } }) };

  test("the header is in the same place on every route and width", async ({ page }) => {
    for (const width of [1920, 1440, 1280, 800, 390]) {
      await page.setViewportSize({ width, height: 900 });
      const seen = new Set<string>();
      for (const path of ROUTES) {
        await page.goto(path);
        await expect(page.locator(".header")).toBeVisible();
        seen.add(
          await page.evaluate(() => {
            const r = (s: string) => document.querySelector(s)!.getBoundingClientRect();
            const logo = Array.from(document.querySelectorAll(".logo svg")).find((el) => getComputedStyle(el).display !== "none")!.getBoundingClientRect(); // the one on screen
            return [Math.round(logo.x), Math.round(r(".nav").right), Math.round(r(".theme-button").right), Math.round(r(".header").height)].join(",");
          }),
        );
      }
      expect(seen.size, `${width}px: ${[...seen].join(" | ")}`).toBe(1);
    }
  });

  test("the header is sticky at every width, a phone included, and stays one row", async ({ page }) => {
    await mockApi(page, many);
    for (const [width, lang] of [[1440, "English"], [390, "English"], [360, "Español"], [360, "English"]] as const) {
      await page.setViewportSize({ width, height: 700 });
      await page.goto("/settings");
      await page.locator("fieldset").first().getByLabel(lang).check();
      await page.goto("/digest");
      await expect(page.locator(".items > li")).toHaveCount(12);
      const before = await page.locator(".header").boundingBox();
      await page.evaluate(() => window.scrollTo(0, 600));
      await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(100);
      const after = await page.locator(".header").boundingBox();
      expect(after!.y, `${width} ${lang}: still at the top after scrolling`).toBe(0);
      expect(after!.height).toBe(before!.height);
      expect(after!.height, `${width} ${lang}: one row`).toBeLessThan(70);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    }
  });

  test("a phone shows the mark alone and a desktop the wordmark, never both", async ({ page }) => {
    const visible = () => page.evaluate(() => Array.from(document.querySelectorAll(".logo svg")).filter((el) => getComputedStyle(el).display !== "none").map((el) => el.getAttribute("class")));
    await page.setViewportSize({ width: 390, height: 800 });
    await page.goto("/digest");
    expect(await visible()).toEqual(["logo-mark"]);
    await page.setViewportSize({ width: 1280, height: 800 });
    expect(await visible()).toEqual(["logo-word"]);
  });

  test("the theme button cycles system, light and dark, announces it, and the choice survives a reload", async ({ page }) => {
    await page.emulateMedia({ colorScheme: "light" });
    await page.goto("/digest");
    const button = page.getByRole("button", { name: /^Theme:/ });
    const html = page.locator("html");
    const background = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
    await expect(button).toHaveAccessibleName("Theme: system. Switch to light");
    await expect(page.locator(".header [role=status]")).toHaveText(""); // nothing announced on load
    expect(await background()).toBe("rgb(242, 237, 224)");

    await button.click();
    await expect(button).toHaveAccessibleName("Theme: light. Switch to dark");
    await expect(page.locator(".header [role=status]")).toHaveText("Theme: light");
    await button.click();
    await expect(html).toHaveAttribute("data-theme", "dark");
    expect(await background()).toBe("rgb(30, 30, 30)"); // dark on a light system
    await expect(page.locator('meta[name="theme-color"]').first()).toHaveAttribute("content", "#1E1E1E");

    await page.reload();
    await expect(html).toHaveAttribute("data-theme", "dark");
    expect(await background()).toBe("rgb(30, 30, 30)");
    await expect(page.getByRole("button", { name: "Theme: dark. Switch to system" })).toBeVisible();

    await page.getByRole("button", { name: /^Theme:/ }).click(); // back to the system
    await expect(html).not.toHaveAttribute("data-theme", /.*/);
    expect(await background()).toBe("rgb(242, 237, 224)");
    await page.emulateMedia({ colorScheme: "dark" });
    expect(await background()).toBe("rgb(30, 30, 30)"); // and the system setting is followed again
  });

  test("light forced on a dark system, and the two ways to dark give the same palette", async ({ page }) => {
    await page.emulateMedia({ colorScheme: "dark" });
    await page.goto("/digest");
    const tokens = () =>
      page.evaluate(() => {
        const style = getComputedStyle(document.documentElement);
        return ["--base", "--surface", "--sunken", "--border", "--border-strong", "--text", "--text-2", "--text-3", "--accent", "--accent-hover", "--no-source", "--error"].map((n) => style.getPropertyValue(n).trim());
      });
    const bySystem = await tokens();
    await page.getByRole("button", { name: /^Theme:/ }).click(); // light
    expect(await page.evaluate(() => getComputedStyle(document.body).backgroundColor)).toBe("rgb(242, 237, 224)");
    await page.emulateMedia({ colorScheme: "light" });
    await page.getByRole("button", { name: /^Theme:/ }).click(); // dark, chosen
    expect(await tokens()).toEqual(bySystem);
  });

  test("keyboard order is logo, links, weather, theme button", async ({ page }) => {
    await page.goto("/digest");
    await expect(page.locator("a.item").first()).toBeVisible(); // the page has settled: a Tab before that can restart from the top
    await page.keyboard.press("Tab"); // skip link
    const names: string[] = [];
    for (let i = 0; i < 7; i++) {
      await page.keyboard.press("Tab");
      names.push(await page.evaluate(() => (document.activeElement as HTMLElement).getAttribute("aria-label") ?? document.activeElement!.textContent ?? ""));
    }
    expect(names.slice(0, 6)).toEqual(["NOW", "Home", "Digest", "Context", "Settings", "Add weather"]);
    expect(names[6]).toMatch(/^Theme:/);
  });

  test("every page ends with the licences and a link to the repository, at the bottom of the window", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    for (const path of ROUTES) {
      await page.goto(path);
      const footer = page.getByRole("contentinfo");
      await expect(footer).toBeVisible();
      await expect(footer.getByRole("link", { name: "PolyForm Noncommercial 1.0.0" })).toHaveAttribute("href", "https://polyformproject.org/licenses/noncommercial/1.0.0/");
      await expect(footer.getByRole("link", { name: "CC BY-NC-SA 4.0" })).toHaveAttribute("href", "https://creativecommons.org/licenses/by-nc-sa/4.0/");
      const github = footer.getByRole("link", { name: /^GitHub/ });
      await expect(github).toHaveAttribute("href", "https://github.com/XavierDevx/newsofworld");
      await expect(github).toHaveAttribute("target", "_blank");
      await expect(github).toHaveAttribute("rel", "noopener noreferrer");
      await expect(github).toHaveAccessibleName("GitHub (opens in a new tab)");
    }
    // a short page does not leave the footer in the middle of the screen
    await page.goto("/story/99");
    await expect(page.getByText("This story does not exist.")).toBeVisible();
    const box = await page.getByRole("contentinfo").boundingBox();
    expect(Math.round(box!.y + box!.height)).toBe(900);
    // the footer has the width of the header
    const widths = await page.evaluate(() => [".header-inner", ".footer-inner"].map((s) => Math.round(document.querySelector(s)!.getBoundingClientRect().width)));
    expect(widths[0]).toBe(widths[1]);
  });

  test("the footer and the button are in the interface language", async ({ page }) => {
    await page.goto("/settings");
    await page.locator("fieldset").first().getByLabel("Español").check();
    await page.goto("/digest");
    await expect(page.getByRole("contentinfo").getByText("Código:")).toBeVisible();
    await expect(page.getByRole("contentinfo").getByText("Documentación y registro de fuentes:")).toBeVisible();
    await expect(page.getByRole("button", { name: "Tema: sistema. Cambiar a claro" })).toBeVisible();
  });
});

test.describe("coverage timeline", () => {
  test("shows one row per outlet on a shared time axis, with the wire credit as a hollow dot", async ({ page }) => {
    await page.goto("/story/1");
    const section = page.getByRole("region", { name: "How the coverage spread" });
    await expect(section).toBeVisible();
    await expect(section.getByText("3 outlets reported it over 2 h 10 min.")).toBeVisible();
    const rows = section.locator(".rows > li");
    await expect(rows).toHaveCount(3);
    await expect(rows.nth(0)).toContainText("Wire One");
    await expect(rows.nth(0)).toContainText("first report, 2 articles");
    await expect(rows.nth(1)).toContainText("Paper Two");
    await expect(rows.nth(1)).toContainText("+35 min");
    await expect(rows.nth(2)).toContainText("Open Three");
    await expect(rows.nth(2)).toContainText("+2 h 10 min");
    await expect(section.locator(".dot")).toHaveCount(4);
    await expect(section.locator(".dot.wire")).toHaveCount(1); // the article credited to Reuters
    await expect(section.getByText("A hollow dot is an article credited to a wire agency.")).toBeVisible();
    // the dots sit along the axis in proportion to time (their centres)
    const lefts = await section.locator(".track").evaluateAll((tracks) =>
      tracks.map((track) => {
        const width = track.getBoundingClientRect().width;
        return Array.from(track.querySelectorAll(".dot")).map((d) => Math.round(((d.getBoundingClientRect().x + 5 - track.getBoundingClientRect().x) / width) * 100));
      }),
    );
    expect(lefts.map((row) => row.length)).toEqual([2, 1, 1]);
    expect(lefts[0][0]).toBeLessThanOrEqual(1);
    expect(Math.abs(lefts[0][1] - 46)).toBeLessThanOrEqual(2); // 07:00 in 06:00-08:10 is 60 of 130 minutes
    expect(Math.abs(lefts[1][0] - 27)).toBeLessThanOrEqual(2); // 06:35 is 35 of 130
    expect(lefts[2][0]).toBeGreaterThanOrEqual(99);
    // each outlet name links to its profile
    await expect(rows.nth(1).getByRole("link", { name: "Paper Two" })).toHaveAttribute("href", "/sources#paper");
  });

  test("is not drawn when a story has a single outlet", async ({ page }) => {
    await page.goto("/story/6"); // one article
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("region", { name: "How the coverage spread" })).toHaveCount(0);
  });

  test("is in Spanish and does not overflow a phone", async ({ page }) => {
    await page.goto("/settings");
    await page.locator("fieldset").first().getByLabel("Español").check();
    await page.setViewportSize({ width: 320, height: 700 });
    await page.goto("/story/1");
    await expect(page.getByRole("region", { name: "Cómo se propagó la cobertura" })).toBeVisible();
    await expect(page.getByText("3 medios la informaron en 2 h 10 min.")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  });
});

test.describe("home, loading screen", () => {
  const registry = [
    { id: "a", name: "A", country: "CL", language: "es", type: "private", access_policy: "link_only", profile_available: true },
    { id: "b", name: "B", country: "CL", language: "es", type: "private", access_policy: "link_only", profile_available: true },
    { id: "c", name: "C", country: "GB", language: "en", type: "public", access_policy: "link_only", profile_available: true },
    { id: "d", name: "D", country: "BR", language: "pt", type: "public", access_policy: "link_only", profile_available: true },
    { id: "opml-x", name: "Imported", country: null, language: null, type: null, access_policy: "link_only", profile_available: false },
  ];
  const withRegistry = { "/sources": () => ({ status: 200, body: { sources: registry, total: registry.length } }) };

  test("the home has the manifesto, a way into the digest and the sources counted from the API", async ({ page }) => {
    await mockApi(page, withRegistry);
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: "One story, every source." })).toBeVisible();
    await expect(page.locator(".manifesto p")).toHaveCount(5);
    await expect(page.getByText("A wire republished by thirty outlets counts once.")).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
    await expect(page.getByText("5 outlets in 3 countries, in 3 languages.")).toBeVisible();
    await expect(page.locator(".countries li")).toHaveText(["Chile 2", "Brazil 1", "United Kingdom 1"]);
    await page.getByRole("link", { name: "Read today's digest" }).click();
    await expect(page).toHaveURL(/\/digest$/);
    await expect(page.getByRole("heading", { level: 1, name: "Digest" })).toBeVisible();
  });

  test("the home shows the top stories of the day, capped, under their own heading", async ({ page }) => {
    const many = Array.from({ length: 7 }, (_, i) => ({ ...card(i + 1, false), id: i + 1, title: `Story number ${i + 1}` }));
    await mockApi(page, { ...withRegistry, "/digest": () => ({ status: 200, body: { stories: many, end: true } }) });
    await page.goto("/");
    const block = page.locator(".home-stories");
    await expect(block.getByRole("heading", { level: 2, name: "Top stories today" })).toBeVisible();
    // five, in the API's order; each title is a level-3 heading under the section's level-2 one
    await expect(block.getByRole("heading", { level: 3 })).toHaveText(["Story number 1", "Story number 2", "Story number 3", "Story number 4", "Story number 5"]);
    await expect(block.locator("a.item").first()).toHaveAttribute("href", "/story/1");
    await expect(block.locator("a.item .meta").first()).toContainText("3 distinct sources");
    await block.getByRole("link", { name: "All of today's stories" }).click();
    await expect(page).toHaveURL(/\/digest$/);
  });

  test("a digest that fails to load does not take the rest of the home with it", async ({ page }) => {
    await mockApi(page, { ...withRegistry, "/digest": () => ({ status: 500, body: { detail: "boom" } }) });
    await page.goto("/");
    await expect(page.locator(".home-stories").getByText("Could not load today's stories. The news service is not answering.")).toBeVisible();
    await expect(page.locator(".manifesto p")).toHaveCount(5);
    await expect(page.getByText("5 outlets in 3 countries, in 3 languages.")).toBeVisible();
  });

  test("with both blocks failing the home names each retry button and has nothing for axe to complain about", async ({ page }) => {
    await mockApi(page, { "/digest": () => ({ status: 500, body: {} }), "/sources": () => ({ status: 500, body: {} }) });
    await page.goto("/");
    await expect(page.getByRole("button", { name: "Try again: Top stories today" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Try again: Where it comes from" })).toBeVisible();
    await expect(page.locator(".manifesto p")).toHaveCount(5);
    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
    expect(results.violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => v.id)).toEqual([]);
  });

  test("with no stories the home says so", async ({ page }) => {
    await mockApi(page, { ...withRegistry, "/digest": () => ({ status: 200, body: { stories: [], end: true } }) });
    await page.goto("/");
    await expect(page.locator(".home-stories .state")).toBeVisible();
    await expect(page.locator(".home-stories a.item")).toHaveCount(0);
  });

  test("the Sources tab is gone, but the page and its profiles are one link away", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link")).toHaveText(["Home", "Digest", "Context", "Settings"]);
    await page.getByRole("link", { name: "All sources and their profiles" }).click();
    await expect(page).toHaveURL(/\/sources$/);
    await expect(page.getByRole("heading", { level: 1, name: "Sources" })).toBeVisible();
    // and from an outlet's name on a story
    await page.goto("/story/1");
    await page.locator('a[href^="/sources#"]', { hasText: "Wire One" }).first().click();
    await expect(page).toHaveURL(/\/sources#wire$/);
  });

  test("in Spanish, with the countries named in Spanish", async ({ page }) => {
    await mockApi(page, withRegistry);
    await page.goto("/settings");
    await page.locator("fieldset").first().getByLabel("Español").check();
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: "Una historia, todas las fuentes." })).toBeVisible();
    await expect(page.getByText("5 medios en 3 países, en 3 idiomas.")).toBeVisible();
    await expect(page.locator(".countries li")).toHaveText(["Chile 2", "Brasil 1", "Reino Unido 1"]);
    await expect(page.getByRole("link", { name: "Leer la portada de hoy" })).toBeVisible();
    await expect(page.getByRole("heading", { level: 2, name: "Historias destacadas de hoy" })).toBeVisible();
    await expect(page.locator(".home-stories a.item .meta").first()).toContainText("3 fuentes distintas");
  });

  test("old addresses of the list still work", async ({ page }) => {
    await page.goto("/?s=business&v=week");
    await expect(page).toHaveURL(/\/digest\?s=business&v=week$/);
    await expect(page.getByRole("heading", { level: 1, name: "Digest" })).toBeVisible();
    await page.goto("/stories");
    await expect(page).toHaveURL(/\/digest\?v=week$/);
  });

  test("a registry that fails to load does not take the manifesto with it", async ({ page }) => {
    await mockApi(page, { "/sources": () => ({ status: 500, body: { detail: "boom" } }) });
    await page.goto("/");
    await expect(page.getByText("Could not load the sources summary. The news service is not answering.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
    await expect(page.locator(".manifesto p")).toHaveCount(5);
    await expect(page.getByRole("link", { name: "Read today's digest" })).toBeVisible();
  });

  test("the splash is in the page before any script runs, and the app replaces it", async ({ page }) => {
    let release!: () => void;
    const held = new Promise<void>((resolve) => (release = resolve));
    await page.route("**/assets/*.js", async (route) => {
      await held; // the bundle is slow
      await route.continue();
    });
    await page.goto("/", { waitUntil: "commit" });
    const splash = page.locator("#root > .splash");
    await expect(splash).toBeVisible();
    await expect(splash).toHaveAttribute("role", "status");
    await expect(splash.locator(".visually-hidden")).toHaveText("Loading…");
    await expect(splash.locator("svg.loading-mark")).toBeVisible();
    const box = await splash.boundingBox();
    expect(box!.height).toBeGreaterThanOrEqual(600); // it fills the window
    release();
    await expect(page.getByRole("heading", { level: 1, name: "One story, every source." })).toBeVisible();
    await expect(page.locator(".splash")).toHaveCount(0);
  });

  test("a page waiting for the API shows the same drawing, then the page", async ({ page }) => {
    let release!: () => void;
    const held = new Promise<void>((resolve) => (release = resolve));
    await page.route("**/api/digest", async (route) => {
      await held;
      await route.fallback();
    });
    await page.goto("/digest");
    const loading = page.locator(".loading");
    await expect(loading).toBeVisible();
    await expect(loading).toHaveAttribute("role", "status");
    await expect(loading.locator("svg.loading-mark")).toBeVisible();
    await expect(loading).toContainText("Loading…");
    // the drawing is animated...
    expect(await loading.locator(".lm-line").evaluate((el) => getComputedStyle(el).animationName)).not.toBe("none");
    release();
    await expect(page.locator("a.item").first()).toBeVisible();
    await expect(page.locator(".loading")).toHaveCount(0);
  });

  test("with reduced motion the drawing is still and complete", async ({ browser }) => {
    const context = await browser.newContext({ reducedMotion: "reduce" });
    const page = await context.newPage();
    await mockApi(page);
    let release!: () => void;
    const held = new Promise<void>((resolve) => (release = resolve));
    await page.route("**/api/digest", async (route) => {
      await held;
      await route.fallback();
    });
    await page.goto("/digest");
    const styles = await page.locator(".loading .lm-line").evaluate((el) => {
      const s = getComputedStyle(el);
      return { animation: s.animationName, offset: s.strokeDashoffset };
    });
    expect(styles.animation).toBe("none");
    expect(parseFloat(styles.offset)).toBe(0);
    release();
    await context.close();
  });

  test("the loading screens have nothing for axe to complain about", async ({ page }) => {
    let release!: () => void;
    const held = new Promise<void>((resolve) => (release = resolve));
    await page.route("**/api/digest", async (route) => {
      await held;
      await route.fallback();
    });
    await page.goto("/digest");
    await expect(page.locator(".loading")).toBeVisible();
    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
    expect(results.violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => v.id)).toEqual([]);
    release();
  });
});

test.describe("a story and the reader have a Back link", () => {
  const back = (page: import("@playwright/test").Page) => page.locator("main").getByRole("link", { name: "Back", exact: true });

  test("from a list it returns to the same view and section, not to a default list", async ({ page }) => {
    await page.goto("/digest?v=latest&s=business");
    await page.locator("a.item").first().click();
    await expect(page).toHaveURL(/\/story\/1$/);
    await back(page).click();
    await expect(page).toHaveURL(/\/digest\?v=latest&s=business$/);
    await expect(page.getByRole("link", { name: "Business" }).first()).toHaveAttribute("aria-current", "page");
  });

  test("a pasted link has nothing to go back to: it leads to the Digest", async ({ page }) => {
    await page.goto("/story/1");
    await expect(back(page)).toHaveAttribute("href", "/digest");
    await back(page).click();
    await expect(page).toHaveURL(/\/digest$/);
    await expect(page.getByRole("heading", { level: 1, name: "Digest" })).toBeVisible();
  });

  test("the reader goes back to the story it was opened from", async ({ page }) => {
    await page.goto("/story/1");
    await page.getByRole("link", { name: "Read here" }).click();
    await expect(page).toHaveURL(/\/read\?url=/);
    await back(page).click();
    await expect(page).toHaveURL(/\/story\/1$/);
    await expect(page.getByTestId("claims")).toBeVisible();
  });

  test("it is there while the story loads, when it fails and when it does not exist", async ({ page }) => {
    await mockApi(page, { "/stories/99": () => ({ status: 404, body: { detail: "story not found" } }) });
    await page.goto("/story/99");
    await expect(page.getByText("This story does not exist.")).toBeVisible();
    await expect(back(page)).toBeVisible();
    await mockApi(page, { "/stories/1": () => ({ status: 500, body: { detail: "x" } }) });
    await page.goto("/story/1");
    await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
    await expect(back(page)).toBeVisible();
    await mockApi(page, { "/read": () => ({ status: 403, body: { detail: { original_url: "https://news.example/1" } } }) });
    await page.goto("/read?url=https%3A%2F%2Fnews.example%2F1");
    await expect(back(page)).toBeVisible();
  });

  test("it is a 44 px target, comes first in the page for the keyboard and says Volver in Spanish", async ({ page }) => {
    await page.goto("/settings");
    await page.locator("fieldset").first().getByLabel("Español").check();
    await page.goto("/story/1");
    const link = page.locator("main").getByRole("link", { name: "Volver", exact: true });
    await expect(link).toBeVisible();
    expect((await link.boundingBox())!.height).toBeGreaterThanOrEqual(44);
    const first = await page.locator("main a, main button").first().textContent();
    expect(first?.trim()).toBe("Volver");
    await link.focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/digest$/);
  });

  test("on a wide screen it takes the row above the claims and the sources, and nothing overlaps", async ({ page }) => {
    for (const width of [390, 1024, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/story/1");
      const [b, c, p] = [await back(page).boundingBox(), await page.getByTestId("claims").boundingBox(), await page.locator(".panel").boundingBox()];
      expect(c!.y, `${width}px claims below Back`).toBeGreaterThanOrEqual(b!.y + b!.height - 1);
      expect(p!.y, `${width}px sources below Back`).toBeGreaterThanOrEqual(b!.y + b!.height - 1);
      expect(b!.x, `${width}px Back aligned with the title`).toBeLessThanOrEqual(c!.x);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
    }
  });

  test("a click with a modifier key is left to the browser", async ({ page }) => {
    await page.goto("/digest");
    await page.locator("a.item").first().click();
    await expect(page).toHaveURL(/\/story\/1$/);
    const [popup] = await Promise.all([page.context().waitForEvent("page"), back(page).click({ modifiers: ["Control"] })]);
    await popup.close();
    await expect(page).toHaveURL(/\/story\/1$/); // this tab did not move
  });
});

test.describe("weather in the header", () => {
  test("without a place it offers to add one, asks nobody anything and goes to the setting", async ({ page }) => {
    const log = await mockWeather(page);
    await page.goto("/digest");
    const add = page.locator(".header").getByRole("link", { name: "Add weather" });
    await expect(add).toHaveAttribute("href", "/settings#weather");
    await page.waitForLoadState("networkidle");
    expect([log.forecast, log.search, log.reverse].map((l) => l.length)).toEqual([0, 0, 0]); // nothing is called until a place is chosen
    await add.click();
    await expect(page).toHaveURL(/\/settings#weather$/);
    await expect(page.getByRole("heading", { name: "Weather", level: 2 })).toBeInViewport();
  });

  test("a city found by name is chosen, shown with its range and sky, and kept across a reload", async ({ page }) => {
    const log = await mockWeather(page);
    await page.goto("/settings");
    await page.getByLabel("Search for a city").fill("Santiago");
    await page.getByRole("button", { name: "Search" }).click();
    await expect(page.getByRole("list", { name: "Choose a place" }).getByRole("button")).toHaveText(["Santiago, Santiago Metropolitan, Chile", "Santiago, Dominican Republic"]);
    await page.getByRole("button", { name: "Santiago, Santiago Metropolitan, Chile" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Weather set to Santiago." })).toBeVisible();
    const header = page.locator(".header .weather");
    await expect(header.locator(".city")).toHaveText("Santiago");
    await expect(header.locator(".range")).toHaveText("12°/21°");
    await expect(header).toHaveAccessibleName("Partly cloudy, Santiago, minimum 12°, maximum 21°");
    expect(log.search[0].searchParams.get("name")).toBe("Santiago");
    expect(log.search[0].searchParams.get("language")).toBe("en");
    const asked = log.forecast[log.forecast.length - 1].searchParams;
    expect([asked.get("latitude"), asked.get("longitude"), asked.get("forecast_days"), asked.get("timezone")]).toEqual(["-33.46", "-70.65", "1", "auto"]);
    expect(await page.evaluate(() => JSON.parse(localStorage.getItem("now.place")!))).toEqual(SANTIAGO);
    await page.reload();
    await expect(page.locator(".header .weather .range")).toHaveText("12°/21°");
    await page.goto("/digest"); // and it is the same on every page
    await expect(page.locator(".header .weather .city")).toHaveText("Santiago");
  });

  test("a search with no result, or one that fails, says so and chooses nothing", async ({ page }) => {
    await mockWeather(page, { search: () => ({ status: 200, body: {} }) });
    await page.goto("/settings");
    await page.getByLabel("Search for a city").fill("Zzzzzz");
    await page.getByRole("button", { name: "Search" }).click();
    await expect(page.getByText("No city found with that name.")).toBeVisible();
    await mockWeather(page, { search: () => ({ status: 500, body: {} }) });
    await page.getByRole("button", { name: "Search" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "The search failed. Try again." })).toBeVisible();
    await expect(page.locator(".header").getByRole("link", { name: "Add weather" })).toBeVisible();
    await page.getByLabel("Search for a city").fill("a"); // one letter is not a search
    await expect(page.getByRole("button", { name: "Search" })).toBeDisabled();
  });

  test("the browser's position is rounded before anything uses it, and a name is looked up for it", async ({ page, context }) => {
    const log = await mockWeather(page);
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation({ latitude: -33.456941, longitude: -70.648273 });
    await page.goto("/settings");
    await page.getByRole("button", { name: "Use my location" }).click();
    await expect(page.locator(".header .weather .city")).toHaveText("Santiago");
    const sent = [...log.forecast, ...log.reverse].map((url) => url.search).join(" ");
    expect(sent).not.toContain("33.4569");
    expect(sent).not.toContain("70.6482");
    expect(log.reverse[0].searchParams.get("latitude")).toBe("-33.46");
    expect(await page.evaluate(() => JSON.parse(localStorage.getItem("now.place")!))).toEqual(SANTIAGO);
  });

  test("when the name service fails the place is still usable, called 'Your location'", async ({ page, context }) => {
    await mockWeather(page, { reverse: () => ({ status: 500, body: {} }) });
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation({ latitude: 40.4, longitude: -3.7 });
    await page.goto("/settings");
    await page.getByRole("button", { name: "Use my location" }).click();
    await expect(page.locator(".header .weather .city")).toHaveText("Your location");
    await expect(page.locator(".header .weather .range")).toHaveText("12°/21°");
  });

  test("a refused location is explained and leaves everything as it was", async ({ page, context }) => {
    await mockWeather(page);
    await context.clearPermissions();
    await page.addInitScript(() => {
      navigator.geolocation.getCurrentPosition = (_ok, fail) => fail?.({ code: 1, PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3, message: "denied" } as GeolocationPositionError);
    });
    await page.goto("/settings");
    await page.getByRole("button", { name: "Use my location" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "did not share your location" })).toBeVisible();
    await expect(page.locator(".header").getByRole("link", { name: "Add weather" })).toBeVisible();
    await page.addInitScript(() => {
      navigator.geolocation.getCurrentPosition = (_ok, fail) => fail?.({ code: 2, PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3, message: "n/a" } as GeolocationPositionError);
    });
    await page.reload();
    await page.getByRole("button", { name: "Use my location" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "could not be found" })).toBeVisible();
  });

  test("a forecast that fails or has an unknown shape leaves the city and says it is unavailable", async ({ page }) => {
    await withPlace(page);
    for (const bad of [{ status: 500, body: {} }, { status: 200, body: { daily: { temperature_2m_max: ["hot"] } } }]) {
      await mockWeather(page, { forecast: () => bad });
      await page.goto("/digest");
      await expect(page.locator(".header .weather .city")).toHaveText("Santiago");
      await expect(page.locator(".header .weather .range")).toHaveText("—");
      await expect(page.locator(".header .weather")).toHaveAccessibleName("Santiago, weather unavailable");
      await expect(page.locator("a.item").first()).toBeVisible(); // the news do not depend on it
    }
  });

  test("removing the place goes back to the offer and forgets it", async ({ page }) => {
    await mockWeather(page);
    await withPlace(page);
    await page.goto("/settings");
    await expect(page.getByText("The header shows the weather in Santiago.")).toBeVisible();
    await page.getByRole("button", { name: "Remove place" }).click();
    await expect(page.locator(".header").getByRole("link", { name: "Add weather" })).toBeVisible();
    await page.reload();
    await expect(page.locator(".header").getByRole("link", { name: "Add weather" })).toBeVisible();
  });

  test("a stored place that is not valid is ignored, and no request is made for it", async ({ page }) => {
    const log = await mockWeather(page);
    for (const bad of [{ name: "X", lat: 999, lon: 0 }, { name: "", lat: 1, lon: 1 }, { name: "A".repeat(200), lat: 1, lon: 1 }, "junk", [1, 2]]) {
      await page.addInitScript((value) => window.localStorage.setItem("now.place", typeof value === "string" ? value : JSON.stringify(value)), bad);
      await page.goto("/digest");
      await expect(page.locator(".header").getByRole("link", { name: "Add weather" })).toBeVisible();
    }
    await page.waitForLoadState("networkidle");
    expect(log.forecast).toHaveLength(0);
  });

  test("in Spanish: the offer, the sky, the range and the settings", async ({ page }) => {
    await mockWeather(page);
    await page.goto("/settings");
    await page.locator("fieldset").first().getByLabel("Español").check();
    await expect(page.locator(".header").getByRole("link", { name: "Añadir clima" })).toBeVisible();
    await withPlace(page);
    await page.goto("/digest");
    await expect(page.locator(".header .weather")).toHaveAccessibleName("Parcialmente nublado, Santiago, mínima 12°, máxima 21°");
    await page.goto("/settings");
    await expect(page.getByRole("heading", { name: "Clima", level: 2 })).toBeVisible();
    await expect(page.getByLabel("Buscar una ciudad")).toBeVisible();
    await page.getByLabel("Buscar una ciudad").fill("Santiago");
    await page.getByRole("button", { name: "Buscar" }).click();
    await expect.poll(async () => page.evaluate(() => document.querySelectorAll(".weather-results button").length)).toBe(2);
  });

  test("only the weather hosts are called, only after a place is chosen, with no referrer and no cookies", async ({ page }) => {
    await mockWeather(page);
    await withPlace(page);
    const foreign: { host: string; referer: string | undefined }[] = [];
    page.on("request", (request) => {
      const url = new URL(request.url());
      if (url.hostname !== "127.0.0.1") foreign.push({ host: url.hostname, referer: request.headers()["referer"] });
    });
    for (const path of ["/", "/digest", "/story/1", "/settings", "/sources"]) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
    }
    expect(new Set(foreign.map((f) => f.host))).toEqual(new Set(["api.open-meteo.com"]));
    expect(foreign.every((f) => f.referer === undefined)).toBe(true);
  });

  test("the production headers allow exactly these hosts and the position, and nothing violates them", async ({ page }) => {
    await mockWeather(page);
    await withPlace(page);
    await page.addInitScript(() => {
      const seen: string[] = [];
      (window as unknown as { __csp: string[] }).__csp = seen;
      document.addEventListener("securitypolicyviolation", (e) => seen.push(`${e.violatedDirective} ${e.blockedURI}`));
    });
    const response = await page.goto("/settings");
    const csp = response!.headers()["content-security-policy"];
    expect(csp).toContain("connect-src 'self' https://api.open-meteo.com https://geocoding-api.open-meteo.com https://api.bigdatacloud.net;");
    expect(csp).not.toMatch(/\*/);
    expect(response!.headers()["permissions-policy"]).toContain("geolocation=(self)");
    await page.getByLabel("Search for a city").fill("Santiago");
    await page.getByRole("button", { name: "Search" }).click();
    await page.getByRole("button", { name: "Santiago, Santiago Metropolitan, Chile" }).click();
    await page.goto("/digest");
    await page.waitForLoadState("networkidle");
    expect(await page.evaluate(() => (window as unknown as { __csp: string[] }).__csp)).toEqual([]);
  });

  test("on a wide screen it is in the header and on a phone in a strip under it; the header stays one row at every width", async ({ page }) => {
    await mockWeather(page);
    await withPlace(page, { name: "Villa Santa Cruz de la Sierra Alta", lat: -17.8, lon: -63.2 });
    for (const lang of ["English", "Español"]) {
      await page.goto("/settings");
      await page.locator("fieldset").first().getByLabel(lang).check();
      for (const [width, wide] of [[1920, true], [1440, true], [1280, true], [1024, true], [1023, false], [800, false], [768, false], [700, false], [577, false], [576, false], [390, false], [360, false]] as const) {
        await page.setViewportSize({ width, height: 700 });
        await page.goto("/digest");
        await expect(page.locator(".header .weather .range")).toHaveCount(1);
        const inHeader = await page.locator(".header .weather").isVisible();
        const inStrip = await page.locator(".weather-strip .weather").isVisible();
        expect([inHeader, inStrip], `${width}px ${lang}`).toEqual([wide, !wide]);
        const header = await page.locator(".header").boundingBox();
        expect(header!.height, `${width}px ${lang}: header is one row`).toBeLessThan(70);
        expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `${width}px ${lang}: overflow`).toBeLessThanOrEqual(0);
        const visible = page.locator(wide ? ".header .weather" : ".weather-strip .weather");
        const box = await visible.boundingBox();
        expect(box!.height).toBeGreaterThanOrEqual(44);
        expect(box!.x + box!.width, `${width}px ${lang}: inside the window`).toBeLessThanOrEqual(width);
        // the content stays inside the header's own width, which is the reading column's below 64 rem
        const inner = await page.locator(".header-inner").boundingBox();
        expect(box!.x + box!.width, `${width}px ${lang}: inside the header's own width`).toBeLessThanOrEqual(inner!.x + inner!.width);
        if (wide) {
          // the theme button is still at the right edge and nothing overlaps it
          const theme = await page.locator(".header .theme-button").boundingBox();
          expect(theme!.x + theme!.width, `${width}px ${lang}: theme button inside the header`).toBeLessThanOrEqual(inner!.x + inner!.width);
          expect(box!.x + box!.width, `${width}px ${lang}: left of the theme button`).toBeLessThanOrEqual(theme!.x + 1);
          const nav = await page.locator(".header .nav").boundingBox();
          expect(nav!.x + nav!.width, `${width}px ${lang}: right of the links`).toBeLessThanOrEqual(box!.x + 1);
        }
      }
    }
  });

  test("the strip scrolls away with the page and the header stays", async ({ page }) => {
    await mockWeather(page);
    await withPlace(page);
    await page.setViewportSize({ width: 390, height: 600 });
    await page.goto("/digest");
    await expect(page.locator("a.item").first()).toBeVisible();
    const before = await page.locator(".weather-strip .weather").boundingBox();
    expect(before!.y).toBeGreaterThan(50);
    await page.evaluate(() => window.scrollTo(0, 400));
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(50);
    const after = await page.locator(".weather-strip .weather").boundingBox();
    expect(after!.y + after!.height).toBeLessThan(0);
    expect((await page.locator(".header").boundingBox())!.y).toBe(0);
  });

  test("a keyboard user reaches it between the links and the theme button, and Enter opens the setting", async ({ page }) => {
    await mockWeather(page);
    await withPlace(page);
    await page.goto("/digest");
    await expect(page.locator(".header .weather .range")).toHaveText("12°/21°");
    await page.locator(".header .nav a").last().focus();
    await page.keyboard.press("Tab");
    await expect(page.locator(".header .weather")).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/settings#weather$/);
  });

  test("axe: no violations with a place chosen, with results listed, in both palettes", async ({ browser, baseURL }) => {
    for (const scheme of ["light", "dark"] as const) {
      const context = await browser.newContext({ colorScheme: scheme, baseURL });
      const page = await context.newPage();
      await mockApi(page);
      await mockWeather(page);
      await withPlace(page);
      for (const width of [1280, 390]) {
        await page.setViewportSize({ width, height: 800 });
        await page.goto("/digest");
        await expect(page.locator(".header .weather .range, .weather-strip .weather .range").first()).toHaveText("12°/21°");
        let results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
        expect(results.violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target.join(" ")).join(",")}`), `${scheme} ${width} digest`).toEqual([]);
        await page.goto("/settings");
        await page.getByLabel("Search for a city").fill("Santiago");
        await page.getByRole("button", { name: "Search" }).click();
        await expect(page.locator(".weather-results button")).toHaveCount(2);
        results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
        expect(results.violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target.join(" ")).join(",")}`), `${scheme} ${width} settings`).toEqual([]);
      }
      await context.close();
    }
  });
});
