// Only for a build with VITE_READER=off (Task 35, T6):  VITE_READER=off npm run e2e -- reader-off
// src/reader.test.ts covers the same switch in the normal run.
import { expect, test } from "@playwright/test";
import { mockApi } from "./fixtures";

test.skip(process.env.VITE_READER !== "off", "needs a build with VITE_READER=off");

test("no Read here link, and /read is a calm page that asks the API nothing", async ({ page }) => {
  await mockApi(page);
  const asked: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/api/read") asked.push(request.url());
  });
  await page.goto("/story/1");
  await expect(page.getByTestId("claims")).toBeVisible();
  await expect(page.getByRole("link", { name: "Read here" })).toHaveCount(0);
  await page.goto("/read?url=https%3A%2F%2Fnews.example%2F3");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Reading here is paused. Open the original from the story page.");
  await expect(page.getByRole("link", { name: "Back" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(0);
  expect(asked).toEqual([]);
});
