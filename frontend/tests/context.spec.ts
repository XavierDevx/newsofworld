import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { dossier, mockContext } from "./context-fixtures";
import { mockApi } from "./fixtures";

const words = (text: string) => ({ es: text, en: text });

test.describe("context pages", () => {
  test.beforeEach(async ({ page }) => {
    await mockApi(page);
    await mockContext(page);
  });

  test("the list leads to a dossier", async ({ page }) => {
    await page.goto("/context");
    await page.getByRole("main").getByRole("link", { name: "The harbour closes" }).click();
    await expect(page).toHaveURL(/\/context\/harbour$/);
    await expect(page.getByRole("heading", { level: 1, name: "The harbour closes" })).toBeVisible();
    await expect(page).toHaveTitle("The harbour closes, NOW");
  });

  test("an empty index says nothing is published yet", async ({ page }) => {
    await mockContext(page, []);
    await page.goto("/context");
    await expect(page.getByText("Nothing is published yet.")).toBeVisible();
  });

  test("the current fact is selected on arrival, and a draft says so", async ({ page }) => {
    await page.goto("/context/harbour");
    const line = page.getByRole("group", { name: "How we got here" });
    await expect(line.getByRole("button", { name: /Fact today/ })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByText(/^Draft:/)).toBeVisible();
    await expect(page.locator(".context-columns").getByRole("link", { name: /The current headline/ })).toHaveAttribute("rel", "noopener noreferrer");
  });

  test("an earlier fact shows its relation and its news", async ({ page }) => {
    await page.goto("/context/harbour");
    await page.getByRole("button", { name: /Fact mid/ }).click();
    const detail = page.locator(".context-detail");
    await expect(detail).toContainText("3 January 2026");
    await expect(detail).toContainText("cause (stated, per a search summary)");
    await expect(detail.getByRole("link", { name: /Outlet E2/ }).first()).toHaveAttribute("href", "https://news.example/E2");
    await page.getByRole("button", { name: /Fact old/ }).click();
    await expect(detail).toContainText("precedent (inferred)");
    await expect(detail).toContainText("May 2015");
  });

  test("the gap is on the line, and the footer puts the local position first", async ({ page }) => {
    await page.goto("/context/harbour");
    await expect(page.getByText("Nothing gathered in between")).toBeVisible();
    await expect(page.locator(".context-positions li").first()).toContainText("Local government");
    await expect(page.locator(".context-unconfirmed")).toContainText("No linked source supports these notes.");
    await expect(page.locator(".context-unconfirmed")).toContainText("How many ships there were");
  });

  test("a fact can be chosen with the keyboard", async ({ page }) => {
    await page.goto("/context/harbour");
    await page.getByRole("button", { name: /Fact old/ }).focus();
    await page.keyboard.press("Enter");
    await expect(page.locator(".context-detail")).toContainText("Fact old");
  });

  for (const path of ["/context/nope", "/context/Nope!"]) {
    test(`an unknown dossier (${path}) says it does not exist`, async ({ page }) => {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1, name: "This dossier does not exist." })).toBeVisible();
    });
  }

  test("in Spanish", async ({ page }) => {
    await page.addInitScript(() => window.localStorage.setItem("now.interfaceLanguage", "es"));
    await page.goto("/context/harbour");
    await expect(page.getByRole("group", { name: "Cómo llegamos aquí" })).toBeVisible();
    await page.getByRole("button", { name: /Hecho mid/ }).click();
    await expect(page.locator(".context-detail")).toContainText("causa (lo dice la fuente, según un resumen de búsqueda)");
  });

  test("a narrow phone never scrolls sideways", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    for (const path of ["/context", "/context/harbour"]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
    }
  });

  for (const scheme of ["light", "dark"] as const) {
    test(`no accessibility violations (${scheme})`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto("/context/harbour");
      await expect(page.getByRole("heading", { level: 1, name: dossier.title.en })).toBeVisible();
      expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
    });
  }
});

test("the header stays one row on a 360 px phone in Spanish", async ({ page }) => {
  await mockApi(page);
  await mockContext(page);
  await page.addInitScript(() => window.localStorage.setItem("now.interfaceLanguage", "es"));
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto("/context");
  await expect(page.getByRole("link", { name: "Contexto" })).toBeVisible();
  expect((await page.locator(".header-inner").boundingBox())!.height).toBeLessThan(70);
});

const concepts = [
  {
    id: "Q1",
    name: words("Aduana"),
    why: words("La aduana une ambos"),
    evidence: ["E1"],
    other: words("La huelga de aduanas"),
    also_in: [],
  },
  {
    id: "Q2",
    name: words("Dragado"),
    why: words("El dragado une ambos"),
    evidence: ["E2"],
    other: null,
    also_in: [{ id: "channel", title: words("El canal") }],
  },
];

