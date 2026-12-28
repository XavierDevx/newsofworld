# Task 44: a plain reader plus a context mode (architecture and plan)

Javier, 2026-12-28 (literal):

> "Lo que podríamos hacer es usar fuentes RSS en calidad de lector completo con las fuentes que ya tenemos en otras categorías y dejar un modo de noticias en contexto globales para comprender bien como llegamos, piensa en el caso Angloamerican. Orquesta para crear un plan con Opus, ejecuta con Sonnet y prueba con Haiku. Averigua si el diseño relacional es el correcto o replanteemos la arquitectura."

And, the same day, the problem to solve:

> "Claro, pero el problema es como traigo información del pasado para comprender de mejor forma los hechos actuales sin tener que sobrepoblar de noticias."

Categories he named: "Chile, mundial, tecnología, salud, deporte, cine y tv, videojuegos, economía."

Status: design. Only the first slice (section 4) is written; nothing is deployed or switched on. The project stays paused (`docs/RESUMING.md`). Phases after the first slice wait for the answers in section 5.

**How far the outside facts were checked:** every fact about the Anglo American case and every licence below rests on **web search summaries read on 2026-12-28**. No page was opened: Wikidata, Wikipedia, GDELT and SNIFA are blocked from the build machine.

## 1. Architecture verdict

**The relational model is right. An always-on Postgres behind it is not.** Keep nodes, edges and evidence as typed records with enforced references. Store each finished context as one small versioned JSON file (a *dossier*) in git. Deliver it as a row in the D1 snapshot table that already exists. The plain reader needs no history, so it needs no database of articles.

### 1.1 What broke

It was not the relational design, and it was not a graph (none was ever built). It was the volume of stored news and the wide rows read from it.

| Measured or recorded | Value | Where |
|---|---|---|
| `topics` stage, before the fix | about 50,000 stories with their 384-float vectors per cycle, hundreds of MB | Task 29 |
| One `/stories` request, before the fix | 18.2 MB (synthetic bench) | Task 31 |
| One worker cycle, after the fixes | 1.38 MB | Task 32 |
| All Neon traffic, after the fixes | about 62 MB a day, 1.9 GB a month, under the 5 GB cap | Task 33 |
| Database | 408 MB when measured, then growing about 18 MB a day with retention off. Deletion has been on since 2026-12-22 and the project is paused | Task 33, `CLAUDE.md` |

So Postgres on Neon could **probably** run again within the free tier: that is a projection (about 2.6 GB a month with publishing, computed in Task 35), never shown over a full month. The reason to leave it is that the new product no longer needs what filled it: every article from 138 feeds, embedded and kept for weeks.

### 1.2 Size of the graph

Estimate, not measured: one dossier a day has about 8 events, 6 relations and 15 links, in about 8 KB of JSON. A year is roughly 3,000 events, 2,200 relations and **3 MB**. All of it fits in memory. The longest path is five steps and always inside one dossier.

### 1.3 Options

| Option | For | Against | Verdict |
|---|---|---|---|
| Postgres, node/edge tables, recursive CTEs | known stack, tests exist, foreign keys, vectors | an always-on service and a quota for 3 MB; recursion solves a depth we do not have | right model, wrong host for now |
| Graph database (Neo4j or similar) | long, open-ended traversals | none are needed; another service, another free tier, a new query language | no |
| **JSON files in git** | history, review in a pull request, $0, works offline; nothing to exhaust | no ad-hoc queries, one writer at a time, references must be checked by our code | **source of truth for dossiers** |
| SQLite / D1 | free, already wired (`publish.py`, `cloudflare/worker.js`) | the only real publish attempt failed (`PublishError`, cause not confirmed); no pgvector | **delivery only**: ready-made bodies by key |
| No database for the reader | a feed already is a list of recent items | items that leave the feed are gone; browsers normally cannot fetch other sites' feeds, so one job must do it | **yes**, with D1 holding only the latest snapshot |

Reader size, estimated: 138 feeds × 20 items × about 500 bytes = 1.4 MB per refresh, in about 9 rows. Snapshots of third-party headlines go to D1, never to git (the rule already stated in `publish.py`).

**The cost to the portfolio:** the repository was meant to show data engineering on Postgres. Under this verdict that code stays, tested in CI, but stops being the live path. If showing it live matters more than simplicity, the answer changes (question 3).

