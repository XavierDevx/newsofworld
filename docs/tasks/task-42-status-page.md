# Task 42: public pipeline status page (design only)

Approved by Javier on 2026-12-22, as relayed by the coordinator: "a public pipeline status page (cycles, errors, stories deleted by retention, summaries written vs attempted)". Nothing here is implemented. It is a large task by `CLAUDE.md` (public API and more than one module), so code waits for the answers in section 9.

This design assumes that `task-36-fixes-backend` and `task-36-wire-count` are merged.

## 1. Recommendation

**Worth building, small, and not first.** It costs Neon nothing and shows the data-engineering side of a portfolio project. Build it after two things:

1. **The Task 36 summary fix is merged and seen working.** Until then the page would publish a broken number (section 2).
2. **The `/api` switch to the Cloudflare Worker is done** (Task 35, T8). Until then a visitor's request goes to Fly, which cannot read D1.

If time is short, the free alternative is a link to the public run history of the `worker` workflow on GitHub. It shows whether cycles ran, but not what they did.

## 2. What the real numbers look like

Source: the public GitHub Actions logs of the last 300 `worker` runs, 2026-12-11 17:00 to 2026-12-22 19:00 UTC. The database was not read.

| Measure | Value |
|---|---|
| Runs | 300: 220 with a cycle report, 79 skipped by the quiet hours, 1 failed |
| The failed run | 2026-12-18 20:00: GitHub could not check out the repository, so Python never started |
| Cycle length | median 123 s, longest 279 s |
| New articles, new stories | 85,356 and 60,241 |
| Feed failures | 299 (network 104, HTTP 429 69, HTTP 403 51, HTTP 404 38, malformed 36, other 1); 85 cycles had no error |
| Summaries | **6,600 attempted, 57 written, 16 failed** |
| Retention | mode `report` in the last six of these cycles; `delete` since the next one (20:00 UTC on 22 December) |

Three consequences for the design:

- **"Written vs attempted" misleads as it stands.** 57 of 6,600 looks like a 99 % failure rate. Only 16 attempts failed. The other 6,527 wrote nothing, most likely because the text had not changed (the cause the audit infers in I1, fixed in Task 36). The report cannot tell the cases apart, because `enrich_story` returns only true or false. The page needs **written, unchanged, empty and failed**.
- **"Deleted by retention" can be false.** The report has the same `retention` numbers whether rows were deleted or only counted (retention review, I2). On 22 December the 19:00 cycle only counted and the 20:00 cycle deleted, and both say `stories: 2000, articles: 2045`. The page must know which one happened.
- **Some failures cannot report themselves.** The run of 18 December left no trace a Python stage could write. The page must show the gap, not a clean record.

## 3. Data flow

```
worker (GitHub Actions)                       Cloudflare                Browser
run_cycle() -> CycleReport
main(): cycle ended, well or badly
  -> status.record(report)   -- D1 REST -->   snapshots, key "status"
                                              Worker: GET /status  -->  /status page
```

- **One row, no schema change.** Key `status` in the existing `snapshots` table. `publish.py` deletes only keys that start with `story:`, `list:` or `sources`, so it leaves this one alone.
- **Written at the end of every cycle**, not only when a publish is due (about every two hours). It is called from `main()`, outside the stages, so an aborted cycle is recorded too, **including one that failed because Neon was down**. This is why the history lives in D1 and not in a Neon table.
- **Read, add, write back.** Read the row, add this cycle, drop old entries, write it. The workflow's concurrency group allows one run at a time. A run that ends with "another cycle is running" records nothing.
- **If the read fails, do not write**, or a brief D1 fault would erase the history. A missing row starts a new history with its start date.
- **A failure here never turns a cycle red.** It logs the exception class only.
- **The Worker** adds one route that returns the stored row without parsing it, with the usual headers.
- **FastAPI does not get this route.** The conformance test lists it as a known difference. Locally, the page says the status is not available.

### 3.1 Contract

```json
{
  "version": 1,
  "since": "2027-01-05T14:00:00+00:00",
  "updated_at": "2027-01-12T18:03:31+00:00",
  "cycles": [
    {
      "at": "2027-01-12T18:03:31+00:00",
      "result": "ok",
      "seconds": 124,
      "feed_failures": {"network": 1, "rate_limited": 1},
      "articles": 474,
      "stories": 327,
      "summaries": {"written": 12, "unchanged": 15, "empty": 1, "failed": 2},
      "retention": {"mode": "delete", "stories": 310, "articles": 325}
    }
  ],
  "days": [{"day": "2027-01-12", "cycles": 9, "failed": 0, "articles": 4100, "stories": 2900,
            "feed_failures": 14, "summaries_written": 96, "summaries_failed": 5,
            "stories_deleted": 2800, "articles_deleted": 2950}]
}
```

