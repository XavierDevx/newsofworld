# Task 36: audit of the front end and of the app's risks

Date: 2026-12-22. Base: `main` at `99a2b9f`. No application code was changed. The fixes F1 to F10 of Task 34 and the limits already accepted in the ledger are not repeated here.

## 1. Summary

No Critical finding is confirmed. Ten are Important. The ones to act on first:

- **I1: summaries have almost stopped.** In every production cycle sampled since 2026-12-11, 30 stories were tried and 0 or 1 summary was written.
- **I2: Neon.** The transfer counter is past 5 GB, and storage is at about half of its limit and growing with deletion off.
- **I3 and I4: fix or test both before the `/api` switch (Task 35, T8).** Section lists may be mixed up by Netlify's cache, and story links die within about two hours.

What works: no axe violation of serious or critical impact, no sideways overflow and no script error in 168 page states; the keyboard reaches everything with a visible focus ring; the reviewed SSRF guard, CSP, parametrised SQL and secret handling showed no new problem.

## 2. How it was checked

| Check | Result |
|---|---|
| Suites | backend 557 passed, Playwright 122, Vitest 77, Worker 81, type check and build clean |
| Screenshots with a mocked API | 168: nine pages, plus loading, empty and error states of four of them; 390 and 1280 px; light and dark; English and Spanish; axe on each. A sample was looked at by eye, not all 168 |
| Reproductions | throwaway scripts on local PostgreSQL, the repo's fake D1, the Worker module in Node, and Chromium |
| Production, read only | worker logs from GitHub Actions, Neon project figures, `/health` of the deployed Worker (503 `empty`, as expected) |

Labels: **Reproduced** (run here), **Production** (seen in real logs or figures), **By reading** (code only), **Unverified** (depends on something not reachable from here).

## 3. Critical

None confirmed. I3 becomes Critical at the switch if Netlify behaves as its blog says.

## 4. Important

### I1. Large stories hold all the summary slots and never get a new summary
- **Where:** `backend/now/enrich.py:72-74` and `:85-86`; `backend/now/worker.py:353-377`; `MAX_ARTICLES = 12` in `backend/now/llm.py:19`.
- **Why:** the worker picks 30 stories whose summary is older than their last article, largest first. The summary reads only the *earliest* 12 articles, so on a story with more than 12 a new article changes nothing: the hash is equal, nothing is written, the date stays old, and the story is picked again next cycle.
- **Effect:** smaller stories wait without a summary, and the largest stories keep a summary of their first 12 reports.
- **Evidence:** Reproduced: 30 such stories and 5 small ones without a summary; in five cycles, 30 tried, 0 written, no small story picked. Production: all 17 cycles sampled from 2026-12-11 to 2026-12-22 (skipped ones left out) show `enrich_attempted: 30` and `enriched` 0 or 1. That the slots are held by this exact cause in production is inferred; the logs do not name the stories.
- **Fix:** record when a story was last checked and select on that; choose the 12 articles so that recent ones enter (for example the first 4 and the latest 8).

