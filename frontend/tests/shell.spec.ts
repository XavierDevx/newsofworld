// The shell around the screens: header, footer, theme, language, offline and safety headers.
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { mockContext } from "./context-fixtures";
import { mockWeather, SANTIAGO, withPlace } from "./fixtures";
import { mockNews, row } from "./news-fixtures";

test.beforeEach(async ({ page }) => {
  await mockContext(page);
  await mockNews(page);
});

const SCREENS = ["/", "/?c=chile", "/?c=eventos", "/?q=headline", "/context/harbour", "/sources", "/settings", "/nowhere"];

test("sources show profiles with provenance, countries by name and no score", async ({ page }) => {
  await page.goto("/sources");
  await expect(page.getByRole("heading", { name: "The Harbour Post" })).toBeVisible();
  const terms = await page.locator("dt").allTextContents();
  expect(new Set(terms)).toEqual(new Set(["Country", "Language", "Type", "Ownership", "Editorial line", "Quality", "Where this comes from"]));
  await expect(page.locator("dd").first()).toHaveText("Chile");
  await expect(page.getByText("There is no left-right rating.")).toBeVisible();
});

test("a malformed fragment on /sources does not crash the page", async ({ page }) => {
  await page.goto("/sources#%E0%A4%A");
  await expect(page.getByRole("heading", { level: 1, name: "Sources" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "The Harbour Post" })).toBeVisible();
});

test("the app works when localStorage throws, and the language still switches for the session", async ({ page }) => {
  await page.addInitScript(() => {
    const fail = () => {
      throw new DOMException("blocked", "SecurityError");
    };
    Object.defineProperty(window, "localStorage", { get: fail });
  });
  await page.goto("/settings");
  await page.locator("fieldset").first().getByLabel("Español").check();
  await expect(page.getByRole("heading", { name: "Ajustes" })).toBeVisible();
});

test("long unbroken strings do not widen the page", async ({ page }) => {
  const long = "Unbrokenstring".repeat(30);
  await mockNews(page, { rows: [{ ...row(1), title: long, extract: long }] });
  await page.setViewportSize({ width: 320, height: 700 });
  await page.goto("/");
  await page.getByRole("button", { name: "Excerpt" }).click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
});

test("titles are never hyphenated by the browser, and use a comma", async ({ page }) => {
  await page.goto("/settings");
  await expect(page).toHaveTitle("Settings, NOW");
  await page.goto("/");
  await expect(page.locator(".news h2").first()).toHaveCSS("hyphens", "manual");
});

test("the language is stored, the lang attribute follows it, and the browser's is the default", async ({ page, browser, baseURL }) => {
  await page.goto("/settings");
  await page.locator("fieldset").first().getByLabel("Español").check();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "es");
  const context = await browser.newContext({ locale: "es-CL", baseURL });
  const spanish = await context.newPage();
  await mockNews(spanish);
  await mockContext(spanish);
  await spanish.goto("/");
  await expect(spanish.getByRole("navigation", { name: "Categorías" })).toBeVisible();
  await context.close();
});

test("nothing leaves the page", async ({ page }) => {
  const foreign: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).hostname !== "127.0.0.1") foreign.push(request.url());
  });
  for (const path of SCREENS) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
  }
  expect(foreign).toEqual([]);
});

test("the production CSP is served and nothing on any screen violates it", async ({ page }) => {
  await page.addInitScript(() => {
    const seen: string[] = [];
    (window as unknown as { __csp: string[] }).__csp = seen;
    document.addEventListener("securitypolicyviolation", (e) => seen.push(`${e.violatedDirective} ${e.blockedURI}`));
  });
  const response = await page.goto("/");
  expect(response?.headers()["content-security-policy"]).toContain("default-src 'none'");
  expect(response?.headers()["referrer-policy"]).toBe("no-referrer");
  const violations: string[] = [];
  for (const path of SCREENS) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    violations.push(...(await page.evaluate(() => (window as unknown as { __csp: string[] }).__csp)));
  }
  expect(violations).toEqual([]);
});

