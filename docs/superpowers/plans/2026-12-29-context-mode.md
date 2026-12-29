# Context Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A reader opens an event and sees how we got here (timeline with news under each fact) and what it connects to (concept graph).

**Architecture:** Dossiers are reviewed JSON files in `context/dossiers/`. A Python command validates them and writes static JSON into `frontend/public/context/`, which the React app reads. No API, no database, no LLM.

**Tech Stack:** Python 3.12, pydantic, pytest; React 19, TypeScript, Vite, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-29-now-context-design.md`. The reader mode (RSS) is a separate plan, not written yet.

## Global Constraints

- No third-party article text in the repository. Titles and links are metadata; every line is in our own words, in `en` and `es`.
- Every context claim links a real source or says it has none. Never invent an antecedent, a concept or a relation.
- At most 5 antecedents and 4 current facts.
- A period with nothing gathered is drawn as a gap, never skipped.
- A dossier is published only when a person has opened every evidence link **and** Javier has chosen the licence of dossiers. Until then `frontend/public/context/index.json` is `[]`.
- The site's CSP has `style-src 'self'`: no React `style` props and no `<style>` in SVG. Use classes and SVG attributes.
- Colours and type come from the tokens in `frontend/src/styles.css`. Colour is never the only signal.
- Do not turn on the worker, the API or any deploy (`docs/RESUMING.md`).
- Repository text is English. Commits end with the session's attribution lines.

## Review Focus

1. `/context/nope`: the host answers missing files with `index.html` and status 200. Expect "not found", not a parse error (Task 5).
2. A 360 px phone: the page never scrolls sideways; only the timeline or graph box does (Tasks 5, 6).
3. Keyboard only: every fact and concept can be reached and selected (Tasks 5, 6).
4. A date known only to the month or year: shown as such, never with an invented day (Task 5).
5. One concept id with two different names in two dossiers: the export fails and names both (Task 3).

---

### Task 1: Close the open `maxlag` finding in the source probe

The only finding left open; `CLAUDE.md` requires it before new work.

**Files:** Modify `backend/now/context_probe.py` (`_Wikidata`, two requests). Test `backend/tests/test_context_probe.py`.

- [ ] **Step 1: Write the failing test**

```python
def test_wikidata_requests_send_no_maxlag() -> None:
    p, _, seen = probe(respond)
    p.run("wikidata", load_case(CASE))
    assert seen
    assert all("maxlag" not in r.url.params for r in seen)
```

- [ ] **Step 2:** Run `cd backend && pytest -q tests/test_context_probe.py`. Expected: the new test FAILS.
- [ ] **Step 3:** Remove `"maxlag"` from both `_Wikidata` requests. Wikipedia keeps it (its existing test stays). Comment why: Wikidata's lag counts its query service and refused interactive reads.
- [ ] **Step 4:** Run the same command. Expected: PASS. Commit.

### Task 2: Format: concepts, gaps, titles, review state

**Files:** Modify `backend/now/context.py`. Move `backend/tests/fixtures/context/los-bronces-2026.json` to `context/dossiers/los-bronces-2026.json` (the `.case.json` stays) and update `FIXTURE`. Test `backend/tests/test_context.py`.

**Interfaces — produces:**
- `Evidence.title: Name | None = None`; `Evidence.checked: Literal["search_summary", "opened", "reviewed"]` (`reviewed` = a person opened it). `is_draft` is true if any is `search_summary`.
- `class Concept(_Record): id: str` (matches `Q[1-9][0-9]*`); `name: Text; why: Text; evidence: Cited; other: Text | None = None` (the other event, when it has no dossier).
- `class Gap(_Record): after: Name; before: Name; line: Text`
- `Dossier.concepts: list[Concept] = []` (at most 8), `Dossier.gaps: list[Gap] = []`
- `BROAD_CONCEPTS = frozenset({"Q298", "Q30", "Q241", "Q717", "Q159", "Q148", "Q794"})` (Chile, United States, Cuba, Venezuela, Russia, China, Iran)
- `publishable(d: Dossier) -> bool`: every evidence is `reviewed`.

- [ ] **Step 1: Write the failing tests**

```python
CONCEPT = {"id": "Q1234", "name": {"en": "n", "es": "n"}, "why": {"en": "w", "es": "w"},
           "evidence": ["E1"]}

