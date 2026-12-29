# Entry Screen Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One entry screen with the event block, category filters, search and a dense news list, fed by static JSON, with no database, API or AI at run time.

**Architecture:** A Python job reads the feeds with the ingestion's own fetch and cleaning code, merges them with what is already published (7 days) and writes static JSON next to the built front end. The React app reads those files and the context export. Cloudflare serves both.

**Tech Stack:** Python 3.12, feedparser, httpx, pydantic; React 19, TypeScript, Vite; Vitest, Playwright with axe; wrangler static assets; GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-29-now-entry-screen-design.md`

## Global Constraints

- No third-party text in the repository, in job logs or in artifacts. Logs carry ids and counts only.
- Nothing turns on by itself: the publish workflow runs only if the repository variable `NOW_PUBLISH` is `true`, and it stays unset until Task 2's review allows it.
- An item leaves 7 days after its publication date. At most 200 items per category file, 100 in `latest.json`, 3 per source among the first 30 of "Todo".
- Categories, exactly: `chile`, `mundo`, `tecnologia`, `salud`, `deporte`, `cine-tv`, `videojuegos`, `economia`.
- CSP `style-src 'self'`: no inline styles. Keyboard, 360 px, both themes, 44 px targets.
- Interface strings go in `src/i18n.tsx` in both languages.
- The JavaScript sent stays within 116 KB compressed (today 106 KB).
- Rulings are written where the work is recorded; findings of any review are all fixed or accepted in writing (`CLAUDE.md`).

## Review Focus

1. A feed with HTML, script or a `javascript:` link: text is shown as text; a link that is not `http(s)` never reaches the JSON.
2. The published files cannot be read back (500, timeout, or the app's own page with status 200): nothing is published.
3. An undated or future-dated item: it must never stay for ever by being re-dated on each run.
4. A category file that fails to load: the filter says it failed, not "no news"; search says what it did not search.
5. No publishable dossier, or its file fails: no empty frame, the news still shows.

## File map

| File | Responsibility |
|---|---|
| `backend/now/newsfeed.py` (new) | Items, merge and expiry, files, read-back, command line |
| `backend/now/registry.py` | `category`, `news_use` |
| `sources/sources.yaml`, `sources/SCHEMA.md` | One category per feed |
| `frontend/src/news.ts` (new) | Load files, search, ages |
| `frontend/src/pages/Entry.tsx` (new) | The screen |
| `frontend/src/components/EventStrip.tsx`, `NewsList.tsx`, `NewsFilters.tsx` (new) | Its three blocks |
| `frontend/wrangler.toml`, `.github/workflows/publish.yml` (new) | Hosting and the job |

---

### Task 1: A green CI (not in the design; added so later tasks can be trusted)

**Files:** `backend/tests/test_worker_conformance.py` or `cloudflare/worker.js`, as the cause dictates.

`test_the_worker_answers_like_the_api` fails in CI and passes here: 5 of 97 requests differ in the `Allow` header of 405 answers. CI installs FastAPI 0.170.1; this checkout has 0.169.1.

- [ ] **Step 1: Reproduce** with `cd backend && uv pip install "fastapi==0.170.1" && .venv/bin/pytest -q tests/test_worker_conformance.py`. Expected: FAIL with "5 of 97 requests differ". If it passes, the cause is elsewhere: use superpowers:systematic-debugging on the CI log.
- [ ] **Step 2: Fix the side that is wrong** (compare both `Allow` values against RFC 9110: the methods the resource supports). Never drop `Allow` from the comparison.
- [ ] **Step 3: Verify.** `make check`. Expected: all pass with 0.170.1.
- [ ] **Step 4: Commit.**

### Task 2: Terms review of the feeds (done by someone other than the author of this plan)

**Files:** Create `docs/reviews/feed-terms-review.md`.

**Produces:** per outlet, one of `extract`, `title` or `none`, with the URL and date of the terms read, or "no terms found".

This needs a machine that reaches the publishers (the sandbox does not). Ask Javier before fetching from his computer; a refusal of automated access by a site is recorded, not worked around.

- [ ] **Step 1: Write the table** with one row per outlet (not per feed): terms URL, what they say about showing and keeping title and extract, verdict.
- [ ] **Step 2: Set the verdict for outlets with nothing readable** to `title`, and say so. Javier can override it in writing.
- [ ] **Step 3: Commit.** The verdicts are applied in Task 3.

Tasks 3 to 8 do not wait for this one. Task 9 does.

### Task 3: Category and news use in the registry

**Files:** Modify `backend/now/registry.py`, `sources/sources.yaml`, `sources/SCHEMA.md`. Test `backend/tests/test_registry.py`.

**Produces:** `Category = Literal[...]` (the eight values); `SourceEntry.category: Category | None = None`; `SourceEntry.news_use: Literal["extract", "title", "none"] = "extract"`.

- [ ] **Step 1: Failing tests**

```python
def test_every_shipped_feed_has_a_category() -> None:
    entries = load_registry(ROOT / "sources" / "sources.yaml")
    assert [e.id for e in entries if e.category is None] == []

