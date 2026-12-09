# Task 14: a Sports section and sports sources

## Javier's literal request (2026-12-09)

> "Si, apruebo esas ideas. A deportes agregarle más fuentes como ESPN, AS, Marca."

"Esas ideas" = the items I listed as pending for him after Task 13: confirm the DESIGN.md amendments (tap targets, section filter 5.8, wide-screen layout) and decide whether to add a Sports section. I read it as: the amendments are confirmed, a Sports section is wanted, and it needs more sources (ESPN, AS, Marca named).

His answers to the two open choices (asked 2026-12-09):

| Question | Answer |
|---|---|
| Do sports stories also show in World and the Digest | **No: sport lives only in Sports.** World and the Digest exclude stories whose topic is sport (stories with no topic stay) |
| Do sports stories also show in Chile | **Yes, left as it is** (Chilean sport appears in Chile and in Sports) |

## Why this is a large task

A new value of the public API parameter `section`, a change to what `world` means (the contract), new sources in the registry (source policy), a new element in the section row (DESIGN.md).

## Decisions (mine, to be confirmed by Javier)

1. `sport` becomes the fifth topic next to business, tech, health and screen: no new column or migration (`stories.topic` is a String(16) and `sport` has had its own class of descriptions since Task 13, it only gave "no topic" before). The next worker cycle classifies the last 7 days.
2. Sections are `world, chile, business, tech, health, screen, sport`; the row shows Sports (Deportes) last, after Film & TV.
3. `world` (and so the Digest) = every story except those whose topic is `sport`. A story with no topic is in World. Consequence: a mis-classified story disappears from World; a World Cup or an Olympics is only in Sports.
4. Sources: ESPN, AS (Spain), Marca named by Javier, plus other sport outlets, with feed URLs checked by Javier from his computer (`backend/scripts/check_feeds.sh`) before they enter the registry. Of 16 candidates, 12 passed. Entered (10): ESPN, AS (Spain), Marca, Mundo Deportivo, Olé, Infobae Deportes, Globo Esporte, BBC Sport, The Guardian (Sport), Sky Sports. Failed: Sport (406), TyC Sports and Mediotiempo (404), Redgol (not a feed). Left out on purpose although they passed: ESPN soccer (a sub-feed of ESPN's own newsroom: same articles) and ESPN Deportes (a Spanish edition of an outlet already listed, the registry's translation rule); Javier can overrule. All `quality: medium`, agent-draft profiles with ownership "to be verified" where unsure. Section feeds of an outlet already listed (Infobae Deportes, BBC Sport, Guardian Sport, Globo Esporte next to g1) are separate entries: a story covered by both feeds of one outlet counts twice (accepted limit).

## Not verified (to be recorded as accepted limits)

- Accuracy of the sport topic (same limit as the others: offline embedder in tests, no labelled sample).
- Sport is a large share of the news flow: its stories compete for the 30 summaries per cycle (by article count) with the rest.

## Out of scope

A sport-specific ranking, per-sport subsections, a Sports digest with its own length, the language filter.
