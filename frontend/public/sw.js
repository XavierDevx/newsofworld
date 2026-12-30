// App shell only. API responses and reader text are never cached here: the reader is
// transient by design, and a stale digest is worse than an honest error.
//
// The build-id placeholder in CACHE is replaced at build time (vite.config.ts) by a hash of the built files, so the
// worker changes with every release, the browser installs it, and `activate` drops old caches.
const CACHE = "now-shell-__BUILD_ID__";
const SHELL = ["/favicon.svg", "/logo.svg", "/manifest.webmanifest"];

// Only a complete, same-origin success is ever stored: a 503 during a rollout must not stick.
const cacheable = (response) => response.ok && response.type === "basic";

// The app shell is HTML. A text file or an image opened as a page must never become the offline app.
const isPage = (response) => cacheable(response) && (response.headers.get("content-type") || "").startsWith("text/html");

// The shell and the script and styles it names, so that one visit is enough to work offline. The page
// that installs the worker loaded them before the worker could see the requests. Best effort: a failure
// here must not stop the install.
async function storeShell(cache) {
  const response = await fetch("/");
  if (!isPage(response)) return;
  const html = await response.clone().text();
  await cache.addAll([...new Set(html.match(/\/assets\/[^"']+/g) || [])]);
  await cache.put("/", response);
}

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(
    caches.open(CACHE).then(async (cache) => {
      await cache.addAll(SHELL);
      await storeShell(cache).catch(() => undefined);
    }),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api")) return; // the API always goes to the network
  if (request.mode === "navigate") {
    // network first; every good page refreshes the offline copy of the shell
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (isPage(response)) {
            const copy = response.clone();
            event.waitUntil(caches.open(CACHE).then((cache) => cache.put("/", copy)));
          }
          return response;
        })
        .catch(() => caches.match("/").then((hit) => hit || Response.error())),
    );
    return;
  }
  if (url.pathname.startsWith("/assets/")) {
    // built files carry a content hash in their name: cache first is safe
    event.respondWith(
      // ignoreVary: the server varies on request headers (Origin) that the install's fetch does not send,
      // and a file named after its content is the same whatever asked for it
      caches.match(request, { ignoreVary: true }).then(
        (hit) =>
          hit ||
          fetch(request).then((response) => {
            // a missing file is answered with the app's page: stored under a script's name it would stay
            if (cacheable(response) && !isPage(response)) {
              const copy = response.clone();
              event.waitUntil(caches.open(CACHE).then((cache) => cache.put(request, copy)));
            }
            return response;
          }),
      ),
    );
  }
});
