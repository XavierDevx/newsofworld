# Task 11 (minimal front end): independent review

Branch `fase-1-frontend`, commit 41606d1 against main 35d99e5. Reviewer did not write the code. No source file was modified; the probes used to reproduce findings live outside the repo (scratchpad), driven by Playwright against the production build (`vite preview`).

## Verdict

**Do not merge as is. Merge after FE-1 to FE-8 are fixed.** The rendering layer is clean (React text nodes only, no HTML injection, all external links have `rel="noopener noreferrer"`, no third-party requests, reader text rendered as paragraphs of text). The numbering and "independent sources" logic is correct for the shapes the backend actually produces. But there are eight real problems:

- the service worker can brick a client permanently (FE-1);
- the central invariant (every claim has a link or says "no source") has a hole in the UI (FE-2, FE-3);
- the app has no error boundary and no response validation, so a handful of cheap triggers produce a blank white page (FE-4, FE-5, FE-6);
- the reader renders an attacker-chosen link from the query string (FE-7);
- the `lang` rule of DESIGN 9.1 is not implemented for claims (FE-8).

`typecheck`, `npm test` (8 tests), and `CHROMIUM_PATH=/opt/pw-browsers/chromium npm run e2e` (16 tests) all pass on the branch as delivered; `npm audit` is clean (0 vulnerabilities, including `--omit=dev`). That the tests pass says little here: the failures below are in paths the tests do not exercise (see FE-14).

## Checked and found fine

- **No HTML injection.** No `dangerouslySetInnerHTML`, `innerHTML`, `eval`, `document.write`, `window.open`, `location` assignment anywhere in `src/`. Titles, claims, outlet names, extracts, reader text all go through JSX text nodes or `aria-label`. The reader test with `<b>` in the paragraph really asserts literal text, and I confirmed `paragraphs()` only splits strings.
- **External links.** Every `target="_blank"` (`Story.tsx` ArticleLink, claim marker; `Reader.tsx` original link) has `rel="noopener noreferrer"`: no opener, no referrer leaks the reading to the outlet. In-app links are all internal `Link`s.
- **No leaks to third parties.** Built `dist/` contains no external URL other than XML namespaces and React error-doc strings. Fonts are self-hosted woff2 (`@fontsource-variable`, 12 files, the browser loads only the subset it needs). No CDN, no analytics. The only `fetch` in `src/` is `api.ts` to `VITE_API_BASE ?? "/api"`.
- **No AI call from the browser, no infinite scroll** (no scroll/IntersectionObserver code), **end-of-list sentence** shown on both list screens; lists are capped by the API (20 and 50).
- **No left-right score or colour** in any component or stylesheet. Source type is text. (See FE-17 for a wording problem about "no score".)
- **Independent count.** Cards and story header use `independent_sources`, never `article_count`; singular and plural are handled.
- **Citation numbering** (`citedSources`) is correct: numbered by first citation across supported claims, `numbers.size + 1` has no off-by-one, panel numbers equal marker numbers, uncited articles go to "Other coverage", ids not in the story are never numbered. The e2e test and unit tests cover the normal shapes.
- **Service worker scope of caching.** It never caches `/api` or reader text (I fetched `/api/digest` through a controlled page and listed the cache: only shell files and `/assets/*`). Non-navigation, non-`/assets/` requests are not intercepted at all, so a different API base path or origin cannot be cached either. Navigations are network-first. Registration only in production, scope `/`.
- **Colour tokens** match the DESIGN.md tables hex for hex in both palettes. Every pair in the DESIGN contrast table recomputes to the stated value (WCAG formula, script in the scratchpad). Palettes follow only `prefers-color-scheme`; no theme control.
- **a11y basics:** skip link works (focus moves to `main`), landmarks (banner, nav, main), `html lang` follows the interface language, focus ring 2px accent on `:focus-visible`, reduced-motion rule removes transitions, nav links are 44px high, "no source" has text and a dashed underline (not colour alone), markers have a real text name ("Source 1: Outlet, Title"). axe (wcag2a, 2aa, 21aa) returns zero violations and zero "incomplete" results on the story page, so the contrast check really evaluated the text.
- **Types vs API.** `types.ts` matches `article_json`, `card`, `source_profile` (curated and imported shapes), the `/sources` envelope and the 403 body field by field; extra API fields (`score`, `feed_url`, `reader_hosts`, `limit`, `offset`) are simply unused. Nullable columns are typed nullable. Dates are timezone-aware ISO strings (`DateTime(timezone=True)`), so no timezone shift in `relativeTime`.
- **Licences.** Runtime dependencies: React, react-dom, react-router(-dom), scheduler, cookie, set-cookie-parser, csstype, @types/react are MIT; Source Serif 4 is OFL-1.1. All compatible with a PolyForm Noncommercial project. axe-core (MPL-2.0), Playwright, Vitest, Vite are dev only and not distributed. Lockfile committed, every `resolved` URL is the npm registry, `npm ci` is reproducible.
- **Repo hygiene.** `dist/`, `node_modules/`, `test-results/` are ignored and not tracked. No secrets or tokens in the diff. Fixtures are synthetic ("Quake hits the coast", `news.example`); no third-party article text.
- **Race in `useApi`.** I could not produce a stale-overwrite: cleanup aborts the previous fetch, an abort during `response.json()` rejects and is swallowed by the `aborted` check, and a resolved promise's `.then` runs as a microtask before React can run cleanup. StrictMode double-invoke is harmless.
- **CI job** is wired correctly (Node 22 satisfies the engines of vite 8 and vitest 5, audit runs, gitleaks job exists). `make frontend` runs and passes.