test("the service worker is stamped per build and caches the shell only, never the news", async ({ page }) => {
  await page.goto("/");
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload(); // now controlled by the worker
  await expect(page.locator(".news > li").first()).toBeVisible();
  const cached = await page.evaluate(async () => {
    const out: Record<string, string[]> = {};
    for (const name of await caches.keys()) out[name] = (await (await caches.open(name)).keys()).map((r) => new URL(r.url).pathname);
    return out;
  });
  const names = Object.keys(cached);
  expect(names).toHaveLength(1);
  expect(names[0]).toMatch(/^now-shell-[0-9a-f]{12}$/);
  const paths = cached[names[0]!]!;
  expect(paths).toContain("/");
  expect(paths.every((p) => p === "/" || p.startsWith("/assets/") || /\.(svg|webmanifest)$/.test(p))).toBe(true);
});

test("offline works after a single visit, and opening the font licence does not replace the app", async ({ page, context }) => {
  await page.goto("/settings");
  await page.evaluate(async () => void (await navigator.serviceWorker.ready));
  await page.reload();
  await page.goto("/third-party/source-serif-4-OFL.txt");
  await context.setOffline(true);
  await page.goto("/settings");
  await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
});

test("keyboard: skip link, visible focus, header order, and focus moves to the page on a route change", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".news > li").first()).toBeVisible(); // settled: a Tab before that can restart from the top
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  const names: string[] = [];
  for (let i = 0; i < 5; i++) {
    await page.keyboard.press("Tab");
    names.push(await page.evaluate(() => document.activeElement!.getAttribute("aria-label") ?? ""));
  }
  expect(names.slice(0, 3)).toEqual(["NOW", "Search", "ES: cambiar a español"]);
  expect(names[3]).toMatch(/^Theme:/);
  expect(names[4]).toBe("Settings");
  expect(await page.evaluate(() => getComputedStyle(document.activeElement!).outlineStyle)).toBe("solid");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/settings$/);
  await expect(page.locator("#content")).toBeFocused();
});

test("the focus ring of a filter is not clipped by the scrolling row", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 700 });
  await page.goto("/");
  const first = page.getByRole("navigation", { name: "Categories" }).getByRole("link").first();
  const link = (await first.boundingBox())!;
  const rowBox = (await page.locator(".sections ul").boundingBox())!;
  expect(link.y - rowBox.y).toBeGreaterThanOrEqual(4);
  expect(rowBox.y + rowBox.height - (link.y + link.height)).toBeGreaterThanOrEqual(4);
});

for (const scheme of ["light", "dark"] as const) {
  for (const locale of ["en-US", "es-CL"]) {
    test(`axe: no serious violations on any screen (${scheme}, ${locale})`, async ({ browser, baseURL }) => {
      const context = await browser.newContext({ colorScheme: scheme, locale, baseURL });
      const page = await context.newPage();
      await mockContext(page);
      await mockNews(page);
      const audit = async (label: string) => {
        const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
        const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
        expect(serious.map((v) => `${label}: ${v.id}`), JSON.stringify(serious.map((v) => v.nodes.map((n) => n.html)))).toEqual([]);
      };
      for (const path of SCREENS) {
        await page.goto(path);
        await page.waitForLoadState("networkidle");
        await audit(path);
      }
      await mockNews(page, { broken: ["latest"] });
      await page.goto("/");
      await expect(page.getByRole("alert")).toBeVisible();
      await audit("error state");
      await context.close();
    });
  }
}

test("the palettes follow the system setting, and the theme button overrides it and is remembered", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  const background = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  expect(await background()).toBe("rgb(242, 237, 224)");
  await page.emulateMedia({ colorScheme: "dark" });
  expect(await background()).toBe("rgb(30, 30, 30)");
  await page.emulateMedia({ colorScheme: "light" });
  await expect(page.locator(".header [role=status]")).toHaveText("");
  await page.getByRole("button", { name: /^Theme:/ }).click();
  await page.getByRole("button", { name: /^Theme:/ }).click(); // dark, chosen
  await expect(page.locator(".header [role=status]")).toHaveText("Theme: dark");
  await page.reload();
  expect(await background()).toBe("rgb(30, 30, 30)");
  await page.getByRole("button", { name: "Theme: dark. Switch to system" }).click();
  expect(await background()).toBe("rgb(242, 237, 224)");
});