test.describe("concept graph", () => {
  test.beforeEach(async ({ page }) => {
    await mockApi(page);
    await mockContext(page, [{ ...dossier, concepts }]);
  });

  test("a concept explains its link, cites it and names the other event", async ({ page }) => {
    await page.goto("/context/harbour");
    await page.getByRole("button", { name: "What it connects to" }).click();
    const panel = page.locator(".graph-panel");
    await expect(panel).toContainText("La aduana une ambos");
    await expect(panel.getByRole("link", { name: /Outlet E1/ })).toBeVisible();
    await expect(panel).toContainText("La huelga de aduanas");
    await expect(panel).toContainText("No dossier yet");
    await page.locator(".graph").getByRole("button", { name: "Dragado" }).click();
    await expect(panel.getByRole("link", { name: "El canal" })).toHaveAttribute("href", "/context/channel");
    await page.getByRole("button", { name: "How we got here" }).click();
    await expect(page.locator(".context-detail")).toBeVisible();
  });

  test("a concept can be chosen with the keyboard", async ({ page }) => {
    await page.goto("/context/harbour");
    await page.getByRole("button", { name: "What it connects to" }).press("Enter");
    await page.locator(".graph").getByRole("button", { name: "Dragado" }).press("Enter");
    await expect(page.locator(".graph-panel")).toContainText("El dragado une ambos");
  });

  test("a narrow phone scrolls the drawing, not the page", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await page.goto("/context/harbour");
    await page.getByRole("button", { name: "What it connects to" }).click();
    await expect(page.locator(".graph")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  });

  test("no accessibility violations, and no blocked style", async ({ page }) => {
    const blocked: string[] = [];
    page.on("console", (m) => /Content Security Policy/.test(m.text()) && blocked.push(m.text()));
    await page.goto("/context/harbour");
    await page.getByRole("button", { name: "What it connects to" }).click();
    await expect(page.locator(".graph-panel")).toBeVisible();
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
    expect(blocked).toEqual([]);
  });
});

test("a dossier without concepts has no graph", async ({ page }) => {
  await mockApi(page);
  await mockContext(page);
  await page.goto("/context/harbour");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("button", { name: "What it connects to" })).toHaveCount(0);
});

test("the timeline is one straight thin line, whatever the dates take", async ({ page }) => {
  await mockApi(page);
  const long = { ...dossier, events: dossier.events.map((e) => (e.id === "today" ? { ...e, date: "2026-12-28" } : e.id === "old" ? { ...e, date: "2015" } : e)) };
  await mockContext(page, [long]);
  await page.addInitScript(() => window.localStorage.setItem("now.interfaceLanguage", "es"));
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto("/context/harbour");
  const marks = page.locator(".timeline-mark");
  await expect(marks).toHaveCount(4);
  const tops = await marks.evaluateAll((all) => all.map((m) => Math.round(m.getBoundingClientRect().top)));
  expect(new Set(tops).size).toBe(1);
  const sides = await page.locator(".timeline-gap .timeline-mark").evaluate((m) => {
    const line = getComputedStyle(m, "::before");
    return [line.borderTopStyle, line.borderLeftStyle, line.borderBottomStyle];
  });
  expect(sides).toEqual(["dashed", "none", "none"]);
});

test.describe("after the review", () => {
  test.beforeEach(async ({ page }) => {
    await mockApi(page);
    await mockContext(page, [{ ...dossier, concepts }]);
  });

  test("a relation names the fact it points at, and leads there", async ({ page }) => {
    await page.goto("/context/harbour");
    await page.getByRole("button", { name: /Fact old/ }).click();
    const detail = page.locator(".context-detail");
    await detail.getByRole("button", { name: "Fact today (28 December 2026)" }).click();
    await expect(page.getByRole("button", { name: /28 December 2026 Fact today/ })).toHaveAttribute("aria-pressed", "true");
    await expect(detail).toContainText("Fact today");
  });

  test("a shared concept is never worded as cause", async ({ page }) => {
    await page.goto("/context/harbour");
    await page.getByRole("button", { name: "What it connects to" }).click();
    const panel = page.locator(".graph-panel");
    await expect(panel).toContainText("Another event with this concept: La huelga de aduanas.");
    await expect(panel).not.toContainText("Leads to");
    await expect(panel).not.toContainText("it leads to");
  });

  test("the key speaks of a dashed line only when one is drawn", async ({ page }) => {
    await mockContext(page, [{ ...dossier, concepts: [{ ...concepts[0]!, other: null }] }]);
    await page.goto("/context/harbour");
    await page.getByRole("button", { name: "What it connects to" }).click();
    await expect(page.locator(".graph-panel")).toContainText("A solid line");
    await expect(page.locator(".graph-panel")).not.toContainText("dashed");
  });

  test("the list marks a draft, and the page shows the licence and the end of the road", async ({ page }) => {
    await page.goto("/context");
    await expect(page.locator(".context-list li")).toContainText("Draft");
    await page.goto("/context/harbour");
    await expect(page.getByText("Licence: Test licence 1.0")).toBeVisible();
    await expect(page.getByText("End of the road: nothing earlier has been gathered.")).toBeVisible();
    await expect(page.locator(".context-unconfirmed ul")).toHaveCSS("list-style-type", "disc");
  });

  test("hidden earlier facts are announced, and only when hidden", async ({ page }) => {
    const hint = page.getByText("Scroll the line back for earlier facts.");
    await page.goto("/context/harbour");
    await expect(page.locator(".timeline")).toBeVisible();
    await expect(hint).toHaveCount(0);
    await page.setViewportSize({ width: 360, height: 740 });
    await expect(hint).toBeVisible();
  });

  test("the drawing's text stays in its boxes with a large default font", async ({ page }) => {
    await page.goto("/context/harbour");
    await page.getByRole("button", { name: "What it connects to" }).click();
    await page.evaluate(() => (document.documentElement.style.fontSize = "200%"));
    const clipped = await page
      .locator(".graph-box")
      .evaluateAll((all) => all.filter((b) => b.scrollHeight > b.clientHeight).length);
    expect(clipped).toBe(0);
  });
});