## Findings

### Important

#### FE-1  Service worker caches error responses forever (cache-first, never evicted)
- **Where:** `frontend/public/sw.js:34-38` (the `/assets/` handler), `:3` (constant cache name).
- **What:** the handler caches whatever `fetch(request)` returns, including 404/502/503, with no `response.ok` check, and serves it cache-first on every later request. The cache name is the constant `now-shell-v1` and `sw.js` has no build-dependent byte, so the browser never sees a "new" service worker and the activate-time cleanup never runs. There is no revalidation path.
- **Scenario:** a deploy rolls out; a user loads the new `index.html`, whose new hashed JS request lands on an instance that answers 503/404 (rolling restart, or old/new instance mismatch). The 503 is stored under that URL. The server recovers, but every reload and every new tab of this client gets the cached 503 for the app script and the app stays blank until the user clears site data. A normal "reload" does not fix it.
- **Reproduced:** yes. Put a proxy in front of `vite preview` that answers one `/assets/*.js` request with 503; reload a controlled page: cache holds `/assets/index-D1PNzRj3.js 503`; after the server is healthy again, reload and a new tab both render an empty `#root` (0 children, no page error).
- **Fix:** cache only `response.ok && response.type === "basic"`; never `put` otherwise. Version the cache name per build (inject the build hash, for example from a Vite plugin or `define`, so `sw.js` changes every deploy) and keep the activate cleanup. Preferably serve a hashed asset with a normal HTTP `Cache-Control: immutable` and drop the runtime asset cache entirely, caching only the shell.

#### FE-2  A "supported" claim whose citation cannot be resolved shows neither a marker nor "no source"
- **Where:** `frontend/src/pages/Story.tsx:62-85` (and `frontend/src/lib.ts:36-44`).
- **What:** the label is decided by `claim.supported` alone. Markers are then filtered with `if (!article || n === undefined) return null`. If every id of a supported claim is missing from `story.articles`, the claim renders as plain text with no link and no label. Invariant 2 ("every claim links to a real article or says no source") is broken in the UI, which is the last layer. The same happens for `supported: true` with `article_ids: []`. Separately, `article_ids: [1, 1]` renders two `[1]` markers with a duplicate React key.
- **Scenario:** the cached summary row is only rebuilt when the worker's content hash changes (`enrich.py`), so a summary can outlive a re-cluster that moves a cited article out of the story (or beyond the 20-article prompt window). The story page then shows a confident claim with no source and no warning.
- **Reproduced:** yes. Mock story with claims citing `[99]`, `[]` (both `supported: true`), and `[1, 1]`: output `markers: 0, noSource: false` for the first two, `[1][1]` for the third. The unit test "ignores ids outside the story" only asserts `numbers.size`, and the e2e fixture has no such claim.
- **Fix:** decide per claim from the resolved result: de-duplicate ids, resolve each against `story.articles`, and show "no source" whenever zero markers resolved. Add a unit test and an e2e fixture claim for it. Move that logic into `lib.ts` so it is tested once.