test("the header is sticky at every width, one row, in both languages", async ({ page }) => {
  for (const [width, lang] of [[1440, "en"], [390, "en"], [360, "es"], [320, "es"]] as const) {
    await page.setViewportSize({ width, height: 600 });
    await page.goto("/");
    await page.evaluate((l) => window.localStorage.setItem("now.interfaceLanguage", l), lang);
    await page.reload();
    await expect(page.locator(".news > li").first()).toBeVisible();
    await page.evaluate(() => window.scrollTo(0, 600));
    const header = (await page.locator(".header").boundingBox())!;
    expect(header.y, `${width}: at the top after scrolling`).toBe(0);
    expect(header.height, `${width} ${lang}: one row`).toBeLessThan(70);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  }
});

test("every page ends with the licences and a link to the repository", async ({ page }) => {
  for (const path of ["/", "/sources", "/settings"]) {
    await page.goto(path);
    const footer = page.getByRole("contentinfo");
    await expect(footer.getByRole("link", { name: "PolyForm Noncommercial 1.0.0" })).toHaveAttribute("href", "https://polyformproject.org/licenses/noncommercial/1.0.0/");
    await expect(footer.getByRole("link", { name: "CC BY-NC-SA 4.0" })).toBeVisible();
    await expect(footer.getByRole("link", { name: /^GitHub/ })).toHaveAccessibleName("GitHub (opens in a new tab)");
  }
});

test("the splash is in the page before any script runs, and the app replaces it", async ({ page }) => {
  let release!: () => void;
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/assets/*.js", async (route) => {
    await held;
    await route.continue();
  });
  await page.goto("/", { waitUntil: "commit" });
  await expect(page.locator("#root > .splash")).toBeVisible();
  release();
  await expect(page.locator(".news > li").first()).toBeVisible();
  await expect(page.locator(".splash")).toHaveCount(0);
});

test("a list waiting for its file says it is loading, and gives up after 15 seconds", async ({ page }) => {
  await page.clock.install();
  await page.route("**/news/latest.json", () => new Promise(() => {}));
  await page.goto("/");
  await expect(page.locator(".loading")).toContainText("Loading");
  await page.clock.runFor(16_000);
  await expect(page.getByRole("alert")).toContainText("Could not load the news.");
});

test("without the script the page says why", async ({ browser, baseURL }) => {
  const context = await browser.newContext({ javaScriptEnabled: false, baseURL });
  const page = await context.newPage();
  await page.goto("/");
  await expect(page.locator("noscript > p")).toContainText("NOW needs JavaScript.");
  await context.close();
});

test("shared links have a preview", async ({ request }) => {
  const html = await (await request.get("/")).text();
  for (const name of ["og:title", "og:description", "og:image"]) expect(html).toContain(`property="${name}"`);
});

