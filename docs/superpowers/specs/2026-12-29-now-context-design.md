# NOW: current events with context (design)

Date: 2026-12-29 · Status: **approved by Javier on 2026-12-29** · Builds on `2026-12-07-now-design.md` and `docs/tasks/task-44-context-graph.md`. Where they differ on what the product is, this document wins.

## 1. Intent

Javier's words (Spanish, literal):

> "Pienso en Now como un centro de información de actualidad, contextual y visual. Esto cubre actualidad y contexto y pueden ser con hechos nacionales o mundiales. En lo visual como se muestra. No es necesario recolectar tanto, sino que tenga sentido. Podemos igual tener noticias de otras fuentes, pero que sean con RSS y lectura dentro, sin intentar buscar contexto."

> "En lo visual con una línea de tiempo. Partiendo hecho por hecho y luego las noticias. También ofrecer grafos de conceptos que puedan unirse con otros eventos. Lo que permitirá mejorar la comprensión de eventos de larga data o eventos impactantes como el ataque de EEUU a Cuba."

The reader should understand how a current event came about, from a few meaningful facts, not from a large collection of news.

He approved the shape of a mock-up of the Cuba case ("Es la idea").

## 2. The product

**Context mode.** For chosen events, national or world. One page per event:

1. Header: the current event, its date, and a draft notice while any evidence link is unopened.
2. **"How we got here"**: a horizontal timeline of facts, oldest first, ending at the current event. The line draws facts only; a period with nothing gathered stays recorded in the dossier and is not drawn (changed by Javier, 2026-12-31).
3. Selecting a fact shows the fact, its relation to what followed (stated by a source, or inferred), and **below it the news** that supports it (title, outlet, link).
4. **"What it connects to"**: a concept graph. The current event in the centre, its concepts around it, and other events that share a concept. Selecting a concept explains the link.
5. Footer: the local (Chile) position when there is one, and what is unconfirmed.

**Reader mode.** News from other sources by category (Chile, world, technology, health, sport, film/TV, videogames, economy) from RSS, read inside NOW. No context is built for them.

## 3. Rules

- The invariants of `CLAUDE.md` hold: no third-party text in the repository; every context claim links a real source or says it has none; antecedents are only chosen among retrieved ones.
- A timeline has at most 5 antecedents. Current facts are at most 4 (as in `backend/now/context.py`).
- A relation is never presented as cause unless a source states it.
- A concept has a **stable identifier** (for example a Wikidata item), not free text, so "EE.UU." and "Estados Unidos" are one.
- A concept joins two events only if it is specific and the link can be explained in one sentence. Broad actors (a country, a government) do not join events on their own.
- An event linked in the graph without its own dossier is shown as such.

## 4. Goals, non-goals, anti-goals

- Goals: understanding at a glance; few facts that make sense; visible provenance and doubt.
- Non-goals: collecting news in bulk; context for every story; Bluesky; accounts.
- Anti-goals: a graph where everything connects to everything; a timeline that looks complete when it is not; an interface that hides unverified facts.

## 5. Approaches to producing a dossier (chosen by Javier on 2026-12-29: **A**)

| | How | For | Against |
|---|---|---|---|
| A. On request (**chosen**) | Javier picks the event; an assistant researches, opens the sources, writes the dossier; he reviews | Worked for the two cases tried; no new system | Does not scale; a few events only |
| B. Assisted selection | Code retrieves candidates; an LLM picks among them; he reviews | Repeatable | Retrieval is unproven: see below |
| C. Automatic | As B without review | Scales | Publishes unchecked accusations about real people; rejected |

**Decision: A** ("A pedido, yo reviso"). B can be reconsidered only once retrieval is shown to work (Task 44 phase 3 gate).

**What is known about retrieval (Task 44, one case, Los Bronces).** Matching evidence links found nothing. Spanish Wikipedia's articles narrate several antecedents and cite the official records, but not the 2015 fine. Wikidata gave no usable dates. GDELT answered 429 and is not evaluated. A case with little attention may have no article at all.

## 6. Parts and state

| Part | State |
|---|---|
| Dossier format, checks, text output (`context.py`) | built, with the Los Bronces dossier (draft: most links unopened) |
| Source probe (`context_probe.py`) | built; the `maxlag` defect was fixed on 2026-12-29 |
| Concepts with stable identifiers and links between dossiers | not built; the format has free-text actors and places |
| Timeline and graph pages | mock-up only; `DESIGN.md` must be changed before components |
| Cuba dossier | not written; only a chat summary and the mock-up, from search summaries |
| RSS reader | ingestion exists; the old path is paused (`docs/RESUMING.md`) |

Storage follows Task 44: dossiers are small JSON files; no always-on database.

`DESIGN.md` today says "no dashboards, no card grids" and reading in one column. The timeline and graph are a deliberate change to it.

## 7. Decisions (approved with this document, 2026-12-29)

1. Dossiers are produced on request and Javier reviews them (section 5, A).
2. Reader: show the title and short extract the feed provides and link to the original. Full text inside NOW only for sources whose terms allow it, checked one by one. All 138 registry sources are `link_only` today. This is less than the "read inside" first asked for.
3. The second dossier is Cuba.
4. Task 44 questions 5 and 6: published dossiers carry a licence, and a person opens every evidence link before publishing. Which licence is still to be chosen (share-alike sources such as Wikipedia constrain it).

Left to the builder: graph layout, how concepts are stored in the dossier, how pages are generated and served.