#### FE-3  List screens show an AI claim with no citation and no "no source" label
- **Where:** `frontend/src/pages/StoryList.tsx:23-24` and `frontend/src/lib.ts:49-52` (`leadClaim`); the e2e test "today shows the stories..." asserts this behaviour.
- **What:** the line under every headline is the first supported summary claim, rendered as plain text with no marker, no link, no label. DESIGN 5.3 says every claim ends with its source markers; invariant 2 says an AI-generated context claim links to a real article. On the main screen the user reads model-generated text with no indication of provenance (and, because the card does not carry the cited articles, it cannot be checked even by the code). The whole row is one `<a>`, so markers cannot be nested there either.
- **Reproduced:** observed in the existing e2e output (the lead text appears with no link), not a separate repro.
- **Fix (needs a decision, the design file does not cover this case):** either show the lead as an unattributed excerpt only when it is the primary article's own `extract` (third-party metadata, already allowed), or keep the claim but put the source outlet name(s) next to it in the metadata line, or add a short "see sources" cue. The cheapest honest option is to show only the primary article's extract in lists and keep claims on the story page.

#### FE-4  No error boundary and no runtime validation of API responses: any unexpected payload gives a blank page
- **Where:** `frontend/src/main.tsx:11-18` (no boundary), `frontend/src/api.ts:25` (`(await response.json()) as T`).
- **What:** the JSON is cast, not checked, and nothing catches render errors. A 200 response with a different shape (reverse proxy returning a JSON error with 200, API/front-end version skew, a field becoming null) throws during render and React unmounts the whole tree: white screen, no message, no retry.
- **Reproduced:** yes. `/digest` returning `{}` gives "Cannot read properties of undefined (reading 'length')" and `#root` has 0 children; story without `articles` crashes on `.map`; `last_published_at: "garbage"` makes `Intl.RelativeTimeFormat.format` throw `RangeError` and blanks the page. (A non-JSON 200 body is caught by `getJson` and shows the normal error state.)
- **Fix:** add a top-level error boundary (and one per route) rendering the standard error state with a reload button; validate the few fields the UI relies on in `api.ts` (or with a tiny schema check) and turn a bad shape into an `ApiError`; make `relativeTime` return `""` for an unparsable date.

#### FE-5  `localStorage` failures blank the app or silently break the language switch
- **Where:** `frontend/src/i18n.tsx:145` (read in `useState` initializer), `:153` (write in `setLang`).
- **What:** both calls are unguarded. In browsers where storage access throws (blocked cookies/site data: `SecurityError` on reading `window.localStorage`; Safari private mode and full quota: `setItem` throws), the provider throws on first render and the app never mounts; or, if only `setItem` throws, `setLang` throws before `setLangState`, so the radio does nothing and the interface language cannot be changed at all.
- **Reproduced:** yes, both. A `localStorage` getter that throws gives an empty `#root` and an uncaught error; a throwing `setItem` leaves the Settings radio unchanged ("Clicking the checkbox did not change its state") with an uncaught `QuotaExceededError`.
- **Fix:** wrap both accesses in `try/catch`; on write failure still call `setLangState` (the choice then lasts for the session). Put the helper next to `resolveLanguage` and unit test it.

#### FE-6  Malformed URL fragment on `/sources` crashes the page
- **Where:** `frontend/src/pages/Sources.tsx:15`.
- **What:** `decodeURIComponent(window.location.hash.slice(1))` throws `URIError` for any fragment containing a lone `%`. The throw is inside a `useEffect`, so with no error boundary (FE-4) the entire app unmounts.
- **Scenario:** anyone can send or mistype `/sources#100%` or `/sources#%E0%A4%A`; the user gets a blank page. Not exploitable, but a trivially triggered blank page from a URL.
- **Reproduced:** yes (`/sources#%E0%A4%A`: `URI malformed`, 0 children in `#root`).
- **Fix:** `try/catch` around the decode (or use `useLocation().hash` and a safe decode helper), and ignore a missing element.

