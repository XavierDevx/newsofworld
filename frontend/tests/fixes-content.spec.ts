// Task 34, T1 (F5 to F8): claim markers, Sources names, block errors, mini bar. Synthetic data only.
import { expect, test, type Page } from "@playwright/test";
import { card, detail, mockApi, wire } from "./fixtures";

const es = (page: Page) => page.addInitScript(() => window.localStorage.setItem("now.interfaceLanguage", "es"));

test.describe("T1 fixes: content", () => {
  test.beforeEach(async ({ page }) => {
    await mockApi(page);
  });

  test("F5: a claim's markers stay on the line of its last word, at every phone and tablet width", async ({ page }) => {
    const long = {
      ...detail,
      summary: {
        lang: "en",
        claims: [
          { text: "A strong quake struck the coast late on Tuesday night and several towns reported damage to roads and power lines", article_ids: [2, 1, 3], supported: true, label: null },
          { text: "Casualty figures are still unconfirmed by the authorities", article_ids: [], supported: false, label: "no source" },
        ],
      },
    };
    await mockApi(page, { "/stories/1": () => ({ status: 200, body: long }) });
    await page.goto("/story/1");
    await expect(page.locator(".claims p").first()).toBeVisible();
    const lines: { width: number; split: string[] }[] = [];
    for (let width = 320; width <= 520; width += 7) {
      await page.setViewportSize({ width, height: 900 });
      const bad = await page.evaluate(() => {
        const problems: string[] = [];
        for (const p of document.querySelectorAll(".claims p")) {
          const tail = p.querySelector(".marker, .no-source");
          if (!tail) continue;
          // the last word of the claim's own text
          const walker = document.createTreeWalker(p, NodeFilter.SHOW_TEXT);
          let last: Text | null = null;
          for (let n = walker.nextNode() as Text | null; n; n = walker.nextNode() as Text | null) {
            if (!n.parentElement?.closest(".marker, .no-source") && n.data.trim()) last = n;
          }
          const range = document.createRange();
          const end = last!.data.trimEnd().length;
          const start = last!.data.lastIndexOf(" ", end - 1) + 1;
          range.setStart(last!, start);
          range.setEnd(last!, end);
          const word = range.getBoundingClientRect();
          for (const el of p.querySelectorAll(".marker, .no-source")) {
            const r = el.getBoundingClientRect();
            if (r.top > word.bottom - 2 || r.bottom < word.top + 2) problems.push(`${el.textContent} is on another line than "${last!.data.slice(start, end)}"`);
          }
        }
        return problems;
      });
      lines.push({ width, split: bad });
    }
    expect(lines.filter((l) => l.split.length > 0)).toEqual([]);
  });

  test("F6: the Sources page names countries and languages, in both interface languages", async ({ page }) => {
    const registry = {
      "/sources": () => ({
        status: 200,
        body: {
          sources: [
            { ...wire, id: "a", name: "Diario A", country: "CL", language: "es" },
            { ...wire, id: "b", name: "Paper B", country: "GB", language: "en" },
            { ...wire, id: "c", name: "Odd C", country: "INT", language: "zz-odd" },
          ],
          total: 3,
        },
      }),
    };
    await mockApi(page, registry);
    await page.goto("/sources");
    await expect(page.getByRole("heading", { name: "Odd C" })).toBeVisible();
    const values = (term: string) => page.locator(`dt:text-is("${term}") + dd`).allTextContents();
    expect(await values("Country")).toEqual(["Chile", "United Kingdom", "INT"]); // a code that is no region stays as it came
    const langs = await values("Language");
    expect(langs.slice(0, 2)).toEqual(["Spanish", "English"]);
    expect(langs).not.toContain("es");
    await es(page);
    await page.goto("/sources");
    await expect(page.getByRole("heading", { name: "Odd C" })).toBeVisible();
    expect(await values("País")).toEqual(["Chile", "Reino Unido", "INT"]);
    expect((await values("Idioma")).slice(0, 2)).toEqual(["español", "inglés"]);
  });

  test("F7: a failed Home block says which block, what to do, and retries only that block", async ({ page }) => {
    let fail = true;
    await mockApi(page, {
      "/digest": () => (fail ? { status: 500, body: {} } : { status: 200, body: { stories: [card(1, true)], end: true } }),
      "/sources": () => ({ status: 500, body: {} }),
    });
    await page.goto("/");
    await expect(page.locator(".home-stories [role=alert]")).toHaveText(/Could not load today's stories\. Check your connection, then try again\./);
    await expect(page.locator(".home-sources [role=alert]")).toHaveText(/Could not load the sources summary\. Check your connection, then try again\./);
    await expect(page.getByText("Could not load this page")).toHaveCount(0);
    fail = false;
    await page.getByRole("button", { name: "Try again: Top stories today" }).click();
    await expect(page.locator(".home-stories a.item")).toHaveCount(1);
    await expect(page.locator(".home-sources [role=alert]")).toBeVisible();
  });

  test("F7: the same, in Spanish", async ({ page }) => {
    await es(page);
    await mockApi(page, { "/digest": () => ({ status: 500, body: {} }), "/sources": () => ({ status: 500, body: {} }) });
    await page.goto("/");
    await expect(page.locator(".home-stories [role=alert]")).toContainText("No se pudieron cargar las historias de hoy. Revisa tu conexión y vuelve a intentarlo.");
    await expect(page.locator(".home-sources [role=alert]")).toContainText("No se pudo cargar el resumen de fuentes. Revisa tu conexión y vuelve a intentarlo.");
  });

  test("F7: a page that fails as a whole keeps the page message", async ({ page }) => {
    await mockApi(page, { "/digest": () => ({ status: 500, body: {} }) });
    await page.goto("/digest");
    await expect(page.getByRole("alert")).toContainText("Could not load this page. Try again.");
  });

  test("F8: dots that would pile up in a row's bar are drawn as one", async ({ page }) => {
    const piled = { ...card(1, false), coverage: [0, 0.5, 1, 2, 60, 100].map((at) => ({ at, wire: false })) };
    await mockApi(page, { "/digest": () => ({ status: 200, body: { stories: [piled], end: true } }) });
    await page.goto("/digest");
    await expect(page.locator(".mini .dot")).toHaveCount(3);
  });
});
