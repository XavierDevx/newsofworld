// App shell only. API responses and reader text are never cached here: the reader is
// transient by design, and a stale digest is worse than an honest error.
//
// The build-id placeholder in CACHE is replaced at build time (vite.config.ts) by a hash of the built files, so the
// worker changes with every release, the browser installs it, and `activate` drops old caches.
const CACHE = "now-shell-__BUILD_ID__";
const SHELL = ["/favicon.svg", "/logo.svg", "/manifest.webmanifest"];

// Only a complete, same-origin success is ever stored: a 503 during a rollout must not stick.
const cacheable = (response) => response.ok && response.type === "basic";

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)));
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
          if (cacheable(response)) {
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
      caches.match(request).then(
        (hit) =>
          hit ||
          fetch(request).then((response) => {
            if (cacheable(response)) {
              const copy = response.clone();
              event.waitUntil(caches.open(CACHE).then((cache) => cache.put(request, copy)));
            }
            return response;
          }),
      ),
    );
  }
});
