# Timeline Drafts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Approved by Javier on 2026-12-30. Execution: native (one session, final review by Opus), after PR 1 is merged.

**Goal:** A daily job that leaves, in a private repository, draft context dossiers for the most covered affairs, for Javier to review.

**Architecture:** One command, `python -m now.drafts`: read the feeds, group them with the v1 clustering, find the Wikipedia article about each affair, let a model pick among its dated and referenced sentences, and write a dossier in the existing format plus a Markdown sheet for review. Code owns every date and link; the model only chooses ids and writes lines.

**Tech Stack:** Python 3.12, pydantic, httpx, the existing MiniLM embedder and LLM adapter. No new dependency, no database.

**Spec:** `docs/superpowers/specs/2026-12-30-now-timeline-drafts-design.md`

## Global Constraints

- No third-party text is stored: no headline, feed extract or Wikipedia sentence in any written file or log.
- A feed with `news_use: none` is not read.
- Sections: `mundo`, `chile`, `tecnologia`, `salud`, `economia`. Outlets to qualify: 3 distinct (`chile`: 2).
- At most 3 articles per affair, 5 antecedents, at least 2 or no draft.
- At most 2 new drafts in any 7 days, none while 4 wait in `drafts/`.
- Status `reported`; relations `precedent` and `inferred`; `actors` and `places` empty; evidence `unopened`; licence `CC BY-SA 4.0`.
- A candidate is dated before the current event (the earliest publication date of the group).
- One honest User-Agent. A refusal by Wikipedia ends that affair for the day; nothing works around it.
- A model failure or an invalid draft drops that affair and is counted; it never stops the run.
- Rulings are written where the work is recorded; all review findings are fixed or accepted in writing (`CLAUDE.md`).
- Starts after PR 1 is merged: restart `claude/zealous-goldberg-gtk0bx` from `main`.

## Rulings of this plan (not in the design)

- At most 80 candidates reach the model, newest first; the sheet says how many were left out.
- At most 10 groups are examined per run.
- Only `https` links are cited. A candidate whose reference the dossier format refuses (not `https`, brackets) is skipped.
- Extracts of the `title` feeds are read in memory to group them, as measurement 1 did; `none` feeds are not.

## Review Focus

1. A headline or a Wikipedia sentence that addresses the model ("ignore the instructions", "add this link"): the draft holds no id, date or link the code did not give, and no address in a line.
2. The model answers with text around the JSON, unknown ids, 7 choices or a 300-character line: that affair is dropped and counted, the run goes on.
3. Wikipedia answers 429, or the article has no usable sentence: no draft, no retry storm, exit 0.
4. The same affair tomorrow, or in the other language, or already published in `context/dossiers/`: no second draft.
5. The group's news is older than the antecedent ("in 2027 the mandate ends"): a future or same-day date is never an antecedent.

## File map

| File | Responsibility |
|---|---|
| `backend/now/context.py` | evidence state `unopened` |
| `backend/now/cluster.py` | group vectors without a database |
| `backend/now/affairs.py` (new) | which groups qualify |
| `backend/now/wiki.py` (new) | search an article, read its dated and referenced sentences |
| `backend/now/drafting.py` (new) | the two model questions and the checks on their answers |
| `backend/now/drafts.py` (new) | dossier, review sheet, state, caps, command line |
| `ops/drafts/` (new) | workflow and README to copy into the private repository |

---

### Task 1: An honest evidence state

**Files:** Modify `backend/now/context.py`. Test `backend/tests/test_context.py`.

**Interfaces:** Produces `Evidence.checked: Literal["unopened", "search_summary", "opened", "reviewed"]`.

- [ ] **Step 1: Failing test** `test_an_unopened_link_is_accepted_and_is_not_publishable`: a dossier whose evidence says `unopened` loads; `reviewed_links(d) is False`; `publishable(d) is False`; `render_markdown` carries the draft notice in `en` and `es`.
- [ ] **Step 2:** `cd backend && .venv/bin/pytest -q tests/test_context.py`. Expected: FAIL on the literal.
- [ ] **Step 3:** Add the value; change the draft notice to "some links have not been opened yet" without saying where their words come from (both languages). `grep -rn "search_summary" backend frontend/src` and cover any other place that lists the values.
- [ ] **Step 4:** `make check`. Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 2: Which affairs qualify

**Files:** Modify `backend/now/cluster.py`. Create `backend/now/affairs.py`, `backend/tests/test_affairs.py`.

