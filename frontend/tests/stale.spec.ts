// The old-news line (Task 35, T7): the header as the Worker sends it, read by the page.
import { expect, test } from "@playwright/test";
import { card, mockApi } from "./fixtures";

/** Answer the lists with the Worker's header, in the format publish.py stamps. */
async function published(page: import("@playwright/test").Page, hoursAgo: number | null, stories = [card(1, true)]) {
  await mockApi(page);
  await page.route(/\/api\/(digest|stories)(\?|$)/, (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      headers:
        hoursAgo === null
          ? {}
          : { "X-Snapshot-Published": new Date(Date.now() - hoursAgo * 3600_000).toISOString().replace("Z", "123+00:00") },
      body: JSON.stringify({ stories, end: true }),
    }),
  );
}

const LINE = /News last updated \d+ hours ago/;

test("an old snapshot says how old it is, on every view of the Digest", async ({ page }) => {
  await published(page, 11.5);
  for (const path of ["/digest", "/digest?v=latest", "/digest?v=week&s=chile"]) {
    await page.goto(path);
    await expect(page.getByText("News last updated 11 hours ago")).toBeVisible();
  }
});

test("an old and empty list says it too, in Spanish", async ({ page }) => {
  await page.addInitScript(() => window.localStorage.setItem("now.interfaceLanguage", "es"));
  await published(page, 30, []);
  await page.goto("/digest");
  await expect(page.getByText("Noticias actualizadas por última vez hace 30 horas")).toBeVisible();
});

for (const [name, age] of [["a fresh snapshot", 8.9], ["a live API with no header", null]] as const) {
  test(`${name} shows no line`, async ({ page }) => {
    await published(page, age);
    await page.goto("/digest");
    await expect(page.getByText("That is everything for the last 24 hours.")).toBeVisible();
    await expect(page.getByText(LINE)).toHaveCount(0);
  });
}