#### FE-7  Reader renders an arbitrary link taken from the query string
- **Where:** `frontend/src/pages/Reader.tsx:15-19` (`href={url}`, where `url = params.get("url")`), used in the error branch at `:34-47`.
- **What:** the "Open the original" link is built from the user-controlled `?url=` value, not from the API's validated `original_url` (the 403 body carries it) and not from `page.url`. It is shown even when the API answered 400 ("invalid url") or 404 ("unknown article"), i.e. for a URL that is not an article in the database. Consequences: (a) a crafted `https://app/read?url=https://evil.example/login` page tells the visitor "The article could not be loaded" inside NOW's own chrome and offers a link to the attacker's site (link injection/phishing aid, a form of open redirect); (b) `javascript:` URLs are only neutralised because React 19 rewrites them (`href` became `javascript:throw new Error('React has blocked a javascript: URL...')`). The protection is the framework version, not this code; `data:` and `vbscript:` are not covered by React.
- **Reproduced:** yes. With a 404 from the API and `?url=https://evil.example/phish` the link `href` is `https://evil.example/phish`; with `javascript:alert(document.domain)` React replaced the href and clicking opened `about:blank` (no execution).
- **Fix:** use only `detail.original_url` from a 403 (or `page.url` on success), and only after a `new URL(...)` check that the protocol is `http:` or `https:`; render no link otherwise. Apply the same `safeHref` helper to `article.url` in `Story.tsx` (today it is safe only because `canonicalize_url` in the backend rewrites everything to https).

#### FE-8  Claims, leads and reader text carry no `lang` attribute (DESIGN 9.1)
- **Where:** `frontend/src/pages/Story.tsx:62` (claim `<p>`), `frontend/src/pages/StoryList.tsx:24` (lead claim; the extract fallback on the next line does have `lang`), `frontend/src/pages/Reader.tsx` (title and paragraphs), `Sources.tsx` (registry text such as `editorial_line`).
- **What:** DESIGN 9.1 says "each headline, summary and claim carries a `lang` attribute with the language of that text". Summaries are written in English by the worker, but with the interface in Spanish the page is `lang="es"`, so a screen reader reads English claims with a Spanish voice (WCAG 3.1.2, AA). Headlines and article links do get `lang`; claims and reader text do not.
- **Reproduced:** yes (claim `<p>` `lang` is `null`; the page is `es` when Spanish is chosen).
- **Fix:** `lang="en"` on claims and lead claims for now (a constant next to the "summaries are in English" note, so it changes with the summaries task); on reader title and text use the source's language, as the headlines do; `lang="en"` on registry-authored profile text.

### Minor

#### FE-9  Service worker: stale shell forever and an asset cache that only grows
- **Where:** `frontend/public/sw.js:3-8`, `:13-20`, `:24-28`.
- **What:** `/` is cached once at install and never refreshed, because `sw.js` never changes (see FE-1); the offline fallback is therefore the first-ever `index.html`, pointing at hashed assets that may no longer exist. Every deploy adds new hashed JS/CSS/font entries to the same cache and nothing removes the old ones. Task 12's proxy must also serve `sw.js` with `Cache-Control: no-cache`, otherwise browsers can take up to 24 h to notice even a changed worker.
- **Reproduced:** partly (cache listing after two loads shows shell plus `/assets/*` accumulating; constant name confirmed). The stale offline shell is inferred.
- **Fix:** per-build cache name (same as FE-1), refresh `/` on each activate, delete old caches; note the `sw.js` header requirement in the Task 12 document.