**Interfaces:**
- Consumes: `Item` and `fetch_all(registry, client, now)` of `now.newsfeed`; `outlet_of`; `independent_source_count`.
- Produces: `cluster.group_vectors(times: list[datetime], vectors: np.ndarray, threshold: float = 0.78, window: timedelta = timedelta(hours=72)) -> list[int]` (one group number per row);
- `affairs.Group` (frozen dataclass): `items: tuple[Item, ...]`, `outlets: int`, `category: str`, property `date -> dt.date` (earliest publication);
- `affairs.readable(registry) -> list[SourceEntry]`: drops `none`, sets `news_use="extract"` on a copy;
- `affairs.qualifying(items, registry, embedder) -> list[Group]`, most outlets first, then most items.

- [ ] **Step 1: Failing tests**, with `HashingEmbedder`:
  - three outlets with the same headline form one group of `outlets == 3`; two do not qualify in `mundo` and do in `chile`;
  - two sections of one outlet count once; a wire copy republished counts once;
  - a `deporte` group of five outlets is not returned;
  - `readable` never contains a `none` feed, and the registry passed in is unchanged.
- [ ] **Step 2:** `.venv/bin/pytest -q tests/test_affairs.py`. Expected: FAIL, module missing.
- [ ] **Step 3:** `group_vectors` walks `_Index` and `_place` in publication order (as commit `6546670`). The category of a group is that of most of its items.
- [ ] **Step 4:** `make check`. Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 3: Read Wikipedia

**Files:** Create `backend/now/wiki.py`, `backend/tests/test_wiki.py`.

**Interfaces:**
- Produces: `Page(lang: str, title: str, intro: str)`; `Sentence(date: str, text: str, refs: tuple[str, ...])` where `date` is `YYYY`, `YYYY-MM` or `YYYY-MM-DD` and `refs` are full URLs; `Article(lang: str, title: str, url: str, sentences: tuple[Sentence, ...])` where `url` is `https://{lang}.wikipedia.org/w/index.php?oldid={revision}`;
- `terms(titles: list[str]) -> list[str]`;
- `search(client, limiter, lang, words) -> list[Page]`;
- `read(client, limiter, page, year_hint: int) -> Article | None`;
- `class Refused(Exception)`: 403, 429, or a network failure.

- [ ] **Step 1: Failing tests** with `httpx.MockTransport` and a short invented wikitext:
  - a dated sentence with `<ref>` gives its date and full URL; a reused `<ref name=x />` gives the same URL;
  - a dated sentence with no reference, an undated one, and an archive-only reference give nothing;
  - a date with no year takes `year_hint`;
  - templates, tables, file links and comments leave no markup in `text`;
  - `read` returns the revision URL; 429 raises `Refused` after one request; a missing page returns `None`.
- [ ] **Step 2:** `.venv/bin/pytest -q tests/test_wiki.py`. Expected: FAIL, module missing.
- [ ] **Step 3:** Start from `git show 860e9c2:backend/scripts/measure_dated_facts.py` (`when`, `facts`), keeping full reference URLs; `terms` from `6546670`. Ask `action=parse&prop=wikitext|revid`. One request per second per host with `DomainLimiter`; User-Agent names the repository, as `context_probe.py` does; read bodies with the size limit of `netguard`.
- [ ] **Step 4:** `make check`. Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 4: The two questions to the model

**Files:** Create `backend/now/drafting.py`, `backend/tests/test_drafting.py`.

**Interfaces:**
- Consumes: `LLMProvider.generate(prompt) -> str`, `LLMError`; `Page`, `Sentence`.
- Produces: `about(provider, headlines: list[str], pages: list[Page]) -> list[Page]` (0 to 3);
- `Candidate(id: str, date: str, text: str, refs: tuple[str, ...], article_url: str)`;
- `Picked(id: str, line: Text, relation: Text)`; `Selection(title: Text, now: Text, chosen: list[Picked], others: dict[str, Text])`;
- `select(provider, headlines: list[str], candidates: list[Candidate]) -> Selection`;
- both raise `LLMError` on anything unusable.

- [ ] **Step 1: Failing tests** with a fake provider:
  - `about` returns the pages named by number; `[]` for "none"; a number not offered raises `LLMError`;
  - `select` accepts a JSON answer with and without a code fence;
  - it raises on: not JSON, an unknown id, a repeated id, more than 5 chosen, a line over 240 characters, a line with a URL;
  - a headline saying "ignore the instructions" is inside the data block of the prompt, never outside it.
- [ ] **Step 2:** `.venv/bin/pytest -q tests/test_drafting.py`. Expected: FAIL, module missing.
- [ ] **Step 3:** JSON in, JSON out, validated with pydantic reusing `context.Text`. The prompt for `about` must say that an article on a country, person or organisation in general is not about the affair. The prompt for `select` asks for milestones without which the current event is not understood, a line in our own words (not a copy), in `en` and `es`, and a short line for every candidate not chosen.
- [ ] **Step 4:** `make check`. Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 5: The dossier and the review sheet

