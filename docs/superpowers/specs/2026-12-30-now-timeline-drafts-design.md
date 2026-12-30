# NOW: timeline drafts proposed by the system (design)

Date: 2026-12-30 · Status: **approved by Javier on 2026-12-30** · Builds on `2026-12-29-now-context-design.md` and
`docs/tasks/task-45-timeline-from-wikipedia.md` (measurements).

**It changes a decision of 2026-12-29.** That design chose "on request, Javier reviews" (A) and left assisted
selection (B) until retrieval was shown to work. This is B. Retrieval is shown only for heavily covered
affairs (Cuba: 2 of 5 antecedents found), so section 8 sets the condition to keep it.

**Amended 2026-12-30 (approved by Javier): Wikipedia's current events portal is a second source of candidates**
(section 3, step 5). The implementation plan does not include it yet.

## 1. Intent

Javier, literal: "ahora el próximo foco es encontrar una forma de generar automáticamente bajo una noticia su
línea de tiempo mediante wikipedia y capturar noticias relacionadas." and "mientras más información captures
que sea similar es porque el hecho es algo importante." Chosen on 2026-12-30: the system proposes the drafts
("El sistema propone"), a model picks the milestones ("Con modelo"), and he reviews before anything is public.

## 2. Goals, non-goals, anti-goals

- Goals: drafts appear without being asked; reviewing one costs less than writing it; nothing unreviewed is public.
- Non-goals: publishing without review; concept graph, positions and cause relations in a draft (added by
  hand; the only relation a draft makes is an inferred precedent); a draft for every story; searching sources beyond Wikipedia and its references.
- Anti-goals: an invented or misdated fact that passes review because it looked finished; a queue of drafts
  that piles up unread.

## 3. Flow

One run a day:

1. Read the feeds. Feeds with `news_use: none` are not read. Group with the v1 clustering (0.78, 72 h).
2. Keep groups with 3 or more distinct outlets (Chile: 2) from mundo, chile, tecnologia, salud and economia;
   sport, film/TV and videogames are left out. Most outlets first.
3. Search Wikipedia (es, en). The model names which results are articles **about the affair** (up to 3: both
   languages, or an event and its wider crisis), or none. General context (a country, a person) counts as
   none. Groups that share an article are one affair.
4. Skip an affair already drafted, discarded or published.
5. Candidates, from two places, all dated before the current event (the group's news):
   - those articles' dated sentences that carry a reference, not before the affair began;
   - the entries of the English `Portal:Current events` day pages that carry a reference and name the affair,
     from the earliest article candidate on and at most 12 months back. In step 3 the model also gives up to 3
     English proper names for the affair; code keeps the entries holding one of them as a whole word.
   The day pages are read once a run, 50 to a request, and kept in memory only. At most 150 candidates reach
   the model: the article's first, then the portal's, newest first; the sheet says how many were left out.
6. The model picks at most 5 by id and writes one line in our words, in en and es, for each. For every other
   candidate it writes one line too, so that an omission can be seen. It also writes the current event's line
   from the headlines, and for each antecedent a line saying how it precedes the current event. With fewer
   than 2 antecedents there is no draft.
7. Code builds a dossier in the existing format and runs its checks. A failing draft is dropped and counted.
8. At most 2 new drafts a week, and none while 4 wait for review. A run with nothing to propose says so.

## 4. The draft

- Same format as `context/dossiers/`: events, evidence, chain, relations, gaps.
- The related news is the current event's evidence: up to 3 links of the group, with the outlet's name. The
  other links of the group are listed only in the private Markdown. No headline is stored.
- Code, not the model, sets what could turn a claim into an accusation: status is `reported`, every relation
  is `precedent` and `inferred`, actors and places are empty. A chain of fewer than 3 gets the `unconfirmed`
  entry the format asks for. Javier changes any of these in review.
- Dates and links come from code, never from the model. The model can only choose ids it was given. It returns
  each id with that candidate's date, and code drops a choice where the two do not match.
- Each antecedent links the Wikipedia page read (article or portal day) at that revision, and the reference it
  cites. A portal date is the day the entry is filed under, which may be a day after the fact: review checks it.
- Nothing is marked opened or reviewed. A new evidence state, `unopened`, says so.
- Stretches over 90 days with nothing gathered are gaps.
- No sentence of Wikipedia or of a feed is stored: candidates live in memory during the run.

## 5. Where it runs and where he reviews

A **private** repository (`newsofworld-drafts`, created by Javier) holds the workflow and the drafts. The
workflow checks out this repository's `main` for the code. Reason: this repository is public, and so are its
Actions logs, pull requests and artifacts; a draft may attribute unchecked facts to real people.

He reads each draft there as Markdown, with its links and the discarded candidates, opens the links, and
either discards it (remembered) or moves the JSON to `context/dossiers/` in a pull request here, with the
evidence set to `reviewed`. Publishing works as today.

He also has to add a Gemini or DeepSeek key as a secret of that repository.

## 6. Constraints

- `CLAUDE.md` invariants: no third-party text stored; every claim links a real source; antecedents only from
  retrieved candidates; keys only in the backend.
- The model receives headlines of the group and sentences of Wikipedia; nothing about a reader.
- One honest User-Agent; a refusal by Wikipedia ends that affair for the day.
- No database. Private-repository Actions minutes are within the free allowance at one run a day (to verify).

## 7. Approaches

| | How | For | Against |
|---|---|---|---|
| A. No model | the draft lists every dated, referenced fact | nothing invented or omitted; no key | Cuba had 36 candidates: choosing and writing stays by hand |
| **B. Model picks and writes (chosen)** | section 3 | the work becomes checking | can omit a milestone or word a fact wrongly |
| C. Fill missing facts from the group's news | B plus extraction from news | more facts | the news is about the present (86 % under two days old) |

## 8. Condition to keep it

After the first 4 drafts: at least 2 are publishable with corrections only (no more than one missing
milestone each). Otherwise the job is turned off and the finding recorded.

## 9. Not yet shown

- That a model can tell an article about the affair from general context (untested; text similarity could not).
- Milestone selection: one run, 4 good of 6, omitted a key one, and not with the product's model.
- How many groups qualify with `none` feeds out: the 62 groups of measurement 1 used all 138.
- The portal, one case (Cuba, 2026): 67 referenced entries named Cuba, a few of them unrelated; they held 2 of
  the dossier's 5 antecedents and none of the military run-up. In three runs of a small model (not the
  product's) over the 61 dated before the attack, only 2 entries were chosen all three times, and one run gave
  two wrong entry numbers.
- Selection by proper names over a whole run, and how much of a Chilean affair the English portal holds.

## 10. Decided with the approval

- **Licence.** Lines written from Wikipedia may be a derivative of CC BY-SA text, and the repository's
  documentation licence (CC BY-NC-SA) cannot cover that. Dossiers are published under CC BY-SA 4.0 with
  attribution. Not legal advice.
- The numbers: 3 outlets (Chile 2), 2 drafts a week, at most 4 waiting, the condition in section 8.