- `cycles`: the latest 48. `days`: the latest 90, in UTC.
- `result`: `ok`, `partial` (work was left for the next cycle) or `failed` (`exit_code()` is not 0, or the cycle aborted).
- `retention.mode`: `delete` (rows were deleted), `report` (only counted), `held` (deletion was on but the cycle's safety check stopped it), `unknown` (the stage failed, so some rows may be gone) or `off`. Only `delete` counts add to `days`.
- Feed failure classes: `network`, `rate_limited`, `refused`, `not_found`, `malformed`, `other`.

## 4. Cost

| Resource | Use | Limit | Basis |
|---|---|---|---|
| Neon transfer, storage, compute | **0** | | every number is already in the worker's memory |
| D1 storage | **about 29 KB**, one row, does not grow | 500 MB | 48 real reports converted to a near-identical format, plus 90 sample day entries |
| D1 writes | about 2 rows per cycle, about 40 a day | 100,000 a day | computed; the logs show 17 to 21 cycles on a normal full day |
| D1 REST calls | 2 per cycle | 1,200 per 5 minutes | by design |
| D1 reads by visitors | 2 rows per request that is not cached | 5 M a day | same as the other routes |
| Money | $0 | | |

The D1 and API limits are those of Task 35 §0.2, taken from search results and not yet confirmed.

## 5. What must not be public

The row is built from an **allowlist of numbers and fixed words**. No string from the report is ever copied. A test puts a marker in every free-text field of the report (`errors`, `skipped`, `notes`) and checks that it never reaches the row.

| Not shown | Why |
|---|---|
| Error text, host names, exception classes | they can carry addresses or internal details, and help nobody reading the page |
| Which outlets failed | "refused" beside a name reads as an accusation, and tells outlets they are being fetched (question 1) |
| Neon or D1 usage, limits left | tells an attacker how close the site is to stopping |
| Account, project and database ids, `workers.dev` address, run ids | internal |
| LLM provider, model, quota | internal; a failed count is enough |
| Story ids or titles of deleted stories | a deleted story must not come back through this page |
| Article text of any kind | product invariant |

The Actions logs of this repository are already public and say more than this page will (feed names, story ids of failed summaries). The page adds no new exposure, and hiding a detail here does not hide it there.

## 6. The page

`DESIGN.md` comes first: a new section 5.x, and a change to 5.11, which today says the footer has no other links.

- **Route** `/status`, linked from the footer only. It uses the 36 rem reading column.
- **Text and one plain table. No charts, gauges, or green and red lights.** `DESIGN.md` rules out dashboards and colour that carries meaning alone.

```
Pipeline status

The last cycle finished 24 minutes ago. It found 474 new articles
and wrote 12 summaries. 2 feeds did not answer.

Last 7 days
  Cycles that finished                    118, 1 failed
  New articles                            48,200
  Summaries written                       610, 31 failed
  Stories removed for age                 29,400

Day by day                                (table, one row per day)

Stories are removed 8, 30 or 90 days after their last report,
depending on how many outlets covered them. Recorded since 5 January 2027.
No cycles run at night in Chile. A cycle that never started is not listed.
```

(The numbers above are invented.)

- **Older than 9 hours** (the Worker's own limit): the first line becomes "No cycle has finished for N hours." The age comes from `updated_at` and the visitor's clock, so it is right even when the pipeline is dead.
- **Retention only counting:** "Removal is off: N stories are past their time." Never "removed".
- **Status missing or D1 down:** "The status is not available right now", with a link to the run history on GitHub.
- "Unchanged" and "empty" appear only in the detail of the latest cycle, as "15 checked, nothing new".

## 7. Steps

| # | Step | Size | Depends on |
|---|---|---|---|
| S1 | Make the report truthful: `enrich_story` returns `written`, `unchanged`, `empty` or `failed`, and the report counts each; retention reports its real mode, with `unknown` when it fails midway. Tests first | S | Task 36 merged |
| S2 | `backend/now/status.py`: allowlist, merge, trim, D1 read and write, the call in `main()`. Tests: marker test, aborted cycle, Neon down, failed read does not write, 49th cycle, day change, D1 fault does not turn the cycle red | M | S1 |
| S3 | Worker route `/status`, unit tests, known difference in the conformance test | S | S2 |
| S4 | `DESIGN.md`, then the page, both languages, footer link; Vitest, Playwright and axe for the normal, stale, only-counting and missing states | M | S3, answers to section 9 |
| S5 | Independent review, merge, compare the first real row with that cycle's log line, update docs | S | S4, Task 35 T8 |

S1 to S3 can go live before the switch, so history starts early.

## 8. Risks

| Risk | Handling |
|---|---|
| The page shows the project in a bad light: routine feed failures happen in most cycles | say "did not answer", keep feed failures apart from failed cycles, and wait for the summary fix |
| Looks healthy while nothing runs | the age line; it is the first thing on the page |
| The history lives in one D1 row and can be lost (Task 35's recovery empties the table) | accepted: it starts again and `since` says so. The recovery command should exclude the key: `DELETE FROM snapshots WHERE key <> 'status'` |
| A forged row, if the D1 token leaks | same risk and answer as Task 35 §7; the page renders numbers and known words only |
| Numbers read as audited facts | they are what the worker says about itself; the page links to the code |

## 9. Questions only Javier can answer

1. **May the page name the outlets whose feeds fail?** Recommendation: **no**, only counts by type.
2. **Should it include the days before the summary fix?** They can be rebuilt from the Actions logs while GitHub keeps them (90 days by default, not checked for this repository). Recommendation: **no**. Start clean and say since when. "57 summaries in 11 days, then N after the fix" is a good story for the README, not for this page.
3. **Is a footer link enough?** Recommendation: **yes**. The header and the Home stay as they are.

## 10. Not verified

- The behaviour of a real D1: publishing has not run in production yet.
- The effect of the Task 36 summary fix in production.