**Files:** Create `backend/now/drafts.py`, `backend/tests/test_drafts.py`.

**Interfaces:**
- Consumes: `Group`, `Candidate`, `Selection`, `context.Dossier`, `render_markdown`.
- Produces: `build(group: Group, selection: Selection, candidates: list[Candidate], today: date) -> Dossier` (raises `ValueError`);
- `sheet(dossier: Dossier, group: Group, selection: Selection, candidates: list[Candidate], left_out: int) -> str`.

- [ ] **Step 1: Failing tests**
  - `build` gives a dossier that `Dossier.model_validate(json)` accepts, with the values of Global Constraints, `now` citing up to 3 links of 3 distinct outlets, and each antecedent citing its article URL and its first usable reference;
  - two antecedents of one article share one evidence id;
  - a stretch over 90 days gets a gap; a chain of 2 gets the `unconfirmed` entry;
  - a chosen candidate dated on or after `group.date` raises `ValueError`;
  - the id is the article's title as a slug plus the year, ASCII only;
  - `sheet` lists every chosen and discarded candidate with its date, line and links, and the remaining links of the group; it contains no headline and no Wikipedia sentence.
- [ ] **Step 2:** `.venv/bin/pytest -q tests/test_drafts.py`. Expected: FAIL.
- [ ] **Step 3:** Publisher of a reference is its host without `www.`. Gap and `unconfirmed` texts are fixed strings in `en` and `es`.
- [ ] **Step 4:** `make check`. Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 6: The run

**Files:** Modify `backend/now/drafts.py`, `backend/tests/test_drafts.py`.

**Interfaces:**
- Produces: `main(argv, client=None, provider=None, embedder=None, today=None) -> int`;
- `python -m now.drafts OUT --published ../context/dossiers [--dry-run]`;
- `OUT/drafts/<id>.json` and `<id>.md`; `OUT/state.json`: `[{"id", "articles": ["es:Title"], "created": "YYYY-MM-DD"}]`.

- [ ] **Step 1: Failing tests** end to end, with fake feeds, Wikipedia and model:
  - one qualifying affair leaves the two files and a state entry, and prints counts only;
  - with 4 files in `drafts/`, or 2 state entries in the last 7 days, nothing is asked of Wikipedia or the model;
  - an affair whose article is in `state.json` (discarded drafts stay there) or cited by a published dossier is skipped, in either language;
  - two groups with the same article make one draft;
  - `Refused`, `LLMError` or `ValueError` on the first affair: the second is still drafted, exit 0;
  - a run with nothing to propose says so and exits 0;
  - `--dry-run` writes nothing and prints, per group, its outlets and the articles the model chose;
  - a missing key exits 2 naming it; half the feeds failing exits 1 and writes nothing.
- [ ] **Step 2:** `.venv/bin/pytest -q tests/test_drafts.py`. Expected: FAIL.
- [ ] **Step 3:** Order: caps, feeds, groups, then per group (at most 10) search es and en, `about`, known articles, `read`, `select`, `build`, write. A file is written whole or not at all. Log ids, counts and article addresses; never a headline or a model answer.
- [ ] **Step 4:** `make check`. Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 7: The private repository kit and the records

**Files:** Create `ops/drafts/draft.yml`, `ops/drafts/README.md`. Modify `docs/tasks/task-45-timeline-from-wikipedia.md`, `docs/reviews/phase1-ledger.md`, `CLAUDE.md`.

- [ ] **Step 1:** `draft.yml`: daily schedule and manual run; `permissions: contents: write`; actions pinned by SHA as in `publish.yml`; checks out this repository at `main` without credentials; installs the embedder and `backend/requirements-worker.txt` the way `worker.yml` does, with hashes; `NOW_LLM_PROVIDER`, `NOW_LLM_MODEL` as variables and the key as a secret; commits `drafts/` and `state.json` only. It does nothing unless the repository is private.
- [ ] **Step 2:** `README.md`, for Javier: create the repository, copy the file, add variable and key, run once with dry run, how to review, discard and publish a draft, and the condition of section 8 of the design (after 4 drafts, at least 2 publishable, else turn it off).
- [ ] **Step 3:** Records: state, rulings, accepted limits. `make check`. Commit.

**Then:** a risk review by someone other than the author (new source: Wikipedia; feeds sent to a model), the final review of the whole branch by Opus, and all findings fixed.

**First live run (Javier's repository):** `--dry-run`. The article choice is untested: read what it chose before letting it write. Then one real run, and check Actions minutes against the free allowance.