def test_an_unknown_category_is_refused() -> None:
    with pytest.raises(ValidationError):
        SourceEntry(**{**valid_entry(), "category": "politica"})
```

`valid_entry()` is a test helper returning the fields of the first shipped entry as a dict.

- [ ] **Step 2: Run** `cd backend && .venv/bin/pytest -q tests/test_registry.py`. Expected: FAIL (`category` is an extra field).
- [ ] **Step 3: Add the fields; assign the 138 categories** by the feed's own subject; a general Chilean outlet is `chile`, any other general feed `mundo`. Put the count per category in the commit message so Javier can check it. Apply Task 2's verdicts if they exist.
- [ ] **Step 4: Run** `make check`. Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 4: Feed builder

**Files:** Create `backend/now/newsfeed.py`, `backend/tests/test_newsfeed.py`.

**Consumes:** `fetch_feed(source, client, None) -> FetchResult`, `DomainLimiter.slot(url)`, `_canonical_or_none(url)`, `_extract(summary)` from `now.ingest`; `load_registry`.

**Produces:**
- `Item` (pydantic): `url: str`, `title: str`, `source: str`, `language: str`, `category: str`, `published: datetime`, `extract: str`.
- `build_items(entry: SourceEntry, fetched: list[FeedItem], now: datetime) -> list[Item]`
- `merge(previous: list[Item], fresh: list[Item], registry: list[SourceEntry], now: datetime) -> list[Item]`, newest first
- `latest(items: list[Item]) -> list[Item]`
- `write_files(out: Path, items: list[Item], failed: list[str], registry: list[SourceEntry], now: datetime) -> None`

Files: `news/latest.json`, `news/<category>.json`, `news/status.json` (`{"at", "feeds", "failed"}`), `sources.json` (id, name, country, language, type, quality, category, site of the feed).

Decisions: an item with no date is not listed (it could never expire honestly). For a URL already published, its published date is kept. A future date becomes `now` on first sight. `news_use` "title" empties the extract; "none" drops the source. A source that left the registry drops its items.

- [ ] **Step 1: Failing tests**

```python
NOW = datetime(2027, 1, 10, 12, tzinfo=UTC)

def test_an_item_older_than_seven_days_leaves() -> None:
    old = item(url="https://a.example/1", published=NOW - timedelta(days=7, seconds=1))
    kept = item(url="https://a.example/2", published=NOW - timedelta(days=6, hours=23))
    assert [i.url for i in merge([old, kept], [], REG, NOW)] == [kept.url]

def test_a_known_url_keeps_its_first_date() -> None:
    first = item(published=NOW - timedelta(days=3))
    again = item(published=NOW)
    assert merge([first], [again], REG, NOW)[0].published == first.published

def test_an_undated_item_is_not_listed() -> None:
    assert build_items(ENTRY, [feed_item(published_at=None)], NOW) == []

def test_hostile_feed_content_is_cleaned() -> None:
    got = build_items(ENTRY, [feed_item(url="javascript:alert(1)")], NOW)
    assert got == []
    [one] = build_items(ENTRY, [feed_item(title="<b>Hi</b>", summary="<script>x()</script>Text")], NOW)
    assert "<" not in one.title + one.extract