**What would change my mind:** search across months of news; several people writing at once; personal data kept on a server; similarity search over events; or more than about 10,000 dossiers. In the first four cases, load the same records into Postgres: the model maps one to one.

### 1.4 What the Anglo American case shows

| Date | Event | Could an allowed source supply it? |
|---|---|---|
| 2015-05-05 | The regulator (SMA) fines Anglo American Sur 7,361 UTA in total for several breaches, some over acid drainage, and orders the temporary, total closure of the Donoso waste dump | SMA records (SNIFA). Not the GDELT article search, which starts in 2017 |
| 2023-04-17 | Ministers approve the Los Bronces Integrado expansion, reversing a rejection | GDELT, probably; the permit agency's site |
| 2024-12-20 | SMA files four charges for alleged breaches of the mine's permit | SNIFA; GDELT, probably |
| 2026-06-24 | Codelco and Anglo American close the Andina-Los Bronces joint plan | GDELT, probably; company statements |
| 2026-11-25 | First discharge into the San Francisco stream | current press |
| 2026-12-17 | SMA files three charges, one of the gravest class | current press, SNIFA |
| 2026-12-19 | Environmental court authorises a 10-day stoppage | current press |
| 2026-12-22 and 23 | State (CDE) sues and files a criminal complaint; mining regulator orders a temporary closure; the global CEO arrives to testify as *imputado* (a procedural status, not a charge) | current press |

- **Wikidata and Wikipedia would not build this chain.** Wikipedia has an article on the mine; no article on the contamination was found. They can supply owner and location.
- **The two decisive antecedents, 2015 and 2024, are Chilean regulator records.** SNIFA is the best source. Its reuse terms were not found, and whether it has an API was not checked.
- **Today's press already tells the past.** El Mostrador (22 December) and BioBioChile (23 December) published the history of the case. The best way back is often a current article's background paragraphs. Our pipeline keeps only up to 300 characters, all 138 sources are `link_only`, and neither outlet is in the registry. A person can read them; the pipeline may not (question 4).
- **The trap:** the 2015 case concerns drainage from a waste dump. The 2026 discharges are attributed to a failure at the leaching or cathode plant. BioBioChile's report, as summarised, treats them as distinct problems. A model would happily write "cause". The honest label is "precedent".
- **Dead ends count too.** The 2023 permit and the 2026 joint plan match on company and mine, but they do not explain the contamination. A selector must reject them.

### 1.5 Problems in the decisions so far

