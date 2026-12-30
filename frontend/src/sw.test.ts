import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

// The service worker runs in a browser, so here its source is evaluated against small fakes.
const source = readFileSync(new URL("../public/sw.js", import.meta.url), "utf8");

type Handler = (event: unknown) => void;

function reply(status: number, type: ResponseType = "basic", body = "body", contentType = "text/html; charset=utf-8"): Response {
  const response = new Response(body, { status, headers: { "content-type": contentType } });
  Object.defineProperty(response, "type", { value: type });
  return response;
}

function worker(network: (url: string) => Promise<Response>) {
  const listeners: Record<string, Handler> = {};
  const stored = new Map<string, Response>();
  const key = (request: string | { url: string }) => (typeof request === "string" ? request : request.url);
  const cache = {
    addAll: async (paths: string[]) => {
      for (const path of paths) stored.set(path, await network(`https://app.example${path}`));
    },
    put: async (request: string | { url: string }, response: Response) => void stored.set(key(request), response),
  };
  const caches = {
    open: async () => cache,
    keys: async () => [],
    delete: async () => true,
    match: async (request: string | { url: string }) => stored.get(key(request)),
  };
  const self = {
    location: { origin: "https://app.example" },
    addEventListener: (type: string, handler: Handler) => void (listeners[type] = handler),
    skipWaiting: () => undefined,
    clients: { claim: async () => undefined },
  };
  new Function("self", "caches", "fetch", "Response", source)(self, caches, (request: string | { url: string }) =>
    network(typeof request === "string" ? `https://app.example${request}` : request.url), Response);

  return {
    stored,
    async install() {
      let done: Promise<unknown> = Promise.resolve();
      listeners.install({ waitUntil: (p: Promise<unknown>) => void (done = p) });
      await done;
    },
    async fetch(path: string, mode = "cors") {
      let answer: Promise<Response> | undefined;
      const pending: Promise<unknown>[] = [];
      const request = { url: `https://app.example${path}`, method: "GET", mode };
      listeners.fetch({
        request,
        respondWith: (p: Promise<Response>) => void (answer = p),
        waitUntil: (p: Promise<unknown>) => void pending.push(p),
      });
      const response = answer ? await answer : undefined;
      await Promise.all(pending);
      return { intercepted: answer !== undefined, response };
    },
  };
}

describe("service worker caching", () => {
  it("keeps a good built file and serves it from the cache afterwards", async () => {
    let calls = 0;
    const sw = worker(async () => (calls++, reply(200, "basic", "body", "text/javascript")));
    await sw.fetch("/assets/app-abc.js");
    expect(sw.stored.has("https://app.example/assets/app-abc.js")).toBe(true);
    await sw.fetch("/assets/app-abc.js");
    expect(calls).toBe(1);
  });

  it("never stores the app's page under a built file's name", async () => {
    const sw = worker(async () => reply(200));
    await sw.fetch("/assets/app-gone.js");
    expect(sw.stored.size).toBe(0);
  });

  it("never stores an error response for a built file (a 503 during a rollout must not stick)", async () => {
    for (const status of [404, 500, 502, 503]) {
      const sw = worker(async () => reply(status));
      const { response } = await sw.fetch("/assets/app-abc.js");
      expect(response?.status).toBe(status); // the page still sees the real answer
      expect(sw.stored.size).toBe(0);
    }
  });

  it("never stores an opaque or cross-origin style response", async () => {
    const sw = worker(async () => reply(200, "opaque"));
    await sw.fetch("/assets/app-abc.js");
    expect(sw.stored.size).toBe(0);
  });

  it("leaves the API and anything outside /assets alone", async () => {
    const sw = worker(async () => reply(200));
    for (const path of ["/api/digest", "/api/read?url=x", "/something-else.json"]) {
      expect((await sw.fetch(path)).intercepted).toBe(false);
    }
    expect(sw.stored.size).toBe(0);
  });

  it("refreshes the offline shell from every good navigation, not from a failed one", async () => {
    let status = 200;
    const sw = worker(async () => reply(status));
    await sw.fetch("/story/1", "navigate");
    const first = sw.stored.get("/");
    expect(first).toBeDefined();
    status = 503;
    await sw.fetch("/story/2", "navigate");
    expect(sw.stored.get("/")).toBe(first); // the good copy is kept
  });

  it("falls back to the stored shell when the network is down", async () => {
    let down = false;
    const sw = worker(async () => {
      if (down) throw new TypeError("offline");
      return reply(200);
    });
    await sw.fetch("/", "navigate");
    down = true;
    const { response } = await sw.fetch("/story/1", "navigate");
    expect(response?.status).toBe(200);
  });

  it("keeps only the app shell as the offline page, never a text file or an image opened as a page", async () => {
    let answer = reply(200);
    const sw = worker(async () => answer);
    await sw.fetch("/", "navigate");
    const shell = sw.stored.get("/");
    answer = reply(200, "basic", "licence", "text/plain");
    await sw.fetch("/third-party/OFL.txt", "navigate");
    answer = reply(200, "basic", "<svg/>", "image/svg+xml");
    await sw.fetch("/logo.svg", "navigate");
    expect(sw.stored.get("/")).toBe(shell);
  });

  it("stores the shell and its script and styles on install, so one visit is enough", async () => {
    const html = '<link rel="stylesheet" href="/assets/a.css"><script type="module" src="/assets/a.js"></script>';
    const sw = worker(async (url) => (url.endsWith("/") ? reply(200, "basic", html) : reply(200)));
    await sw.install();
    expect([...sw.stored.keys()]).toEqual(expect.arrayContaining(["/", "/assets/a.js", "/assets/a.css"]));
  });

  it("installs all the same when the shell cannot be fetched", async () => {
    const sw = worker(async (url) => (url.endsWith("/") ? reply(503) : reply(200)));
    await sw.install();
    expect(sw.stored.has("/")).toBe(false);
  });

  it("names its cache after the build, so every release installs a fresh worker", () => {
    expect(source).toMatch(/const CACHE = "now-shell-__BUILD_ID__"/); // stamped by vite.config.ts
  });
});