test.describe("weather, in Settings", () => {
  test("without a place it offers to add one, asks nobody anything and goes to the setting", async ({ page }) => {
    const log = await mockWeather(page);
    await page.goto("/settings");
    const add = page.getByRole("main").getByRole("link", { name: "Add weather" });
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
    const header = page.locator(".page .weather");
    await expect(header.locator(".city")).toHaveText("Santiago");
    await expect(header.locator(".range")).toHaveText("12°/21°");
    await expect(header).toHaveAccessibleName("Partly cloudy, Santiago, minimum 12°, maximum 21°");
    expect(log.search[0].searchParams.get("name")).toBe("Santiago");
    expect(log.search[0].searchParams.get("language")).toBe("en");
    const asked = log.forecast[log.forecast.length - 1].searchParams;
    expect([asked.get("latitude"), asked.get("longitude"), asked.get("forecast_days"), asked.get("timezone")]).toEqual(["-33.46", "-70.65", "1", "auto"]);
    expect(await page.evaluate(() => JSON.parse(localStorage.getItem("now.place")!))).toEqual(SANTIAGO);
    await page.reload();
    await expect(page.locator(".page .weather .range")).toHaveText("12°/21°");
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
    await expect(page.getByRole("main").getByRole("link", { name: "Add weather" })).toBeVisible();
    await page.getByLabel("Search for a city").fill("a"); // one letter is not a search
    await expect(page.getByRole("button", { name: "Search" })).toBeDisabled();
  });

  test("the browser's position is rounded before anything uses it, and a name is looked up for it", async ({ page, context }) => {
    const log = await mockWeather(page);
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation({ latitude: -33.456941, longitude: -70.648273 });
    await page.goto("/settings");
    await page.getByRole("button", { name: "Use my location" }).click();
    await expect(page.locator(".page .weather .city")).toHaveText("Santiago");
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
    await expect(page.locator(".page .weather .city")).toHaveText("Your location");
    await expect(page.locator(".page .weather .range")).toHaveText("12°/21°");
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
    await expect(page.getByRole("main").getByRole("link", { name: "Add weather" })).toBeVisible();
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
      await page.goto("/settings");
      await expect(page.locator(".page .weather .city")).toHaveText("Santiago");
      await expect(page.locator(".page .weather .range")).toHaveText("—");
      await expect(page.locator(".page .weather")).toHaveAccessibleName("Santiago, weather unavailable");
          }
  });

  test("removing the place goes back to the offer and forgets it", async ({ page }) => {
    await mockWeather(page);
    await withPlace(page);
    await page.goto("/settings");
    await expect(page.getByText("The weather is shown for Santiago.")).toBeVisible();
    await page.getByRole("button", { name: "Remove place" }).click();
    await expect(page.getByRole("main").getByRole("link", { name: "Add weather" })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("main").getByRole("link", { name: "Add weather" })).toBeVisible();
  });

  test("a stored place that is not valid is ignored, and no request is made for it", async ({ page }) => {
    const log = await mockWeather(page);
    for (const bad of [{ name: "X", lat: 999, lon: 0 }, { name: "", lat: 1, lon: 1 }, { name: "A".repeat(200), lat: 1, lon: 1 }, "junk", [1, 2]]) {
      await page.addInitScript((value) => window.localStorage.setItem("now.place", typeof value === "string" ? value : JSON.stringify(value)), bad);
      await page.goto("/settings");
      await expect(page.getByRole("main").getByRole("link", { name: "Add weather" })).toBeVisible();
    }
    await page.waitForLoadState("networkidle");
    expect(log.forecast).toHaveLength(0);
  });

  test("in Spanish: the offer, the sky, the range and the settings", async ({ page }) => {
    await mockWeather(page);
    await page.goto("/settings");
    await page.locator("fieldset").first().getByLabel("Español").check();
    await expect(page.getByRole("main").getByRole("link", { name: "Añadir clima" })).toBeVisible();
    await withPlace(page);
    await page.goto("/settings");
    await expect(page.locator(".page .weather")).toHaveAccessibleName("Parcialmente nublado, Santiago, mínima 12°, máxima 21°");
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
    for (const path of ["/", "/context/harbour", "/settings", "/sources"]) {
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
    await page.goto("/settings");
    await page.waitForLoadState("networkidle");
    expect(await page.evaluate(() => (window as unknown as { __csp: string[] }).__csp)).toEqual([]);
  });




  test("axe: no violations with a place chosen, with results listed, in both palettes", async ({ browser, baseURL }) => {
    for (const scheme of ["light", "dark"] as const) {
      const context = await browser.newContext({ colorScheme: scheme, baseURL });
      const page = await context.newPage();
      await mockWeather(page);
      await withPlace(page);
      for (const width of [1280, 390]) {
        await page.setViewportSize({ width, height: 800 });
        await page.goto("/settings");
        await expect(page.locator(".page .weather .range").first()).toHaveText("12°/21°");
        let results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
        expect(results.violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target.join(" ")).join(",")}`), `${scheme} ${width} chosen`).toEqual([]);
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

test("registry values are translated on the sources page", async ({ page }) => {
  await page.addInitScript(() => window.localStorage.setItem("now.interfaceLanguage", "es"));
  await page.goto("/sources");
  await expect(page.locator(".profile dd").filter({ hasText: /^privado$/i })).toHaveCount(1);
  await expect(page.locator(".profile")).not.toContainText("private");
});