1. **"Global" cannot mean the world category.** The example is Chilean, with foreign owners. Context mode should be a mode any story can enter, chosen by importance, not a ninth category.
2. **"Full reader" conflicts with the registry.** All 138 sources are `link_only`, so nothing may be shown in full today. What can be built now is a complete RSS reader: title, short extract, link (question 1).
3. **An event line is a new claim.** Choosing among stored articles kept the AI from inventing. Writing "date plus one line" brings the risk back. Every line needs evidence, and its date must come from that evidence.
4. **One relation per row is not enough.** The 2024 case matters to the charges of 17 December (having used a compliance programme, the company cannot use another), not to the event next to it. Relations are edges between any two events.
5. **Keep the rejected candidates too,** as a line and a reason. Without them the selection cannot be evaluated.
6. **Five slots fill up with this month.** Here three of five are from the last five weeks. The events of the current affair go in "what happened", which has its own cap, and the chain should prefer older events.
7. **GDELT and Wikidata are unproven for this use.** Measure them against hand-made dossiers before building connectors.
8. **Legal weight.** Dossiers describe accusations. Each event says whether it is an official act, an allegation or a report, and what is only alleged is worded so. Private people are not named. People who act in an office (the company's chief executive, its managers) are referred to by role, not by name: that is deliberate.

Terms, corrected: GDELT's site, as quoted in search results, allows any use with a citation and link. Its blog says the article search covers 2017 onwards, while third parties say three months (Task 26 assumed three): test it. Wikipedia: facts and links only, no prose, which avoids the share-alike conflict. Guardian and NYT stay out (Task 26).

## 2. Existing code: kept, discarded, new

| | What | Note |
|---|---|---|
| Keep | `netguard.py`, `urls.py`, `opml.py`, feed fetching and parsing in `ingest.py` | the reader's core; the database writes must be separated from the fetching |
| Keep | `registry.py`, `sources.yaml` | gains a `categories` field: today no source has one |
| Keep | `llm.py` (adapter) | the selection step in phase 3 |
| Keep | the D1 client in `publish.py`, `cloudflare/worker.js`, the front end | fewer keys; new pages follow `DESIGN.md` first |
| Park (stays in the repo, tested in CI, not run) | `models.py`, `cluster.py`, `topics.py`, `trend.py`, `enrich.py`, `retention.py`, `purge.py`, migrations | Neon data untouched until Javier decides |
| Discard as plans | Task 43 (related stories by similarity), Task 33's edge table in Neon, `task-35-t8` as written | Task 43's own check found similarity scores "same kind of event" above "same affair" |
| New | `now/context.py`, dossier files, later a stateless reader job | |

A plain reader loses the grouping of stories, the "distinct sources" count and the trend order. No counts are shown there, so the invariant is not broken.

## 3. Phases

| Phase | Work | Accepted when |
|---|---|---|
| **1. Dossier format** (section 4) | schema, checks, text output, the Anglo American dossier | tests pass offline; Javier reads the output and says whether it explains the case |
| **2. Gold set and source test** | 4 more dossiers by hand (Cuba as he asked, plus three he picks); a script records what GDELT, Wikidata, Wikipedia and SNIFA return for each, run where they are reachable | a table of antecedents found per source; terms read on the official pages; every link opened by a person |
| **3. Assisted selection** | retrieval with the sources that passed; the LLM picks from candidates by id and cannot add any | on the 5 cases: no event outside the candidates, no wrong "cause" label, at least 3 supported antecedents in 3 of 5. Otherwise dossiers stay hand-researched |
| **4. Reader** | `categories` in the registry; a job that fetches feeds and writes one snapshot per category; front end | no Neon access; all 8 categories filled; a dead feed does not break the rest; measured size and D1 writes per refresh |
| **5. Context pages** | dossiers published to D1 and shown on a page, with "end of the road" | a draft with unopened links is refused; accessibility tests pass; publishing twice writes nothing |
| **6. Close the old path** | retire Fly, the Neon worker and their secrets | Javier's explicit yes for each; private backup first if he wants the data |

Phase 4 does not depend on 2 or 3 and can go first. Phases 4 to 6 touch the registry, data policy or the public API, so each needs its own document and an independent review. Until phase 3 passes, a dossier is made the way the Cuba sample was: an assistant researches when asked, a person checks, a pull request records it.

### 3.1 Source test (phase 2, first half): how to run it

`now/context_probe.py` runs where the sources are reachable (not on the build machine). No database, no key, no new dependency.

```sh
cd backend
.venv/bin/python -m now.context_probe tests/fixtures/context/los-bronces-2026.case.json --out ~/probe
# one source only: --source gdelt | wikidata | wikipedia | snifa (repeatable)
```

A case file has an id, search terms in `es` and `en`, a date range and, optionally, a dossier whose chain gives the expected antecedents. Each source writes `<case>-<source>.json` and `.md`: candidates (date, title, URL), a status per expected event, and errors. The reports hold third-party headlines: **do not commit them**.

Expected events are the dossier's chain (reported as older or recent: older means more than 12 months before the end of the range) plus its dated rejected events, listed apart as retrieval checks.

| Status | Meaning |
|---|---|
| `link` | a candidate is one of the event's evidence links. The link may be a later article that recalls the event |
| `dated_nearby` | candidates are dated from the event to 3 days after it: a person must read them; this is **not** a find. The total is shown; at most 10 links are listed |
| `missing` | neither, the source covers the date and every request that could have held it worked (GDELT, Wikidata) |
| `out_of_coverage` | GDELT: the event is before 2017, outside the case range, or older than 3 months when the archive is not searchable |
| `undated` | Wikidata: nothing matched, but some items or significant events have no date and could be it |
| `no_shared_link` | Wikipedia: no cited link is one of the evidence links, among the pages and links read |
| `unknown` | neither, and the search was incomplete for this event |
| `not_checked` | SNIFA |

- **GDELT:** first a control query (`Chile`, April to June 2017); if it comes back empty, "archive not searchable" is recorded and only the last 92 days are asked. Then one request per calendar quarter and source language (spanish, english) from 2017-01-01, newest first: 81 requests for Los Bronces, 5.5 s apart, about 8 minutes without retries. Both use the English terms. Completeness is judged per event, from the quarters that cover its date to 3 days after. Its date is the day it saw the article, not the day of the event. The report carries the citation and link to <https://www.gdeltproject.org/>.
- **Wikipedia:** pages found and the links they cite. No event dates, so it can only match by link. A search or link list that goes on past the limit is listed as cut.
- **Wikidata:** items found by name, their own dates and their "significant event" statements; deprecated statements are skipped. A continued search counts as incomplete.
- **SNIFA:** one request for the home page: whether it answered, the status and content type, the host of a redirect, or whether DNS, TLS or the network failed. Its interface and reuse terms are unknown.
- **Failures:** network errors, 429, 5xx, a busy MediaWiki search and MediaWiki `maxlag` (`maxlag=5` is sent) are tried 3 times, waiting `Retry-After` (at least 5 s); without it, 30 s then 90 s after a 429, and 60 s (GDELT) or 5 s after the rest. A wait above 300 s is not made. A 403 or 407 from an HTTPS proxy is not retried. Four such requests in a row and the source is given up. Other errors are recorded and the source goes on. Empty bodies are listed apart. A bad record is skipped and counted.
- `--out` inside the repository is refused.
- Behind an HTTPS proxy the local DNS check is skipped for the five hosts above only, over https: the proxy resolves them. Every other URL, and every other user of `netguard`, is checked as before.

**Accepted limits:**

- `missing` from GDELT means "not in what the query returned": each request is capped at 250 and sorted by relevance, the terms are fixed, and machine translation may spell them differently. A quarter that hits the cap makes its events `unknown`.
- The control query shows that one old quarter answers, not that the whole archive does.
- `dated_nearby` cannot tell whether an article is about the event.
- Matching by link misses the same story under another address.
- A Wikidata event recorded under an item the terms do not find, or a Wikipedia article they do not find, is not seen.
- Wikipedia's `no_shared_link` holds only for what was read; see the list of cut searches.
- A SNIFA answer says nothing about what SNIFA holds.

**First real run (2026-12-28, from a cloud machine behind a shared-address proxy), Los Bronces:**

| Source | What it returned | Expected events (5 chain, 2 rejected) |
|---|---|---|
| Wikidata | 6 items for the mine and namesakes, none with a date | all `undated`, 0 matches |
| Wikipedia, en only | 467 candidates (pages and cited links), both searches cut at 10 | all `no_shared_link` |
| Wikipedia, es | not asked: the host is not allowed on this machine | not measured |
| SNIFA | home page answered 200, `text/html` | `not_checked` |
| GDELT | nothing: 429 and connection errors, given up after 4 requests, twice | 2015 `out_of_coverage`, the rest `unknown` |

No source matched an expected event, and **GDELT is still untested**: run it again from an address that is not shared. A Wikipedia search also failed at times with 429 or "search too busy" before a clean run.

**Not verified:** GDELT's response shape, date behaviour and `sourcelang:` values (only its 429 text was seen); `extlinks` continuation; es.wikipedia; anything inside SNIFA.

**Read with the Wikipedia result (2026-12-28).** "No shared link" does not mean no coverage. Spanish Wikipedia has an article on the case ("Contaminación del río Mapocho de 2026") and one on the mine ("Mina Los Bronces"); their reference lists include SMA releases on the four charges of 2024 and the charges of 2026, SNIFA case pages and environmental court rulings, under other URLs than the dossier's. The article text was not read (the API rate-limited this shared address), so whether it narrates those antecedents, or the 2015 fine, is unknown. Exact link matching understates this source.

**Run from a home connection (2026-12-28).** Both Spanish Wikipedia articles were read. They give the December 2024 charges with their exact day (20 December) and the 2026 events, and they name earlier events the dossier does not have (the 2007 environmental approval, a September 2025 report by the water authority). Neither mentions the 2015 fine. GDELT answered 429 again, so it is still not evaluated. Wikidata failed with `maxlag` errors: open defect, the probe should not send `maxlag` there. SNIFA is reachable; its interface and terms are unknown.

## 4. First slice (Sonnet implements, Haiku verifies)

**Goal:** prove that the format can hold the Anglo American case honestly, and give Javier something to read. No network, no database, no LLM, no new dependency, no change to existing modules.

**Files (all new):**

- `backend/now/context.py`
- `backend/tests/fixtures/context/los-bronces-2026.json`
- `backend/tests/test_context.py`

### 4.1 Interface

Pydantic models, `extra="forbid"` (so nobody can add an article-text field), frozen:

```python
class Text:      en: str; es: str                      # our own words, 1..240 characters each
class Evidence:  id: str; url: str; publisher: str
                 checked: Literal["search_summary", "opened"]
class Event:     id: str; date: str; line: Text        # date: YYYY, YYYY-MM or YYYY-MM-DD
                 status: Literal["official_act", "reported", "alleged"]
                 actors: list[str]; places: list[str]
                 evidence: list[str]                   # 1..3 evidence ids
class Relation:  source: str; target: str              # event ids, earlier to later
                 kind: Literal["cause", "precedent", "reaction", "escalation"]
                 basis: Literal["inferred", "stated"]; line: Text
                 evidence: list[str]                   # required when basis is "stated"
class Position:  actor: Text; local: bool; line: Text; evidence: list[str]   # 1..3
class Rejected:  event: str; reason: Text
class Dossier:   id: str; title: Text; as_of: date
                 evidence: list[Evidence]; events: list[Event]
                 now: list[str]                        # 1..4 event ids: what happened
                 chain: list[str]                      # 0..5 event ids: how we got here
                 relations: list[Relation]; positions: list[Position]
                 unconfirmed: list[Text]; rejected: list[Rejected]

def load_dossier(path: Path) -> Dossier
def is_draft(d: Dossier) -> bool                       # any evidence not "opened"
def render_markdown(d: Dossier, lang: Literal["en", "es"]) -> str
def main(argv: list[str] | None = None) -> int         # python -m now.context FILE --lang es
```

`kind` is the list in the approved design (G16). Do not add kinds.

**Checks when loading** (each raises `ValueError` naming the offending id):

1. Ids are unique per type; every reference exists; no evidence is unused. An event, relation or position cites an evidence id once, and no two ids carry the same link (compared as canonical URLs).
2. Each event is in exactly one of `now`, `chain`, `rejected`.
3. Every chain event ends before the earliest `now` event starts (`2024-12` runs from the 1st to the 31st). `now` and `chain` are in date order. No event starts after `as_of`.
4. A relation goes strictly forward in time (by start date), joins only `now` or `chain` events, and is unique per pair.
5. Every chain event reaches a `now` event by following relations.
6. A chain of fewer than 3 requires at least one `unconfirmed` entry, so a gap is always stated.
7. URLs are `https`, with a named host (no IP address, numeric or dot-only host) and no spaces, brackets, parentheses, braces, `|`, backslashes or user info. Every other string (ids, actors and publishers too) is stripped before its length is checked, and has no control or invisible format characters, none of ``<>[]|\`*_``, and no `://` or `www.`. Dates are real calendar dates; `as_of` is `YYYY-MM-DD`.

**Output order:** title and `as_of`; a draft notice if `is_draft`; what happened; how we got here (table: date, event with status, relation to what followed with "inferred", "stated by the source" or "stated, per a search summary", links), then the plain line "End of the road"; positions, local first; what is unconfirmed, under a line saying that no linked source supports these notes. A stated relation is "stated by the source" only if at least one of its links is `opened`. Chain events are numbered and current events lettered, so each relation points at its target; a relation between two current events prints under its source. Rejected candidates are not shown. Headings and labels exist in both languages. With an empty chain it says that no supported antecedent was found. Labels for links are the publishers' names, never headlines.

### 4.2 Fixture data

Revised on 2026-12-28 with what was read that day on the pages of E20, E21 and E22. Use only what is here. Do not search, and do not add facts, figures or links. Write the lines in our own words in English and Spanish. Fill `actors` and `places` only with names that appear in the event's row. `as_of` is 2026-12-28. Evidence is `"search_summary"` (not opened) except E20, E21 and E22, whose pages were opened on 2026-12-28. E23 did not load; the format has no value of its own for that, so it is `"search_summary"` too. Wikipedia is never evidence. The dossier id is `los-bronces-2026` and its title "Los Bronces: discharges into the San Francisco stream".

| Event | Date | Status | List | Evidence |
|---|---|---|---|---|
| `rca-approval-2007`: CONAMA approves the Desarrollo Los Bronces project (RCA 3159/2007) | 2007-11-26 | official_act | chain | E21, E23 |
| `sma-sanction-2015`: SMA fines Anglo American Sur a total of 7,361 UTA for several breaches, some over acid drainage, and orders the temporary, total closure of the Donoso waste dump | 2015-05-05 | official_act | chain | E1, E2 |
| `permit-2023`: ministers approve Los Bronces Integrado, reversing the earlier rejection | 2023-04-17 | official_act | rejected: it concerns the mine's expansion; no source found links it to the discharges | E3 |
| `sma-charges-2024`: SMA files four charges, among them alleged failures to give a definitive solution to the acid drainage of the Donoso waste dump and to set up a system to return the captured acid water | 2024-12-20 | official_act | chain | E21, E20, E4 |
| `joint-plan-2026`: Codelco and Anglo American close the agreement for a joint Andina-Los Bronces mine plan | 2026-06-24 | reported | rejected: it is about ownership and production; no source found links it to the discharges | E5 |
| `dga-finding-2025`: a DGA inspection, after a complaint, found high copper, manganese and arsenic in part of the Mapocho and tributaries; its report suggests they could come from Anglo American's Pérez Caldera tailings dam, as Interferencia reported on 2025-11-07; the company said it had recorded no operational incident that could have affected quality | 2025-06-02 | reported | chain | E22 |
| `first-discharge-2026`: an acid solution from Los Bronces reaches the San Francisco stream, which feeds the Mapocho, after a failure at the mine | 2026-11-25 | reported | chain | E6, E7 |
| `sma-charges-2026`: SMA files three charges for the discharges and for allegedly reporting them late and incompletely | 2026-12-17 | official_act | now | E8, E9 |
| `stoppage-2026`: at the SMA's request, the environmental court authorises stopping the mine for 10 days | 2026-12-19 | official_act | now | E10, E11 |
| `cde-lawsuit-2026`: the State Defence Council sues for environmental damage and files a criminal complaint against managers | 2026-12-22 | official_act | now | E6, E12 |
| `closure-2026`: the mining regulator (Sernageomin) orders a temporary closure until its safety demands are met | 2026-12-23 | official_act | now | E13 |
| `ceo-questioned-2026`: the company's global chief executive arrives to testify as *imputado* (under investigation), a procedural status that implies no charge or finding | 2026-12-23 | reported | rejected: a procedural step with no charge or finding; what happened holds at most four events | E14 |

| Relation | Kind | Basis | What the line says |
|---|---|---|---|
| `rca-approval-2007` → `sma-charges-2024` | precedent | stated, E21 | the third charge alleges that extra infiltration measures this approval required at the Las Tórtolas tailings dam were not implemented |
| `sma-sanction-2015` → `sma-charges-2024` | precedent | inferred, E21 and E15 | both concern acid drainage: the first 2024 charge is about the Donoso waste dump. The release does not mention the 2015 fine |
| `dga-finding-2025` → `first-discharge-2026` | precedent | inferred | an earlier warning about the same river, concerning a different facility; nothing read connects it with the discharges |
| `sma-charges-2024` → `sma-charges-2026` | precedent | stated, E16 | the company already used a compliance programme in the earlier case, so it cannot use one now |
| `first-discharge-2026` → `sma-charges-2026` | cause | stated, E8 | the discharges are the subject of the charges |
| `sma-charges-2026` → `stoppage-2026` | escalation | inferred | two days after the charges, the regulator obtained a stoppage |
| `first-discharge-2026` → `cde-lawsuit-2026` | cause | stated, E6 | the discharges that began that day are the subject of the lawsuit |
| `stoppage-2026` → `closure-2026` | escalation | inferred | a second authority added its own temporary closure |

| Position | Local | Evidence |
|---|---|---|
| Chilean government (es: Gobierno de Chile): declared a health alert after the 19 December discharge and said there was no imminent risk of water rationing | yes | E17 |
| Greenpeace Chile: asked for the harshest sanctions to be considered, including revoking the permit | yes | E18 |
| Anglo American: asks the court to reject the precautionary measures and denies intent or fault | no | E19 |

**Unconfirmed:** (1) the 2015 case is about drainage from a waste dump; no source read shows that it caused the 2026 discharges; (2) whether the 2025 DGA finding, about another facility, has any connection with the 2026 discharges; (3) the exact day of the 2007 approval: the page cited for it did not load; (4) the total volume discharged: published figures differ and cover different episodes; (5) whether the second discharge was on 27 or 29 November; (6) when the mine may reopen; (7) this dossier may omit later developments, including the company's own statements.

| Id | Publisher | URL |
|---|---|---|
| E1 | Diario Financiero | `https://www.df.cl/empresas/sma-multa-a-anglo-american-con-us-6-3-millones-y-minera-dice-haber` |
| E2 | SMA (Mining.com) | `https://www.mining.com/wp-content/uploads/2015/05/05-05-2015-comunicado-SMA-sanciona-a-Los-Bronces.docx` |
| E3 | Emol | `https://www.emol.com/noticias/Economia/2023/04/17/1092517/comite-ministros-aprueba-los-bronces.html` |
| E4 | Business & Human Rights Resource Centre | `https://www.business-humanrights.org/en/latest-news/chile-environmental-regulator-filed-four-charges-against-los-bronces-for-noncompliance-with-environmental-permit` |
| E5 | Codelco | `https://www.codelco.com/en/prensa/2026/anglo-american-y-codelco-completan-acuerdo-andina-los-bronces` |
| E6 | Emol | `https://www.emol.com/noticias/Nacional/2026/12/22/1220703/detalles-demanda-estatal-contra-anglo.html` |
| E7 | 24 Horas | `https://www.24horas.cl/actualidad/nacional/cronologia-de-un-desastre-ambiental` |
| E8 | CNN Chile | `https://www.cnnchile.com/pais/los-bronces-sma-formula-tres-cargos-contra-anglo-american-por-descargas-al-estero-san-francisco-que-habrian-provocado-dano-ambiental/` |
| E9 | G5 Noticias | `https://g5noticias.cl/2026/12/17/sma-formula-cargos-a-anglo-american-los-bronces-por-descargas-al-estero-san-francisco-que-habrian-causado-dano-ambiental-y-por-el-reporte-tardio-e-incompleto-de-la-contingencia/` |
| E10 | Forbes Chile | `https://forbes.cl/sostenibilidad/2026-12-19/justicia-ordena-paralizacion-de-10-dias-a-mina-los-bronces-de-anglo-american-por-contaminacion-del-rio-mapocho/` |
| E11 | El Mostrador | `https://elmostrador.cl/noticias/pais/2026/12/19/anglo-american-no-logra-frenar-derrames-al-mapocho-sma-ordena-paralizar-los-bronces-por-10-dias` |
| E12 | Chilevisión | `https://www.chilevision.cl/noticias/nacional/cde-presenta-querella-contra-gerentes-de-anglo-american-y-demanda-reparacion-ambiental-por-contaminacion-del-mapocho/` |
| E13 | La Tercera | `https://www.latercera.com/nacional/noticia/sernageomin-ordena-clausura-temporal-de-los-bronces-hasta-que-cumpla-exigencias-solicitadas/` |
| E14 | BioBioChile | `https://www.biobiochile.cl/noticias/nacional/region-metropolitana/2026/12/23/ceo-de-anglo-american-llega-a-fiscalia-oriente-para-declarar-como-imputado-por-desastre-en-los-bronces.shtml` |
| E15 | El Mostrador | `https://www.elmostrador.cl/juego-limpio/2026/12/22/los-bronces-2-902-millones-en-multas-y-un-problema-ambiental-que-persistio/` |
| E16 | Reporte Minero | `https://www.reporteminero.cl/noticia/noticias/2026/12/sma-formula-cargos-los-bronces-arriesga-13-8-millones` |
| E17 | The Clinic | `https://www.theclinic.cl/2026/12/19/gobierno-decreta-alerta-sanitaria-tras-nuevo-derrame-de-anglo-american-y-descarta-riesgo-inminente-de-racionamiento-de-agua/` |
| E18 | Reporte Minero | `https://www.reporteminero.cl/noticia/noticias/2026/12/greenpeace-revocacion-permiso-ambiental-los-bronces-anglo-american` |
| E19 | El Mostrador | `https://www.elmostrador.cl/noticias/pais/2026/12/23/anglo-american-pide-rechazar-cautelares-del-cde-y-descarta-culpa-o-dolo-por-dano-al-mapocho/` |
| E20 | SMA (SNIFA) | `https://snifa.sma.gob.cl/Sancionatorio/Ficha/3981` |
| E21 | SMA | `https://portal.sma.gob.cl/index.php/sma-formula-cuatro-cargos-en-contra-de-la-empresa-anglo-american-sur-s-a-titular-del-proyecto-minero-los-bronces-por-incumplimientos-a-sus-permisos-ambientales/` |
| E22 | Interferencia | `https://interferencia.cl/articulos/informe-de-la-dga-sugiere-que-relave-de-anglo-american-contamino-el-rio-mapocho-y-sus` |
| E23 | Tribunal Ambiental | `https://tribunalambiental.cl/sentencia-r-441-2024-desarrollo-los-bronces-sea-ruta-g-21-rca` |

### 4.3 Tests (write them first)

- The fixture loads: 4 `now`, 5 `chain`, 3 `rejected`, `is_draft` true. No relation from `sma-sanction-2015` has kind `cause`.
- One failing case per check in 4.1, by changing a copy of the fixture in memory. Include: unknown evidence id; an event with no evidence; six chain events; a backward relation; a chain event with no path to `now`; `2024-13`; an extra `body` field; an `http://` link; `stated` without evidence; a two-event chain with nothing unconfirmed.
- `2024-12` sorts and compares correctly against `2024-12-31` and `2025-01-01`.
- Output in both languages: every chain event shows at least one link and its basis label; the draft notice, all unconfirmed items and the end line appear; rejected events do not.
- Whole rendered lines, in both languages, for one current event, one chain row with a stated relation, one chain row with an inferred relation, and one position.
- Each cap (`chain` at most 5, `now` 1 to 4) is tested on a dossier that is valid apart from that length, and the test matches the length error.
- `main` returns 0 and prints; on an invalid file it returns 2 with a one-line error on stderr and no traceback.

### 4.4 Commands

```sh
cd /home/user/newsofworld/backend
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/pytest -q tests/test_context.py          # needs no Postgres
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy now
.venv/bin/python -m now.context tests/fixtures/context/los-bronces-2026.json --lang es
```

The rest of the suite needs the local test Postgres (CI has it); report it as not run if it is unavailable. Do not touch workflows, `CLAUDE.md` configuration, Neon, Fly, Cloudflare or Netlify. **Done** when these commands pass, Haiku has run them and pasted the output, and Javier has the Spanish text to read.

### 4.5 Accepted limits

- **The dossier may be out of date or one-sided.** No linked source supports a later stop of the discharges, or the company's acceptance of the stoppage, so neither is written. The output says later developments may be missing, including the company's own statements.
- **Most links have not been opened**, so the output stays a draft. Their wording rests on search summaries; the `sma-charges-2026`, 2015 and `ceo-questioned-2026` lines in particular need a person to read E1, E2, E8, E9 and E14. The E14 line says only that the chief executive arrived to testify, which is what its address supports. The day of the 2007 approval rests on no opened page.
- **Basis "stated" is checked only as far as `checked` goes:** code cannot tell whether an opened page really states the relation. A person does that.
- **Web addresses in text** are refused when they carry `://` or `www.`; a bare domain such as `example.com` passes, and some Markdown viewers may turn it into a link.
- **`kind` has no "subject of":** the two relations from the first discharge keep `cause`, and their lines say the discharges are the subject of the charges and of the lawsuit.

## 5. Questions for Javier

| # | Question | Recommendation | Blocks |
|---|---|---|---|
| 1 | "Lector completo": a complete RSS reader (title, short extract, link), or the full article inside NOW? | The first. Full text only for sources whose terms allow it, reviewed one by one | phase 4 |
| 2 | Who decides which story gets context? | You pick, at first. Any category can enter, Chile included | phase 3 automation; not 2 |
| 3 | Do you accept that Postgres stops being the live path and stays as tested code? | Yes | phases 4 and 6 |
| 4 | May the tool read an article's page once, without storing it, and send it to the AI to find its background events? | Not by default. A person or an assistant on request does it; reconsider per source after phase 2 | phase 3 |
| 5 | Finished dossiers live in this public repository. Is that acceptable, and under which licence? | Yes, under the documentation licence, with no Wikipedia prose | phase 5 |
| 6 | Must a person open every link before a dossier is published? | Yes: it covers accusations against real companies and people | phase 5 |
| 7 | Which three cases join Anglo American and Cuba in the gold set? | One each from technology, health and economy | phase 2 |

None blocks the first slice. If you reject git files (3 or 5), the format and its checks still serve: only where it is stored changes.
