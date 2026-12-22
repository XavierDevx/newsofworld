# Risk review: retention and purge, before `NOW_PRUNE=delete`

2026-12-22, independent reviewer (Opus, clean context, not the author). Code reviewed: `main` at `99a2b9f`: `backend/now/retention.py`, `backend/now/purge.py`, `backend/scripts/purge_sources.py`, the retention stage of `backend/now/worker.py`, and how they interact with `backend/now/publish.py` and the plans of Task 33. No application code was changed. The production database was not touched; production facts come from the public worker logs.

## Verdict

**The deletion logic is correct, but do not switch it on yet.** No Critical finding: in every test it deleted exactly what the 8/30/90 rule says, and nothing the site lists. What is missing is around the code: the numbers Javier was told to read are capped and hide the real size, the way back is shorter than the first deletion takes, and an open question of Task 33 would change what is kept.

Before setting `NOW_PRUNE=delete`:

1. **Know the real size** (I1): fix the report, or run the count query in I1.
2. **Take a backup that outlives the deletion** (I2): one manual Neon snapshot or a `pg_dump`.
3. **Javier answers question 2 of Task 33** (I3), or accepts in writing that single-outlet stories older than 8 days are lost whatever he decides later.
4. **Leave `NOW_RETENTION` unset** (M1).

I4 and I5 do not block the switch, but once deletion is on, **do not run `purge_sources.py --apply` until they are fixed or accepted**. I6 blocks only the Task 33 slimming.

## Important

### I1. The report stops counting at 2,000 stories, so the numbers to read before switching on are wrong
`retention.py:34`, `:100`, `:131`. The count uses the same `LIMIT PRUNE_BATCH` as the deletion, and nothing in the output says it was reached.

Production logs: 1,701 stories on 2026-12-17 at 02:05 UTC, then exactly `stories: 2000, articles: 2045` from 10:04 UTC that day through the last cycle read (2026-12-22 18:03 UTC). `raw_items`, which has no cap, went from 0 to **43,389** in the same period. Raw items are written one per new article, so about 43,000 articles are past 8 days. With the ratio of the logs of 11 to 14 December (21,424 new stories for 30,015 articles, 86 cycles), that is **roughly 30,000 stories more than 8 days old**. Most should be single-outlet and go; how many is not known. This is an estimate, not a count.

Reproduction: 50,000 synthetic stories, 17,144 expired; report mode says 2,000. Small version: probe `p5`.

Fix: count without the limit and add `capped` or `expired_total`. Until then, Javier can run this read-only query (one row):

```sql
SELECT count(*) FILTER (WHERE d > 8 AND o <= 1) AS one_outlet,
       count(*) FILTER (WHERE d > 30 AND o = 2) AS two_outlets,
       count(*) FILTER (WHERE d > 90 AND o >= 3) AS three_or_more
FROM (SELECT extract(epoch FROM now() - s.last_published_at) / 86400 AS d,
             count(DISTINCT coalesce(src.outlet, src.id)) AS o
      FROM stories s LEFT JOIN articles a ON a.story_id = s.id
      LEFT JOIN sources src ON src.id = a.source_id
      GROUP BY s.id) t;
```

### I2. The way back is shorter than the first deletion, and nothing records what was deleted
Neon's Free plan restores **at most 6 hours back, and at most 1 GB of changes** ([plans](https://neon.com/docs/introduction/plans)). At 2,000 stories a cycle and 17 cycles a day, a backlog of about 30,000 takes about 15 cycles, close to a day. By the time the result is judged, its start can no longer be restored. All expired `raw_items` (43,389 on 22 December) go in the first cycle.

The record is also weak:
- If the stage fails after some chunks were committed, the report has `retention: {}` although rows are gone (`worker.py:258` runs only on success; `retention.py:158` commits per chunk). Probe `p4`: two stories deleted, report `{}` and `stage retention: RuntimeError`.
- The final JSON looks the same in `report` and `delete` mode. Only a log line names the mode (`worker.py`, end of `retain`).