def test_latest_caps_a_busy_source_in_the_first_thirty() -> None:
    head = latest(busy_source_items(50) + other_source_items(40))[:30]
    assert sum(i.source == "busy" for i in head) == 3

def test_news_use_is_applied() -> None:  # "title" empties extracts, "none" drops the source
    ...

def test_category_files_hold_at_most_200(tmp_path: Path) -> None:
    ...
```

The two `...` tests assert exactly what their names say; write them out before running.

- [ ] **Step 2: Run** `.venv/bin/pytest -q tests/test_newsfeed.py`. Expected: FAIL, no module.
- [ ] **Step 3: Implement.** Strip tags from titles with the same rule as `_extract`. Sort by `(published, url)`.
- [ ] **Step 4: Run** `make check`. Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 5: Read-back and command line

**Files:** Modify `backend/now/newsfeed.py`, `backend/tests/test_newsfeed.py`, `.gitignore` (add `frontend/public/news/` and `frontend/public/sources.json`).

**Produces:** `read_previous(base: str, client: httpx.Client) -> list[Item]` (raises `ReadBackError`); `main(argv: list[str] | None = None) -> int` for `python -m now.newsfeed OUT (--previous URL | --first-run)`.

- [ ] **Step 1: Failing tests**, with `httpx.MockTransport`:
  - `test_read_back_refuses_the_app_page`: status 200, `text/html` → `ReadBackError`.
  - `test_nothing_is_written_when_the_read_back_fails`: `main([...])` returns 1 and `OUT` does not exist.
  - `test_nothing_is_written_when_most_feeds_fail`: more than half fail → 1, nothing written.
  - `test_one_failing_feed_is_listed_in_status`: returns 0, `status.json` `failed == ["b"]`.
  - `test_the_output_names_no_title`: `capsys` and `caplog` contain no item title or extract.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.** 8 threads, one `DomainLimiter`; `--previous` reads `status.json` and every category file; write to a temporary directory and rename at the end.
- [ ] **Step 4: Run** `make check`. Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 6: News on the screen

**Files:** Modify `DESIGN.md` first; create `frontend/src/news.ts`, `news.test.ts`, `pages/Entry.tsx`, `components/NewsList.tsx`, `components/NewsFilters.tsx`, `tests/entry.spec.ts`, `tests/news-fixtures.ts`; modify `App.tsx`, `i18n.tsx`, `styles.css`, `context.ts` (export `readJson`).

**Produces:** `NewsItem` (the fields of `Item`, `published: string`); `loadNews(name: "latest" | Category, signal): Promise<NewsItem[]>`; `loadStatus(signal): Promise<NewsStatus>`; route `/` with `?c=<category|eventos>`.

- [ ] **Step 1: `DESIGN.md`.** One entry screen; sans-serif and tighter rows; two columns of rows; no serif headlines, no manifesto. Colours, focus, targets, "no source" and finite lists stay.
- [ ] **Step 2: Failing tests** in `tests/entry.spec.ts`: at 1440×900 ten rows are visible without scrolling; `?c=chile` shows only Chile and survives a reload; "Extracto" opens under its row and is a `button` with `aria-expanded`; a failed category file shows the error with "retry", not the empty text; a row links out with `rel="noreferrer"`; at 360 px there is no horizontal scroll and the first row is on screen; axe passes in both themes; an item whose language differs from the interface shows its language code.
- [ ] **Step 3: Run** `cd frontend && CHROMIUM_PATH=/opt/pw-browsers/chromium npx playwright test tests/entry.spec.ts --trace off`. Expected: FAIL.
- [ ] **Step 4: Implement.** "Eventos" lists the dossiers from `loadIndex`. The list states "Updated N hours ago" from `status.json`.
- [ ] **Step 5: Run** the same command and `npm test`. Expected: PASS.
- [ ] **Step 6: Commit.**

### Task 7: Event block and search

**Files:** Create `components/EventStrip.tsx`; modify `pages/Entry.tsx`, `news.ts`, `news.test.ts`, `tests/entry.spec.ts`, `i18n.tsx`, `styles.css`.

**Consumes:** `loadIndex`, `loadDossier`, `timeline(d)`, `EventTimeline`, `EvidenceLinks`.

**Produces:** `matches(text: string, query: string): boolean` (ignores case and accents); `search(query, items, dossiers) -> {news, events, facts}`.

- [ ] **Step 1: Failing tests.** Unit: `matches("Economía", "economia")`; search finds by outlet name, extract and fact. Browser: the compact line labels first fact, last fact and each gap (on 360 px only the two dates); "Ver cómo llegamos" opens in place with `aria-expanded` and shows the selected fact's sources; the newest `as_of` wins; with an empty index, or a dossier that fails to load, there is no block and the news shows; a draft never appears from a normal export; at 1440×900 the block and ten news rows are visible without scrolling; focusing the search box loads the other category files, and a file that fails is named under the results.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** unit and browser tests. Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 8: Header, routes and removal of the old screens

**Files:** Modify `App.tsx`, `components/Layout.tsx`, `pages/Settings.tsx`, `pages/Sources.tsx`, `pages/ContextPage.tsx` (back goes to `/?c=eventos`), `i18n.tsx`, `public/_headers`, `tests/`. Delete `pages/Home.tsx`, `Story.tsx`, `StoryList.tsx`, `Reader.tsx`, `ContextList.tsx` and the components, helpers and `api.ts` calls only they use.

**Produces:** header NOW, search, ES/EN button (`setLang`), theme, settings; `/sources` reads `sources.json` and `news/status.json`; `/context`, `/digest`, `/stories`, `/story/:id`, `/read` redirect.

- [ ] **Step 1: Failing tests:** each old address lands on `/` (`/context` on `/?c=eventos`); the header has no page names and fits one row at 360 px in Spanish; no request goes to `/api` on `/`, `/sources`, `/settings`, `/context/:id`; `/sources` names the feeds that failed.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Weather and an "About" text (the old manifesto) live in Settings; the summary-language setting goes.
- [ ] **Step 4: Remove the tests of the removed screens only,** and list each removed file or test block in the commit message. Theme, header, accessibility, service worker and not-found tests stay.
- [ ] **Step 5: Run** `make frontend` and `npm run build`; note the compressed JavaScript size. Expected: all pass, at most 116 KB.
- [ ] **Step 6: Commit.**

### Task 9: Hosting and the job (off until Task 2 allows it)

**Files:** Create `frontend/wrangler.toml`, `.github/workflows/publish.yml`, `backend/tests/test_publish_workflow.py`; modify `docs/deployment.md`, `docs/RESUMING.md`.

- [ ] **Step 1: Read Cloudflare's own limits page** for Workers static assets (deploys per day, file size, `_headers` support). Write the numbers in `docs/deployment.md`. If 12 deploys a day is not allowed, lower the schedule and rule it.
- [ ] **Step 2: Failing test** that parses the workflow: it runs only when `vars.NOW_PUBLISH == 'true'`; every action is pinned by SHA; it uploads no artifact; `concurrency` does not cancel a running publish.
- [ ] **Step 3: Write** `wrangler.toml` (`[assets] directory = "dist"`, `not_found_handling = "single-page-application"`, name `now-site`) and the workflow: cron `17 */2 * * *` and manual; export dossiers, run `now.newsfeed` with `--previous` (a `first_run` input for the first time), build, deploy with the wrangler of `cloudflare/`, using `CLOUDFLARE_DEPLOY_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` in the `production` environment.
- [ ] **Step 4: Run** `make check` and `npm run build`, then `npx --prefix cloudflare wrangler deploy --dry-run -c frontend/wrangler.toml`. Expected: it lists the built files and deploys nothing.
- [ ] **Step 5: Commit.**

**Javier's steps, after the merge:** read the terms review and set `NOW_PUBLISH=true`; run the workflow once with `first_run`; decide what Netlify and the `Workers Builds: newsofworld` integration should do (on merge, Netlify rebuilds with no news files, and that integration already fails on `main`).
