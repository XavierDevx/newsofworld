// Task 34, T1 (F1 to F4, F9): titles, story layout, focus ring, hollow dot. Synthetic data only.
import { expect, test } from "@playwright/test";
import { detail, mockApi, wire } from "./fixtures";

// nine outlets that all appear in the summary, so the sources panel is tall (F3)
const many = Array.from({ length: 9 }, (_, i) => {
  const source = { ...wire, id: `o${i}`, name: `Outlet ${i + 1}` };
  return {
    id: 20 + i,
    title: `Headline from outlet ${i + 1}`,
    url: `https://news.example/${20 + i}`,
    extract: "",
    published_at: new Date(Date.UTC(2026, 11, 9, 6 + i, 0)).toISOString(),
    agency: null,
    source,
  };
});
const manySources = {
  ...detail,
  summary: { lang: "en", claims: [{ text: "Nine outlets reported it.", article_ids: many.map((a) => a.id), supported: true, label: null }] },
  articles: many,
};

test.describe("T1 fixes: layout and type", () => {
  test.beforeEach(async ({ page }) => {
    await mockApi(page);
  });

  test("F1: the Home headlines use the reading serif, like the Digest rows", async ({ page }) => {
    await page.goto("/");
    const home = await page.locator(".home-stories .item h3").first().evaluate((el) => getComputedStyle(el).fontFamily);
    await page.goto("/digest");
    const digest = await page.locator(".item h2").first().evaluate((el) => getComputedStyle(el).fontFamily);
    expect(home).toContain("Source Serif");
    expect(home).toBe(digest);
  });

  test("F2: titles are never hyphenated by the browser", async ({ page }) => {
    const hyphens = (selector: string) => page.locator(selector).first().evaluate((el) => getComputedStyle(el).hyphens);
    await page.goto("/");
    expect(await hyphens(".home-stories .item h3")).toBe("manual");
    await page.goto("/digest");
    expect(await hyphens(".item h2")).toBe("manual");
    expect(await hyphens(".page-title")).toBe("manual");
    await page.goto("/story/1");
    expect(await hyphens("h1.page-title")).toBe("manual");
    // running text keeps its hyphenation
    expect(await hyphens(".claims p")).toBe("auto");
  });

  test("F3: on a wide story the timeline starts right under the claims, with the tall sources panel beside it", async ({ page }) => {
    await mockApi(page, { "/stories/1": () => ({ status: 200, body: manySources }) });
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto("/story/1");
    const top = await page.locator(".story-top").boundingBox();
    const timeline = await page.locator(".timeline").boundingBox();
    const panel = await page.locator(".panel").boundingBox();
    expect(panel!.height).toBeGreaterThan(top!.height + 100); // the case that opened the gap
    expect(timeline!.y - (top!.y + top!.height)).toBeLessThan(32);
    expect(timeline!.x).toBeLessThan(panel!.x); // still two columns
  });

  test("F4: the focus ring of a section chip is not clipped by the scrolling row", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 800 });
    await page.goto("/digest");
    const row = page.getByRole("navigation", { name: "Sections" });
    await expect(row.getByRole("link")).toHaveCount(7);
    for (let i = 0; i < 12; i++) {
      await page.keyboard.press("Tab");
      if (await page.evaluate(() => Boolean(document.activeElement?.closest(".sections")))) break;
    }
    const box = await page.evaluate(() => {
      const a = document.activeElement as HTMLElement;
      const style = getComputedStyle(a);
      const ring = parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset);
      const r = a.getBoundingClientRect();
      const ul = a.closest("ul")!.getBoundingClientRect(); // overflow clips at its padding box
      return { ring, aboveSpace: r.top - ul.top, belowSpace: ul.bottom - r.bottom };
    });
    expect(box.ring).toBeGreaterThan(0);
    expect(box.aboveSpace).toBeGreaterThanOrEqual(box.ring);
    expect(box.belowSpace).toBeGreaterThanOrEqual(box.ring);
  });

  test("F9: a hollow wire dot in a row is filled with the page tone, not the panel tone", async ({ page }) => {
    await page.goto("/digest");
    await expect(page.locator(".mini .dot.wire").first()).toBeVisible();
    const [dot, base] = await page.evaluate(() => [
      getComputedStyle(document.querySelector(".mini .dot.wire")!).backgroundColor,
      getComputedStyle(document.body).backgroundColor,
    ]);
    expect(dot).toBe(base);
  });
});