Fix: take the backup right before the switch. Free includes one manual snapshot, which does not expire; a `pg_dump` counts against the 5 GB transfer. Check that it can be restored. In code: add the mode to the report and fill the result as chunks commit.

### I3. Switching on now decides an open question of Task 33, for good
`docs/tasks/task-33-free-hosting.md`, section 8, question 2, is unanswered. It proposes keeping single-outlet stories of ten "context sources" (CIPER, ProPublica, Agência Pública and others) for 30 days. The current code has no such exception, so about one day after the switch every single-outlet story of theirs older than 8 days is gone. These are also the likely antecedents for Phase 2. The opposite options in that question (4 days, sport capped at 8) only delete more and can wait.

Fix: Javier decides first. If he wants the exception, build and review it before the switch.

### I4. Purging a source makes retention delete other outlets' stories
`purge.py:74-98`, `retention.py:88-99`. Outlets are counted from the articles still stored. A story of three outlets, 20 days old, is kept for 90 days; purge two of the three and the next cycle deletes it with the surviving article. `task-24-retention.md:39` says the opposite ("articles removed earlier do not lower a count that was already above the line").

Reproduction: probe `p1`. It already applies to the 89 stories repaired by the purge of 10 December, and would matter most if the feeds listed in Task 33 are dropped.

Fix: either store the highest outlet count on the story and use it, or accept the effect, correct Task 24 and have the purge dry run count the stories that would drop below their keep time.

### I5. `purge_sources.py --apply` during a cycle can make retention delete fresh news
`purge.py:51-65` reads the surviving counts and dates, `:82-94` writes them later. It does not take the worker's lock (`CYCLE_LOCK_KEY`). If the worker adds an article in between, purge puts the old `last_published_at` back. Retention trusts that column (`retention.py:96-98`), not the articles' dates.

Reproduction: probe `p2`. A one-hour-old article was added during the purge; the story was left with `article_count` 1 and a date 40 days old, and the next `prune` deleted it together with the new article. The accepted limit in Task 31 covers only a failing cluster chunk that recovers; this loss is silent and permanent.

Fix: take the advisory lock in the script and refuse to run without it. Until then: pause the cron **and** check that no run is in progress. As a second barrier, retention could use `max(articles.published_at)`.

### I6. Task 33: dropping article embeddings would undo itself every cycle
`cluster.py:75`. `embed_pending` takes **every** article with `embedding IS NULL`, including those already in a story. If old embeddings are set to NULL as planned, the next cycle downloads title and extract of all of them, computes the vectors and writes them back.

Reproduction: probe `p8` (two clustered articles without a vector: `embed_pending` returns 2).

Fix, in the slimming task: add `story_id IS NULL` to that query, with a test.

## Minor