@pytest.mark.parametrize("change, message", [
    ({"id": "copper"}, "concepts.0.id"),
    ({"id": "Q298"}, "too broad"),
    ({"evidence": ["nope"]}, "unknown evidence id"),
])
def test_a_bad_concept_is_refused(tmp_path, change, message) -> None:
    data = raw()
    data["concepts"] = [CONCEPT | change]
    with pytest.raises(ValueError, match=message):
        load_dossier(write(tmp_path, data))

def test_a_repeated_concept_is_refused(tmp_path) -> None:  # message: "duplicate concept id"
def test_a_gap_joins_neighbours_of_the_timeline(tmp_path) -> None:
    # after/before = chain[0]/chain[1] loads; chain[0]/chain[2] raises "not neighbours"
def test_an_inferred_cause_is_refused(tmp_path) -> None:
    # a relation with kind "cause", basis "inferred" raises "a cause must be stated"
def test_publishable_only_when_every_link_is_reviewed(tmp_path) -> None:
    # False as shipped; True and not is_draft once every checked == "reviewed"
```

- [ ] **Step 2:** Run `pytest -q tests/test_context.py`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement. "Neighbours" means consecutive in `chain + now`. Concept evidence counts as used in `_check_references`. `render_markdown` treats `reviewed` like `opened`.
- [ ] **Step 4:** Run `pytest -q tests/test_context.py tests/test_context_probe.py` and `mypy now`. Expected: PASS. Commit.

### Task 3: Export to static JSON

**Files:** Create `backend/now/context_export.py`, `backend/tests/test_context_export.py`, `frontend/public/context/index.json` (`[]`).

**Interfaces — produces:**
- CLI `python -m now.context_export SRC OUT [--drafts]`, function `export(src: Path, out: Path, drafts: bool = False) -> list[str]` (ids written).
- `OUT/index.json`: `[{"id", "title": {en, es}, "as_of"}]`, newest `as_of` first.
- `OUT/{id}.json`: the dossier without `rejected`, plus `draft: bool`, and on each concept `also_in: [{"id", "title"}]` (other exported dossiers sharing its `id`).
- Without `drafts`, only `publishable` dossiers are written. Files in `OUT` for dossiers no longer exported are removed.

- [ ] **Step 1: Write the failing tests** (`tmp_path` with copies of the Los Bronces dossier):

```python
def test_unreviewed_dossiers_are_not_exported(tmp_path) -> None:
    assert export(src_with(raw()), out) == []
    assert json.loads((out / "index.json").read_text()) == []

def test_drafts_flag_exports_them_marked(tmp_path) -> None:   # draft is True, no "rejected" key
def test_shared_concept_links_both_dossiers(tmp_path) -> None:  # also_in holds the other id, both ways
def test_one_concept_id_with_two_names_fails(tmp_path) -> None:  # ValueError names both dossier ids
def test_a_withdrawn_dossier_is_removed(tmp_path) -> None:
def test_an_invalid_dossier_exports_nothing(tmp_path) -> None:  # main() returns 2, OUT untouched
def test_committed_export_matches_the_dossiers(tmp_path) -> None:
    # export(context/dossiers) equals frontend/public/context, file by file
