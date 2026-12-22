// The VITE_READER switch (Task 35, T6), rendered to static markup: effects do not run, so no request.
import { createElement, type ComponentType } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

async function render(flag: string | undefined, at: string) {
  vi.resetModules();
  vi.stubEnv("VITE_READER", flag);
  const { MemoryRouter } = await import("react-router-dom");
  const { I18nProvider } = await import("./i18n");
  const { ReaderPage } = await import("./pages/Reader");
  const { ReadHere } = await import("./pages/Story");
  const article = { url: "https://news.example/3", source: { access_policy: "reader_transient", language: "en" } };
  const page = (child: unknown) =>
    renderToStaticMarkup(
      createElement(MemoryRouter, { initialEntries: [at] }, createElement(I18nProvider, null, child as never)),
    );
  return {
    link: page(createElement(ReadHere as ComponentType<{ article: unknown }>, { article })),
    reader: page(createElement(ReaderPage)),
  };
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("VITE_READER", () => {
  const at = "/read?url=https%3A%2F%2Fevil.example%2Fphish";

  for (const flag of [undefined, "", "on"]) {
    it(`keeps the reader when it is ${JSON.stringify(flag)}`, async () => {
      vi.stubGlobal("navigator", { language: "en" });
      const { link, reader } = await render(flag, at);
      expect(link).toContain("Read here");
      expect(reader).toContain("Loading");
      expect(reader).not.toContain("paused");
    });
  }

  it("off: no link, and /read says it is paused without linking the query string", async () => {
    vi.stubGlobal("navigator", { language: "en" });
    const { link, reader } = await render("off", at);
    expect(link).toBe("");
    expect(reader).toContain("Reading here is paused. Open the original from the story page.");
    expect(reader).not.toContain("evil.example");
    expect(reader).not.toContain("<button");
  });
});