### I2. Neon is past its transfer allowance, and storage is on course to fill
- **Where:** `NOW_PRUNE` (off by default), `backend/now/retention.py`; figures from the Neon project.
- **Transfer:** 5.46 GB on 2026-12-22 for the period that ends on 2027-01-01; the Free plan allows 5 GB. Cycles were still succeeding at 18:00 UTC. Either the allowance was reset or enforcement is late; which one is **unverified**. If it is enforced, the API and the worker stop until 1 January.
- **Storage:** 541 MB (517 MiB) against a branch limit of 1,024 MiB. HANDOFF recorded 0.13 GB on 2026-12-11. If both figures measure the same thing, that is about 37 MB a day and the limit is reached in the first days of January. Neon's FAQ, seen only in a search summary, says writes then fail.
- **Evidence:** Production. The last cycle reports 43,389 raw items, 2,045 articles and 2,000 stories (the cap per cycle) ready to delete.
- **Fix (Javier's decision):** confirm the allowance in Neon's Billing page, and set `NOW_PRUNE=delete` after reading the reported numbers.

### I3. After the switch, Netlify may serve one section's list for another
- **Where:** `cloudflare/worker.js:19-20` (`s-maxage=600`, no `Netlify-Vary`); `docs/tasks/task-35-cloudflare-worker.md:301` says Netlify's key is the full URL.
- **Why:** Netlify's blog says that by default the query string is **not** part of the cache key. If that holds for proxied answers, the first `/api/digest` cached is served for every section, order and language for ten minutes.
- **Evidence:** the missing header is Reproduced. Netlify's behaviour is **Unverified**: its site was not reachable, the text comes from search results, and none of them covers external rewrites. The checks in Task 35 §5.4 ask for one section twice and would not notice.
- **Fix:** send `Netlify-Vary: query=section|sort|lang|limit|offset` (confirm the list against the Worker's parameters), and compare the bodies of two sections before and after the switch.

### I4. After the switch, story links stop working within about two hours
- **Where:** `backend/now/publish.py:243-247`; `frontend/src/components/Remote.tsx:33-34`.
- **Why:** each publish deletes the story pages that are no longer in a current list. The Worker answers 404 and the page says "This story does not exist."
- **Effect:** shared links, bookmarks and open tabs break. A list still in a cache can also point to a deleted story. Task 35 accepts that old links differ, but not how soon.
- **Evidence:** Reproduced with the fake D1: 60 stories, a publish, 300 newer stories (production adds 50 to 420 per cycle), a second publish: 0 of the 20 stories of "Latest" were still served.
- **Fix:** delete a story page only when it has been out of the lists for about 8 days, the shortest retention time; check the size against D1's 500 MB.

### I5. "N republished a wire" is not a real count
- **Where:** `frontend/src/lib.ts:285-286`.
- **Why:** it subtracts distinct sources from outlets. That gives the number of repeats, not of outlets that used a wire, and copies with no agency credit are also called a wire.
- **Evidence:** Reproduced with the backend's own counter:

| Case | Page says | True |
|---|---|---|
| Two outlets, both with the same AFP wire | 1 republished a wire | 2 |
| One outlet with its own text, two with AFP | 1 republished a wire | 2 |
| Two outlets, same text, no agency credited | 1 republished a wire | no known wire |

- **Effect:** an unsupported claim in the header of the story, against the project's main promise.
- **Fix:** say only what is known ("7 outlets, 5 distinct sources: repeated texts count once"), or have the API send the real count.

### I6. The story page gives two different numbers of outlets
- **Where:** `frontend/src/lib.ts:326-335`; `backend/now/api.py:484`.
- **Why:** the header groups an outlet's section feeds into one outlet; the coverage timeline and the row's line count feeds. Nine registry entries have an `outlet` field.
- **Evidence:** Reproduced: the header says "7 outlets", the timeline "8 outlets reported it".
- **Fix:** group both by `source.outlet ?? source.id`.

### I7. When the API is down or slow, the site gives the wrong reason or none
- **Where:** `frontend/src/i18n.tsx:65-66` and `:214-215`; `frontend/src/useApi.ts:14-26`; `frontend/src/components/Remote.tsx:33-34`.
- **Evidence:** all Reproduced with the mock:

| API | What the visitor sees |
|---|---|
| 502 | Home: "Check your connection", although the fault is ours. Digest: "Could not load this page. Try again." |
| Never answers | "Loading…" still there after five minutes; there is no time limit |
| 200 with an empty list | "No stories in this period. Check again later.", with no pointer to Week |
| 404 on every path (for example, a removed host) | Story page: "This story does not exist." |

- **Fix:** stop waiting after about 15 seconds, say "The news service is not answering", offer Week when Today is empty, and treat a 404 as "no such story" only when it is the API's own JSON answer.

### I8. A tab left open keeps saying "the last 24 hours" about old news
- **Where:** `frontend/src/useApi.ts:14-26`; `frontend/src/components/StoryItem.tsx`.
- **Evidence:** Reproduced: 23 hours later, on return to the tab, the row still says "18 minutes ago" and no new request is made. An installed app that stays in memory should behave the same (**Unverified**). The staleness line planned in Task 35 (T7) will not cover it if it is computed only on load.
- **Fix:** load again when the page becomes visible and the data is more than about 15 minutes old, and recompute the ages.

### I9. The planned checks for the switch use a method the Worker refuses
- **Where:** `cloudflare/worker.js:208-210`; `docs/tasks/task-35-cloudflare-worker.md:269-270`.
- **Why:** `curl -sI` sends HEAD; the Worker answers 405 with `no-store`. The check would look like a failure and could never show a cache hit. Uptime monitors that use HEAD would report the site as down.
- **Evidence:** Reproduced on the Worker module (FastAPI also answers 405).
- **Fix:** accept HEAD like GET without a body, or use `curl -s -D - -o /dev/null` in the document.

### I10. Two public API paths read Neon on every call, with no cache or limit
- **Where:** `backend/now/api.py:551` (`/stories/{id}`) and `:596-614` (`/sources`, called on each Home visit).
- **Why:** the hour-long cache covers only the lists. A crawler or a loop can spend the rest of the transfer allowance (see I2).
- **Evidence:** By reading; bytes per call not measured. It ends when Fly is removed (Task 35, T9).
- **Fix:** until then, put both behind the existing in-process cache with a bounded size.

## 5. Minor

### Front end

| # | Where | Finding | Evidence | Fix |
|---|---|---|---|---|
| M1 | `pages/Home.tsx:78` | Any query string sends Home to the Digest, so `/?utm_source=linkedin` or `/?fbclid=…` never shows Home. Relevant for a portfolio link | Reproduced | Redirect only when `v` or `s` is present |
| M2 | `App.tsx:11-14` | The unknown-URL page is one line with no link, and keeps the previous page's tab title | Reproduced | Add links to Home and Digest, and `useTitle` |
| M3 | `components/Remote.tsx` | "Try again" disappears when pressed and focus falls to `body` | Reproduced | Move focus to the results container or keep the button mounted |
| M4 | `lib.ts:206-212` | Five sources show the country as "INT" | Reproduced | Label it "International" / "Internacional" |
| M5 | `components/Footer.tsx:24-30`, `styles.css:1035` | Small tap targets: licence links 16 px high, outlet links in the timeline and two links on Home 19 px. Spacing may still meet WCAG 2.5.8; not calculated | Measured | Add vertical padding up to 24 px |
| M6 | `pages/Story.tsx:44,109`, `components/Footer.tsx:24-30`, `pages/Reader.tsx:22` | Links open a new tab without saying so (14 on the test story) | Reproduced | Add hidden text "(opens in a new tab)" |
| M7 | `pages/Story.tsx` to Sources | From a story, an outlet link leads to Sources with no Back link and no current item in the menu; focus stays on `main` while the view jumps to the profile | Reproduced | Add Back and focus the profile heading |
| M8 | `pages/StoryList.tsx` | With Shift+Tab, a story row stops with its top 61 px under the fixed header (partly hidden, not fully) | Reproduced at 390 px | `scroll-padding-top` on `html` |
| M9 | phone weather strip; story loading state | axe, moderate: the strip is outside any landmark (390 px, every page); the story page has no `h1` while loading | Reproduced | Put the strip inside `header`; add a hidden heading |
| M10 | `public/sw.js:36-38` | Any page opened becomes the offline copy of the app: after opening the font licence, offline Home shows the licence text | Reproduced | Save only HTML that is the app shell |
| M11 | `public/sw.js` | Offline does not work after a single visit, only from the second | Reproduced | Store the shell on install |
| M12 | `index.html:17-20` | Without JavaScript, or if the script fails, "Loading…" stays for ever | Reproduced (JavaScript off) | Add `noscript` text |
| M13 | `index.html` | No Open Graph tags, so shared links have no preview | By reading | Add static title, description and image |
| M14 | `components/StoryItem.tsx:19` | A topic the front end does not know breaks the whole list. The backend sends only known ones today | Reproduced | Leave out unknown topics |
| M15 | `i18n.tsx` | In Spanish "Resumen" is both the Digest page and a story's summary | Read on screen | Rename the page, for example "Portada" or "Hoy" |

Paths in this table are relative to `frontend/src/`, except `public/` and `index.html` (in `frontend/`).

### Backend, Worker and hosting

| # | Where | Finding | Evidence | Fix |
|---|---|---|---|---|
| M16 | `backend/now/publish.py:41,195-200` | With hourly cycles, "every 90 minutes" becomes every two hours: 9 publishes a day, not the 16 in Task 35 §3.3. With extra scheduled runs, about 12 | Simulated | Set 60 minutes or correct the document; recheck Neon's transfer |
| M17 | `backend/now/publish.py:235-237` | A page over the size limit is skipped with only a log line; the old copy stays and the publish counts as complete | By reading | Report the number skipped |
| M18 | `backend/now/ingest.py:317-324` | Dates up to one day ahead are accepted, so an article 23 hours ahead stays on top of "Latest" and keeps asking for a summary (see I1) | Date accepted: Reproduced; the effect by reading | Replace any date more than a few minutes ahead with the fetch time |
| M19 | `netlify.toml:29-32`, `_headers` | A missing `/assets/…` file is answered with `index.html`, status 200; the browser and the service worker could keep that HTML as a script for a year | **Unverified** on Netlify | Add a 404 rule for `/assets/*` before the last one |
| M20 | `netlify.toml:29-32` | Unknown URLs and `/robots.txt` answer 200 with the app | By reading | Add `robots.txt`; accept the rest or list the routes |

The gap "`/read` returns 404 until T6" looks harmless in practice: all 138 registry sources are `link_only`, so "Read here" is not offered for them (by reading).

## 6. Design improvements

These are opportunities, not defects. Questions Q1 to Q4 are those of Task 34, section 8.

| # | Opportunity | Depends on |
|---|---|---|
| D1 | On a phone the first story on Home starts 950 px down, below the first screen. Put stories first and shorten the manifesto | **Q3** |
| D2 | Cooler, less yellow light palette | **Q1** |
| D3 | Lighter or different reading font; story titles are heavy and close in weight to the page title | **Q2** |
| D4 | Draw the story's line once on opening | **Q4** |
| D5 | Digest rows all have the same weight. Give the first story more room so that the ranking is visible | none |
| D6 | The story header says "5 distinct sources" twice in three lines. Merge both lines (together with I5) | none |
| D7 | Sources is one long list of full profiles (138 in the registry). Group by country, add a filter and show the profile on demand | none (T6 of Task 34) |
| D8 | On a phone nothing says that the section row scrolls beyond the cut label. Add a fade at the edge | none |
| D9 | One shared design for empty, error and not-found pages, with a reason and a next step (I7, M2) | none |

## 7. Not verified

- **The live site.** Netlify and Fly were not reachable from here. Whether production shows no news today, and why, is unknown. The worker is running and Neon answers, so a stopped ingestion is not the cause.
- **Netlify:** cache key, time limit of the proxy, and headers on missing files.
- **Neon:** whether the transfer allowance was reset, and what happens at each limit.
- **Real D1:** nothing has been published yet; publishing was tested with the fake.
- **Real devices and screen readers.** Only Chromium was used.
- **DNS rebinding in the reader** and the other limits already accepted were not tested again.