```

- [ ] **Step 2:** Run `pytest -q tests/test_context_export.py`. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement with `load_dossier`; validate all before writing any.
- [ ] **Step 4:** Run it again. Expected: PASS. Commit.

### Task 4: The Cuba dossier

Content, not code. It gives the graph a second dossier. Source material: the sample in the mock-up and Task 44; all of it comes from search summaries.

**Files:** Create `context/dossiers/cuba-strike-2026.json`.

- [ ] **Step 1:** Open each source page. If the session's network refuses, use Javier's computer or ask him; do not fill from memory.
- [ ] **Step 2:** Write the dossier: at most 5 antecedents chosen among facts a source supports, a `gaps` entry for June–November unless something is found, concepts with Wikidata ids checked on wikidata.org, the Chile positions, `unconfirmed`. Mark `opened` only what was opened; never `reviewed`. An event linked to nothing gathered goes to `other`.
- [ ] **Step 3:** Add to Los Bronces only concepts that pass the rules. Sharing none with Cuba is the expected result: do not force a link.
- [ ] **Step 4:** Run `python -m now.context ../context/dossiers/cuba-strike-2026.json --lang es`. Expected: exit 0. Commit.
- [ ] **Step 5:** Give Javier the list of links to review. Only he changes them to `reviewed`.

### Task 5: Timeline page

**Files:**
- Modify: `DESIGN.md` (first; a section for context pages: horizontal timeline, concept graph, and why they depart from the one-column rule), `frontend/src/App.tsx` (routes `context`, `context/:id`), `components/Layout.tsx` (nav link; wide layout), `i18n.tsx`, `styles.css`.
- Create: `src/context.ts`, `src/context.test.ts`, `src/pages/ContextList.tsx`, `src/pages/ContextPage.tsx`, `src/components/EventTimeline.tsx`, `tests/context.spec.ts`, `tests/context-fixtures.ts` (invented data).

**Interfaces — produces (`src/context.ts`):**
- Types `Dossier`, `ContextEvent`, `Concept`, `DossierSummary` mirroring the exported JSON.
- `loadIndex(signal): Promise<DossierSummary[]>`, `loadDossier(id, signal): Promise<Dossier | null>` (`null` when the answer is not JSON or `id` is not `[a-z0-9-]+`).
- `timeline(d: Dossier): ({kind: "event", event: ContextEvent, now: boolean} | {kind: "gap", line: Text})[]`
- `formatEventDate(date: string, lang: Lang): string`

- [ ] **Step 1: Write the failing unit tests**

```ts
it("orders chain then now and places the gap between its neighbours", ...)
it("keeps a month date without a day", () => {
  expect(formatEventDate("2015-05", "es")).toBe("mayo de 2015");
  expect(formatEventDate("2007", "en")).toBe("2007");
});
it("returns null for an HTML answer and for a bad id", ...)
```

- [ ] **Step 2:** `cd frontend && npm test`. Expected: FAIL.
- [ ] **Step 3: Write the failing Playwright tests** (route `/context/*.json` to the fixtures; `/api/**` aborted):

```ts
// the newest current fact is selected on arrival
// clicking a fact shows its line, its relation labelled "inferido" or "lo dice la fuente",
//   and under it one link per evidence: title (or publisher) and publisher, rel="noopener"
// a gap is visible with its line; a draft shows the draft notice
// Tab + Enter selects a fact
// /context/nope shows the not-found view
// at 360 px document.documentElement.scrollWidth <= 360
// axe reports no violations; the empty index says there is nothing published yet
```

- [ ] **Step 4:** Implement. Footer of the page: local positions first, then `unconfirmed` marked as without source.
- [ ] **Step 5:** `npm run typecheck && npm test && npm run e2e`. Expected: PASS. Commit.

### Task 6: Concept graph

**Files:** Create `src/components/ConceptGraph.tsx`; modify `src/context.ts`, `src/context.test.ts`, `ContextPage.tsx`, `styles.css`, `tests/context.spec.ts`.

**Interfaces:**
- Consumes: `Dossier.concepts`, `Concept.also_in`, `Concept.other`.
- Produces: `graphLayout(concepts: Concept[]): {concept: {x, y}, other: {x, y} | null}[]` in a 720×500 box, event at the centre, radial and deterministic.

- [ ] **Step 1: Failing unit test:** for 1 to 8 concepts, every box stays inside 720×500 and no two boxes overlap (concept 160×46, other 150×44).
- [ ] **Step 2: Failing e2e tests:** tabs "Cómo se llegó" / "Con qué se conecta"; selecting a concept shows `why`, its source links and the other event; `also_in` is a link to that dossier; an event without dossier says so; a dossier without concepts has no second tab; keyboard selection; 360 px; axe.
- [ ] **Step 3:** `npm test && npm run e2e`. Expected: FAIL.
- [ ] **Step 4:** Implement in SVG: solid edge to a concept, dashed edge to another event.
- [ ] **Step 5:** `npm run typecheck && npm test && npm run e2e`, then `make check`. Expected: PASS. Commit.