| ID | Finding | Evidence | Suggestion |
|---|---|---|---|
| M1 | `NOW_RETENTION=1:8` is valid and deletes everything older than 8 days, however many outlets. One edit of a repository variable, no warning (`retention.py:39-62`). | `p6`: 6 outlets, 9 days, deleted | Require rules for 2 and 3 outlets, or log the rules in every run |
| M2 | No brake on unusual deletions. It runs when every feed failed, and trusts the runner's clock; the batch limits stories only, not loose articles or `raw_items`. After a long outage the history shrinks with nothing coming in. | `p10` (all feeds down, 3 stories deleted), `p13` (clock one year ahead, all deleted) | Skip when ingestion failed completely, or when the newest article is more than a day away from the clock |
| M3 | The lock is checked when the stage starts, not between chunks, and expired ids are not checked again at the `DELETE`. If the lock is lost and a second worker adds an article to one of those stories, it is deleted too. Unlikely: a stage takes about a second. | `p14`, `p3` | Repeat the date condition in the delete, or check the lock per chunk |
| M4 | When embedding or clustering failed, loose articles are protected but stories are not: a one-outlet story goes although the second outlet's article is waiting for a vector. Needs a backlog of days or a very late item. | `p7` | Skip story deletion too when `clustered` is false |
| M5 | A purge does not reach D1. The removed text stays public until the next **complete** publish: for ever if the cron stays paused, and a `partial` publish deletes nothing (`publish.py:240`). Applies once publishing is on. | `p9` | Purge procedure: cron on, `NOW_PUBLISH_EVERY_MIN=0` for one cycle, check `published` and that `skipped` has no publish entry |
| M6 | Deleting stops the growth but does not shrink the database. Neon counts dead rows; only `VACUUM FULL` returns the space ([docs](https://neon.com/docs/introduction/reduce-storage)). | Bench: 248 MB before, 251 MB after deleting 17,144 stories, 242 MB after `VACUUM` | Expect a flat curve. `VACUUM FULL` locks the table: with the cron paused. Task 33 estimates about 830 MB in steady state, so the slimming is still needed |
| M7 | A section feed (`outlet: x`) removed from the registry but not purged loses its `outlet` in the next cycle (`worker.py`, `_db_only_sources`; `ingest.py:292`) and counts as a separate outlet. Stories are kept longer (safe), but "distinct sources" is inflated. | `p11` | Carry `outlet` in `_db_only_sources` |
| M8 | A story with no `last_published_at` is never deleted. No code path creates one. | `p12` | Accept |
| M9 | The purge script prints zeros for an unknown or misspelled id, without saying so, and checks "still in the registry" against the local checkout, which may be old. | Reading | Name the unknown ids; `git pull` first |

## Checked and found correct

- **Bench:** 50,000 stories, 65,000 articles with vectors, 65,000 raw items. Nine batches of 0.2 to 0.3 s each deleted exactly the 17,144 expired stories; no story of two or three outlets was lost and no article was orphaned. Local times, without the network to Neon.
- **The site's lists:** the widest is 7 days and the shortest keep time 8, so retention never deletes a listed story, even with the one-hour API cache. A publish after a prune wrote and deleted nothing (`p9`).
- **Links:** a shared link to an expired story gives 404. In D1, story pages already go when no list names them (at most 7 days), so retention adds nothing there.
- **Order in the cycle:** clustering runs before retention, so a late article joins an 8 to 11 day old story before it is judged. Publish runs last, on other connections.
- **Transactions:** tombstones, articles, summary and story of a chunk are committed together; a cancelled job leaves no half-deleted story.
- **Starvation (OPUS-1) and returning articles (OPUS-2):** both fixes hold.
- **Switching off:** only `off`, `report` and `delete` are accepted; unset or empty means `report`. The logs show the variable empty today.
- **Tests:** `test_retention.py`, `test_purge.py`, `test_publish.py` and `test_worker_e2e.py`: 65 passed.

If Task 33 lowers the first keep time to 4 days, two things here change: retention would delete stories the 7-day list still shows, and the guard in `parse_rules` has to go. That needs its own review.

## Not verified

- The real number of expired stories, and how they split by outlets (I1 is an estimate).
- Javier's actual history window, and that a snapshot can be made and restored in his project. The limits above are from Neon's documentation.
- Speed, transfer and size of the deletion on Neon itself.
- The publish stage against a real D1: only the fake one of the tests.
- Whether `NOW_PRUNE` or `NOW_RETENTION` exist as variables: the sandbox may not list them; the logs show both empty.
- Mutation testing was not repeated, and the full test suite was not run.

## Reproduction

Save as `backend/tests/test_zz_probe.py` and run it against a local database whose name ends in `_test` (it is truncated): `NOW_TEST_DATABASE_URL=postgresql+psycopg://now:now@localhost:5432/now_test pytest tests/test_zz_probe.py -k test_p`. Each probe asserts the behaviour **as it is today**, so it passes now and should fail once fixed. Not added to the suite on purpose.

<details><summary>Probes (14, all passing on 99a2b9f)</summary>

```python
"""throwaway probes: each asserts the behaviour AS IT IS"""
from dataclasses import replace
from datetime import timedelta
import numpy as np, pytest
from sqlalchemy import func, select, update, event
from sqlalchemy.orm import Session
import now.retention as R, now.purge as P
from now.ingest import ensure_source, ingest_sources
from now.models import *
from now.cluster import embed_pending
from now.retention import parse_rules, prune, DEFAULT_RULES
from now.purge import purge_sources
from now.worker import run_cycle
from tests.helpers import make_source, FIXTURE_NOW
from tests.test_retention import story, alive, NOW, run
from tests.test_worker_e2e import settings_for, three_sources, Web, FakeProvider, concept_embedder, frozen_app_clock
from tests.test_publish import FakeD1, publish, _world, NOW as PNOW
from tests.test_api import seed_story

def n(s, m): s.expire_all(); return s.scalar(select(func.count()).select_from(m))

def test_p1_purge_lowers_keep(session):
    sid = story(session, "wide", 3, 20)
    run(session); assert alive(session, sid)
    purge_sources(session, ["src-1", "src-2"], apply=True)
    run(session); session.expire_all()
    assert not alive(session, sid)

def test_p2_purge_race(session, engine, monkeypatch):
    sid = story(session, "wide", 2, 40)
    real = P.delete; fired = []
    def hook(m):
        if not fired:
            fired.append(1)
            with Session(engine) as w:
                w.add(Article(source_id="src-0", canonical_url="https://z.example/new", title="new", extract="", published_at=NOW-timedelta(hours=1), story_id=sid))
                w.execute(update(Story).where(Story.id==sid).values(last_published_at=NOW-timedelta(hours=1), article_count=3)); w.commit()
        return real(m)
    monkeypatch.setattr(P, "delete", hook)
    purge_sources(session, ["src-1"], apply=True)
    session.expire_all(); st = session.get(Story, sid)
    print("count", st.article_count, "last", st.last_published_at)
    assert st.article_count == 1 and st.last_published_at < NOW-timedelta(days=39)
    r = run(session); session.expire_all()
    assert not alive(session, sid) and r.articles == 2 and n(session, Article) == 0

def test_p3_prune_toctou(session, engine, monkeypatch):
    sid = story(session, "one", 1, 9); ensure_source(session, make_source("late","https://l.example/r")); session.commit()
    real = R._expired_stories
    def hook(*a):
        ids = real(*a)
        with Session(engine) as w:
            w.add(Article(source_id="late", canonical_url="https://z.example/l", title="l", extract="", published_at=NOW-timedelta(days=7), story_id=sid))
            w.execute(update(Story).where(Story.id==sid).values(last_published_at=NOW-timedelta(days=7))); w.commit()
        return ids
    monkeypatch.setattr(R, "_expired_stories", hook)
    run(session); session.expire_all()
    assert not alive(session, sid) and n(session, Article) == 0

def seed_old(session, k=3):
    ensure_source(session, three_sources()[0])
    for i in range(k):
        st = Story(article_count=1, last_published_at=FIXTURE_NOW-timedelta(days=20+i)); session.add(st); session.flush()
        session.add(Article(source_id="a", canonical_url=f"https://old.example/{i}", title="old", extract="", published_at=FIXTURE_NOW-timedelta(days=20), story_id=st.id, embedding=np.ones(384)))
    session.commit()

def test_p4_failure_midway_reports_nothing(tmp_path, engine, session, monkeypatch):
    seed_old(session); monkeypatch.setattr(R, "CHUNK", 1)
    real = R._remember; c = []
    def boom(*a):
        c.append(1)
        if len(c) == 3: raise RuntimeError("x")
        return real(*a)
    monkeypatch.setattr(R, "_remember", boom)
    rep = run_cycle(replace(settings_for(tmp_path, three_sources()), prune_mode="delete"), Web().client(), FakeProvider())
    print(rep.retention, rep.errors)
    assert rep.retention == {} and n(session, Story) == 2  # 1 old + 1 new: 2 deleted, unreported

def test_p5_report_saturates(session, monkeypatch):
    monkeypatch.setattr(R, "PRUNE_BATCH", 2)
    for k in range(7): story(session, f"s{k}", 1, 20+k)
    assert run(session, delete_rows=False).stories == 2

def test_p6_one_rule(session):
    sid = story(session, "wide", 6, 9)
    prune(session, NOW, parse_rules("1:8"), delete_rows=True); session.expire_all()
    assert not alive(session, sid)

def test_p7_pending_second_outlet(session):
    sid = story(session, "a", 1, 9)
    ensure_source(session, make_source("late","https://l.example/r"))
    session.add(Article(source_id="late", canonical_url="https://z.example/p", title="p", extract="", published_at=NOW-timedelta(days=8, hours=12))); session.commit()
    prune(session, NOW, DEFAULT_RULES, delete_rows=True, delete_loose=False); session.expire_all()
    assert not alive(session, sid) and n(session, Article) == 1

def test_p8_null_embedding_reembedded(session):
    story(session, "x", 2, 5)
    assert embed_pending(session) == 2

def test_p9_d1_after_purge_and_prune(engine, session):
    _, reg = _world(engine, session); f = FakeD1(); publish(engine, reg, f.d1(), PNOW)
    old = dict(f.rows)
    prune(session, PNOW, DEFAULT_RULES, delete_rows=True)
    r = publish(engine, reg, f.d1(), PNOW+timedelta(minutes=90)); print("after prune", r)
    assert r.written == 0 and r.deleted == 0
    purge_sources(session, ["cl-a"], apply=True)
    assert any('"cl-a"' in v[0] and k.startswith("story:") for k, v in f.rows.items())
    r = publish(engine, reg, f.d1(), PNOW+timedelta(minutes=90), stop=lambda: True); assert r.partial
    assert any('"cl-a"' in v[0] and k.startswith("story:") for k, v in f.rows.items())
    r = publish(engine, reg, f.d1(), PNOW+timedelta(minutes=90)); print("after purge", r)
    assert not any('"cl-a"' in v[0] and k.startswith("story:") for k, v in f.rows.items())

def test_p10_outage_still_deletes(tmp_path, engine, session):
    seed_old(session)
    rep = run_cycle(replace(settings_for(tmp_path, three_sources()), prune_mode="delete"), Web(down={"a.example","b.example","c.example"}).client(), FakeProvider())
    print(rep.errors, rep.retention)
    assert "all feeds failed" in rep.errors and rep.retention["stories"] == 3 and n(session, Story) == 0

def test_p11_removed_section_loses_outlet(tmp_path, engine, session):
    ensure_source(session, make_source("a","https://a.example/rss.xml")); ensure_source(session, make_source("a-sport","https://b.example/rss.xml", outlet="a")); session.commit()
    run_cycle(settings_for(tmp_path, [make_source("a","https://a.example/rss.xml")]), Web().client(), FakeProvider())
    session.expire_all(); assert session.get(Source, "a-sport").outlet is None

def test_p12_null_last(session):
    session.add(Story(article_count=0)); session.commit(); run(session); assert n(session, Story) == 1

def test_p13_future_clock(session):
    ids=[story(session, f"f{k}", 5, 1) for k in range(3)]
    prune(session, NOW+timedelta(days=365), DEFAULT_RULES, delete_rows=True); assert n(session, Story)==0 and n(session, Article)==0

def test_p14_lock_lost_mid_retention(tmp_path, engine, session, monkeypatch):
    import now.worker as W
    seed_old(session); monkeypatch.setattr(R, "CHUNK", 1)
    lost=[]; real=R._remember; rl=W._lock_held
    monkeypatch.setattr(W, "_lock_held", lambda c: False if lost else rl(c))
    def rem(*a): lost.append(1); return real(*a)
    monkeypatch.setattr(R, "_remember", rem)
    rep = run_cycle(replace(settings_for(tmp_path, three_sources()), prune_mode="delete"), Web().client(), FakeProvider())
    print(rep.errors, rep.retention); assert rep.retention["stories"]==3 and n(session, Story)==1
```

</details>
