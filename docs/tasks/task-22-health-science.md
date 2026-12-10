# Task 22: the Health section also holds science

## Javier's literal request (2026-12-10)

> "Quiero ampliar la sección de Salud para que tenga contenido de Ciencias."

## Why it is a (small) large task

It changes what a section means (the topic classifier, the API's contract in README, DESIGN.md 5.8) and proposes new sources for the registry.

## Decisions (mine; Javier to confirm)

1. **One section, "Health & Science" ("Salud y ciencia").** Its id and address stay `health` (`?s=health`, `section=health`): no link, bookmark or API client breaks, and there is no migration.
2. **Science keeps its own class in the classifier** and is listed under `health` through one line (`_SECTION_OF = {"science": "health"}` in `now/topics.py`). The two sets of descriptions still compete separately, so a medical story is not pulled to science nor the other way round. Stories are re-classified every cycle for the last seven days, so the change reaches the stories already stored at the next cycle, and giving science its own section later is that one line and nothing in the database.
3. **The science class is "Science and environment"** (research, space, biodiversity, energy, climate change): environment and climate-change stories will now appear in this section too. If that is too wide, the descriptions are in `topics.py`.
4. **World is unchanged** (every story except sport): a science story is in World and in Health & Science.
5. **Sources:** the registry already has New Scientist, ScienceDaily, STAT, KFF Health News and The Conversation. `backend/scripts/candidates_task22.txt` lists 24 more (12 English science, 7 English health, 5 Spanish). The build machine cannot reach the outlets, so Javier ran `check_feeds.sh` on 2026-12-10: **21 answered `200 https feed` and are in `sources/sources.yaml`** (127 to 148 sources); three did not and are not: `medical-news-today` (404), `the-lancet` (403, it refuses automated clients) and `agencia-sinc` (404), pending a correct address. The entries' editorial profiles are agent drafts from general knowledge, marked as such in `provenance`, pending Javier's review. Left out on purpose: BBC Mundo Ciencia (a translation counts as an independent origin) and press-release wires (EurekAlert, Phys.org) beside ScienceDaily.

## Built

`now/topics.py` (the mapping), the names "Health & Science" / "Salud y ciencia" (`i18n.tsx`), DESIGN.md 5.8, the README's API table, the candidates file. Backend tests: science descriptions give the topic `health` and the minimum still applies to them; the previous test now excludes the mapped class; mutant (no mapping) caught. End to end: the section row and the empty-state sentence carry the new name in both languages (103 pass).

## Not verified, and accepted limits

- **Accuracy.** The descriptions and the minimum are untuned guesses, as in Task 13: the tests use the offline hashing embedder and prove the mechanism, not how well real stories land. The multilingual model could not be loaded here. Javier's eyes on the live section are the test.
- The 21 science and health feeds were added on 2026-12-10 (see the Sources result below); `space-com` and `live-science` were taken out again in Task 27 because the worker refuses their https to http redirect.
- `Health & Science` is longer than `Health`: on a phone the section row scrolls as before, and in a list row the section name takes more of the line.
- Not independently reviewed.
