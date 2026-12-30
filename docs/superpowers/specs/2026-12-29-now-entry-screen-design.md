# NOW: one entry screen, light (design)

Date: 2026-12-29 · Status: **approved by Javier on 2026-12-29** · Builds on `2026-12-29-now-context-design.md`. Where they differ, this document wins.

Lines marked **(my call)** were not asked for or decided by Javier. Check those.

## 1. Intent

Javier's words (Spanish, literal):

> "Pero recuerda que NOW volverá, la idea es que con modo idioma para las historias y dependiendo del feed en las RSS. Las segundas para evitar que se sobrecargue la base deberían poder eliminarse cada 7 días."

> "Mira evalúa el diseño pero tomando en cuenta que sea ligero"

> "Si crees que inicio y portada no aportan puede ser prescindible, pero piensa en la interfaz y usabilidad. Debe existir alguna forma en la cual tengamos algo más cercano a una página web que a un diario. [...] que rompan las reglas pero solo para buscar más eficiencia."

He saw mock-ups of three directions and chose a mix of **A and C** ("A y C").

## 2. Goals, non-goals, anti-goals

- **Goals:** context and fresh news on the first screen; finding something without moving between pages; a site with no database, no API and no AI at run time.
- **Non-goals:** clustering stories, automatic summaries, a "most covered" ranking, translating news, accounts, full text inside NOW.
- **Anti-goals:** an empty frame where there is no event; a list that looks complete when a feed failed; a newspaper front page.

## 3. The screen

One entry screen at `/`, from top to bottom:

1. **Header:** NOW, search box, language (ES/EN), theme, settings. No page names.
2. **Event block**, compact: title, "as of" date and a timeline that labels the first fact, the last fact and each gap (on a phone: first and last date; gaps are read from the dashed line). "Ver cómo llegamos" opens it in place: every fact, the selected one and its source links. A link leads to `/context/:id`, which keeps the full page and the concept graph.
   - The block shows the published dossier with the newest `as_of` **(my call)**. With none published, there is no block and the news moves up.
3. **Filters:** Todo, Eventos, Chile, Mundo, Tecnología, Salud, Deporte, Cine y TV, Videojuegos, Economía. The choice is in the address (`/?c=tecnologia`). "Eventos" lists the dossiers.
4. **News list:** newest first; title, category, outlet, age, and a link out. Two columns on a wide screen, one on a phone.
   - The extract the feed provides opens under the row with a button, so the approved "title and extract" stays without costing density **(my call)**.
   - In "Todo", at most 3 rows per source among the first 30, so one busy feed does not fill the screen **(my call)**.
   - The list is finite and shows when it was last updated.

**Search** matches titles, extracts, outlet names, event titles and facts, in the browser, and says what it searched. It loads the category files it does not have yet when the box gets focus.

**Routes.** Kept: `/`, `/context/:id`, `/sources`, `/settings`. `/context` goes to `/?c=eventos`. Removed: Home with its manifesto (the text moves to an About section of Settings), Digest, Story and `/read`; their old addresses go to `/` **(my call)**. The weather chip moves to Settings **(my call)**.

## 4. Language

- **Context** (dossiers and the interface): Spanish or English, as chosen. Already built.
- **News:** each item in the language of its feed, never translated, with the language marked on the row when it differs from the interface **(my call)**.
- The registry has 74 English, 57 Spanish and 7 Portuguese feeds.
- **Open:** whether the ES/EN choice also hides news in other languages. Until decided, all are shown.

## 5. Where the data comes from

A scheduled job reads the feeds of `sources/sources.yaml` and writes static JSON:

- `news/latest.json` (the first 100 of "Todo") and one `news/<category>.json` each, at most 200 items **(my call)**;
- per item: title, URL, source id, language, published time, short extract;
- `news/status.json`: when it ran and which feeds failed, shown on `/sources`;
- `sources.json`, built from the registry.

**Seven days.** An item leaves seven days after its publication date. A feed only holds its newest entries, so the job first reads what is already published, merges and drops the expired. If that read fails, the job publishes nothing: it must not replace a week with one run **(my call)**.

**Categories** become a field in the registry, one per feed, assigned by hand; a feed section (`outlet`) may differ from its outlet. They came from embeddings until now. A category with no feed is not shown.

**Rules that stay:** the URL checks and fetch protections the ingestion already has (`netguard.py`, `urls.py`); HTML stripped from titles and extracts; the same URL appears once; one failing feed never stops the run.

**Nothing from a third party is committed** to the repository, or left in job logs or artifacts. The JSON goes only to hosting.

## 6. Approaches

| | How | For | Against |
|---|---|---|---|
| **A. Job on GitHub Actions, static files (my call)** | Reuses the Python feed code; publishes site and JSON together to Cloudflare | Free for a public repository; nothing running | Schedules run late; keeping 7 days needs the read-back |
| B. Cloudflare Worker on a timer | The Worker fetches and stores | No GitHub schedule | The free CPU limit (10 ms) is very tight for parsing 138 feeds |
| C. The current pipeline with Postgres | As before | Already written | It is what broke on cost |

Netlify is left out for this: third parties report that its free plan covers about 20 production deploys a month.

For the screen, Javier saw: A, a board; B, a side rail with a panel; C, a search-first list. He chose A with C's search and dense list.

## 7. Before building

1. **Terms of the feeds.** Publishing titles and extracts for seven days is keeping third-party text in public. The Guardian and The New York Times were removed because their terms forbid keeping it, and the registry records that their RSS terms were never read. No record shows the others' were. This needs a risk review by someone other than the author, as `CLAUDE.md` requires.
2. **Hosting limits.** Confirm on Cloudflare's own pages how many deploys the free plan allows. The job runs every two hours until then **(my call)**.
3. **Licence of dossiers** and the review of their links, or the event block never appears.

## 8. Done when

- At 1440×900 the event block and at least 10 news rows are visible without scrolling; at 360 px the first news row is on the first screen.
- The site makes no request to the API, Fly or Neon.
- The JavaScript sent is no more than 10% above today's 106 KB compressed **(my call)**.
- Keyboard, 360 px, both themes and no inline styles, as today.

## 9. Left to the builder

Components and layout details, file formats, the parsing code, how the job is triggered within section 7.

`DESIGN.md` changes first: one reading column, serif headlines, the manifesto Home and "no dashboards" give way to this screen; sans-serif and tighter rows. Colours, focus, 44 px targets, "no source" and finite lists stay.

Removing the old pipeline's code and closing Fly and Neon are **not** part of this design.

## Change of 2026-12-30: headlines that read as news

Javier asked for a more journalistic typeface, "que se sienta como un diario con los titulares", and chose,
from two mockups, serif headlines (Newsreader) with section, outlet and age above them. This replaces the
sans-serif headlines of this design. The rest stands: no front-page composition, no lead story, rows as before.