#### FE-10  Pressed/hover state of list rows fails AA contrast; DESIGN table omits the pair
- **Where:** `frontend/src/styles.css:~180-190` (`.item:hover, .item:active { background: var(--sunken) }` with `.item .meta { color: var(--text-3) }`); DESIGN.md 2.3.
- **What:** `text-3` on `sunken` is 4.32 (light) and 4.13 (dark), below 4.5. The computed styles in the browser confirm it (`rgb(110,104,91)` on `rgb(233,227,211)`; `rgb(145,145,145)` on `rgb(49,49,49)`). `border-strong` on `sunken` (the button hover background) is 2.76 light, under the 3:1 the design asks for controls. axe cannot see hover states and the DESIGN table lists only pairs on `base` and `surface`.
- **Reproduced:** yes (computed; see numbers above).
- **Fix:** darken/lighten `text-3` just enough for `sunken` (and recompute the table, as DESIGN says), or use `text-2` for `.meta` inside a pressed row; add `text-3 on sunken` and `border-strong on sunken` to the table. Add a hover-state contrast assertion to e2e.

#### FE-11  Tap targets are far below the 44 px the design promises
- **Where:** `frontend/src/styles.css` (`.marker`, `.sources a`, `.read-here`), `Layout.tsx` logo link.
- **What:** measured at 390 px: source markers 19 by 32 and 22 by 32, outlet links 16 high, "Read here" 62 by 16, article links 21 high, logo link 22 high. DESIGN 4/8: "Tap targets 44 px at least". With wcag22aa tags axe reports 3 `target-size` violations on the story page (the e2e run uses only 2a/2aa/21aa, so it never sees them).
- **Reproduced:** yes.
- **Fix:** padding or `min-height: 44px` with `display: inline-flex`/block layout for the source-panel links; give markers a larger hit area (for instance padding plus negative margin) and enough spacing between adjacent markers; add `wcag22aa` to the axe tags.

#### FE-12  Route changes do not move focus or announce the new page
- **Where:** `frontend/src/components/Layout.tsx` (`ScrollToTop` only scrolls).
- **What:** after activating a story link with the keyboard, focus falls to `<body>` (the clicked element unmounts) and nothing tells a screen reader that the page changed; keyboard users restart from the top of the document.
- **Reproduced:** yes (`document.activeElement` is `BODY` after Enter on a list item).
- **Fix:** on pathname change focus the `h1` (or `main`, which already has `tabIndex={-1}`) and keep the scroll reset.

#### FE-13  Long unbroken third-party strings overflow the page; the sticky header is tall at narrow widths
- **Where:** `frontend/src/styles.css` (no `overflow-wrap`/`hyphens` on `.page`, headlines, claims, links); `.header-inner`.
- **What:** a title, claim or URL without spaces forces horizontal scrolling of the whole page (`scrollWidth` 1094 and 1388 against a 320 viewport in my test; a long German compound in the 28 px story headline does the same at 320 px). Also at 320 px the header wraps the navigation to two rows and is 147 px tall (99 px at 390), a large share of a zoomed or small viewport that stays fixed on screen (DESIGN: usable at 200 % zoom).
- **Reproduced:** yes.
- **Fix:** `overflow-wrap: anywhere` (and `hyphens: auto`, which `lang` enables) on text containers; let the nav shrink (smaller gaps, or a single scrollable row) so the header stays one row down to 320 px, or make it non-sticky below a width.

#### FE-14  Tests: gaps that let the problems above pass
- **Where:** `frontend/tests/app.spec.ts`, `frontend/tests/fixtures.ts`.
- **What (each confirmed by reading and by the repros above):**
  - The service worker has no test at all, although the task states that API and reader text are never cached; the e2e build registers it (production preview), so a SW test is cheap. FE-1 would have been caught.
  - "sources show ... no score": `getByText(/\b(left|right)\b/i)` is evaluated on fixtures whose text is fixed ("Fixture editorial line"), so it can never fail. It proves nothing about the app. (The current registry has no such words, but a real `editorial_line` such as "centre-right" is legitimate descriptive text with provenance, so the test would be wrong in the other direction.)
  - "nothing leaves the page except the API" listens to page requests only (a service worker's own fetches are not seen), skips `/read` and the Spanish locale, and compares against `127.0.0.1`. It is a reasonable guard for page requests, but README's "a test fails if any request leaves for another host" overstates it.
  - "keyboard: skip link and visible focus" only asserts `toBeFocused()`, not that an outline is visible.
  - axe scope: no error state, no empty state, no 403 refusal state, no hover; no `wcag22aa`; the story fixture has no unresolvable-citation or duplicate-id claim (FE-2), no `localStorage` failure (FE-5), no malformed hash (FE-6), no odd payload (FE-4).
  - Fixture shapes do match the real API (checked), but they never exercise `profile_available: true` with `access_policy: reader_licensed`, nor `/sources` pagination.
- **Fix:** add the tests listed; make the left-right test meaningful (for example assert there is no numeric/ordinal political field rendered, or drop it and keep the code-level invariant).

#### FE-15  `reuseExistingServer` can make `make frontend` test a stale build
- **Where:** `frontend/playwright.config.ts:18`.
- **What:** locally, if anything is already listening on 4173 (an old `npm run preview`), Playwright reuses it and skips the build in `webServer.command`, so the "passes locally" acceptance in the task can be a pass against yesterday's `dist`. In addition `make frontend` runs `npm ci` and `npm run build` and then Playwright builds again, and CI runs `npm ci` twice. Harmless but slow.
- **Reproduced:** inferred from the config (I had my own preview running on that port during the review and the config would have reused it).
- **Fix:** `reuseExistingServer: false`, or use a dedicated port, and drop the redundant `npm run build` from `make frontend`.

#### FE-16  Document title joins parts with a middle dot
- **Where:** `frontend/src/useTitle.ts:5` (`` `${title} · NOW` ``).
- **What:** DESIGN 9 says "no meta strings joined with middle dots (use a comma)". It is also read aloud as "middle dot" by some screen readers on title change.
- **Reproduced:** read from code.
- **Fix:** `${title}, NOW` or `NOW: ${title}`.

#### FE-17  Sources page says "There is no score" but shows Quality High/Medium/Low
- **Where:** `frontend/src/i18n.tsx:40,104` (`sourcesIntro`), `frontend/src/pages/Sources.tsx` (Quality row).
- **What:** the page shows an ordinal quality rating per outlet (and the backend uses it as a ranking weight in `QUALITY_WEIGHT`), while the intro tells the reader there is no score. It is not a left-right score, so the invariant holds, but the sentence is not accurate. A reader will see "Quality: High" next to "no score".
- **Reproduced:** read from code and the fixtures.
- **Fix:** reword to what is true ("There is no left-right rating"), or label the field as editorial standing with its provenance.

#### FE-18  Sources list is silently truncated at 500 and ignores `total`
- **Where:** `frontend/src/api.ts:34` (`/sources?limit=500`), `frontend/src/types.ts` `SourceList.total` unused.
- **What:** imported feeds (200 per OPML request, repeatable) can push the total past 500; the page then shows the first 500 with no end marker and no message. Curated sources come first, so the editorial profiles are safe; imported ones vanish.
- **Reproduced:** inferred.
- **Fix:** follow `offset` until `total`, or show "Showing 500 of N" and a next page action.

#### FE-19  A malformed story id shows "Try again"; error and not-found states have no `h1`
- **Where:** `frontend/src/pages/Story.tsx` (`notFound` handled only for 404), `frontend/src/App.tsx` (`NotFound`), `components/Remote.tsx`.
- **What:** `/story/abc` makes the API return 422, which the UI treats as a transient failure and offers a retry that can never succeed. Not-found, error and refused states render a paragraph with no heading, so the page has no `h1` (best-practice rule, not in the axe tag set used).
- **Reproduced:** yes for the 422 behaviour (generic error with retry); the missing `h1` by inspection.
- **Fix:** treat 404 and 422 as not found (or validate the id as a positive integer before calling); give those states a heading.

#### FE-20  OFL notice for the bundled font is not shipped
- **Where:** `frontend/dist/assets/*.woff2` (built output), `LICENSE-DOCS.md`, README.
- **What:** Source Serif 4 is OFL-1.1, which requires the copyright notice and licence text to accompany redistributed copies. The built app contains the woff2 files with no notice, and the repo has no third-party notices file. The README/LICENSE-DOCS paragraph about the logo exists; the font has no equivalent.
- **Reproduced:** observed (no notice in `dist/`); legal weight not assessed (not legal advice).
- **Fix:** add a short `THIRD-PARTY.md` (or the OFL text and copyright line next to the fonts in `public/`) and mention it in README.

## Notes for Task 12 (not findings against this branch)

- Serve `sw.js` and `index.html` with `Cache-Control: no-cache`; set a CSP (`default-src 'self'; connect-src 'self'`; `img-src 'self' data:`; `style-src 'self'`), which would also make FE-7 harmless for `javascript:`/`data:`; consider `Referrer-Policy: no-referrer`.
- The reader request carries the article URL in a GET query string (`/read?url=...`), so it lands in the reverse proxy and API access logs. That is inherent to the current API; decide the log policy when deploying.
- Every registry source is still `link_only`, so "Read here" never appears with real data yet: the reader screen has been tested only against mocks.

## Resolution (2026-12-09)

All findings were fixed on the same branch in the commit after the review. Verification: `make frontend` (typecheck, 23 Vitest tests, 31 Playwright tests with axe at WCAG 2.2 AA), `npm audit` clean. Each fix has a test that fails without it (the service-worker tests were also checked by mutation: with the `cacheable` guard removed, three of them fail).

| Finding | Fix |
|---|---|
| FE-1, FE-9 | `sw.js` stores only `ok` same-origin responses; the cache name carries a hash of the build (stamped by `vite.config.ts`), so every release installs a new worker and `activate` drops old caches; every good navigation refreshes the offline shell. Tested in `src/sw.test.ts` and e2e. |
| FE-2 | `claimSources` in `lib.ts` resolves ids against the story, drops unknown, repeated and unlinkable ones; zero resolved means "no source", whatever `supported` says. |
| FE-3 | **Decision** (the design file did not cover it): lists show the primary article's own extract and never a model claim; claims live on the story page with their markers. Javier can reverse this. |
| FE-4 | `ErrorBoundary` (per route, plus a top-level one) and shape validation of every API response in `api.ts`; an unreadable date yields no text instead of throwing. |
| FE-5 | `readStored`/`writeStored` never throw; a failed write still switches the language for the session. |
| FE-6 | `safeDecode` plus `useLocation().hash`. |
| FE-7 | The reader links only the `original_url` of a 403 body or the `url` of a successful page, after an http(s) check. Article links use the same check. |
| FE-8 | Claims carry `lang="en"` (constant `SUMMARY_LANG`), registry text `lang="en"`, the reader takes the article language from the story page link. **Accepted limit:** `/read` does not return the language, so a direct visit to a reader URL has no `lang` on the text (adding it is an API change, left for a task document). |
| FE-10 | A pressed row steps its metadata up to `text-2` (5.8 and 6.0); a hovered button takes the `text-2` edge. DESIGN.md table extended. Tested in e2e. |
| FE-11 | Markers 28 px wide and a line tall, panel links at least 24 px, logo 44 px. **Design amendment:** DESIGN.md section 4 now says 44 px for controls and WCAG 2.2 AA (24 px) for links inside a list and markers inside prose; Javier to confirm. axe now runs with `wcag22aa`. |
| FE-12 | Focus moves to the page on a route change (not on first load). Tested. |
| FE-13 | `overflow-wrap: anywhere` on the page, grid children can shrink, the header scrolls away under 30 rem. Tested at 320 px. |
| FE-14 | Added: service-worker tests, a real "no left-right" check (the profile fields are exactly the descriptive ones), page requests including `/read` and the Spanish interface, outline check, axe on error, empty, refused, malformed id and 404 states, and fixtures for the stale-claim, `localStorage`, fragment and payload cases. README no longer overstates the foreign-request test. |
| FE-15 | `reuseExistingServer: false`; `make frontend` installs only when missing and no longer builds twice. |
| FE-16 | Title is `Story, NOW`. |
| FE-17 | The intro says "There is no left-right rating." |
| FE-18 | `api.sources` follows `offset` until `total`. Tested. |
| FE-19 | 404 and 422 are "not found" with no retry; error and not-found states have an `h1`. |
| FE-20 | `THIRD-PARTY.md` and the OFL text shipped in `/third-party/`; mentioned in the README. |

Task 12 notes (CSP, `no-cache` on `sw.js` and `index.html`, referrer policy, reader URL in access logs) stay open for the deployment task.
