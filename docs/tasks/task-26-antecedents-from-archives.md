# Task 26: antecedents from outside archives (not started: waiting for the terms)

> Javier (2026-12-10), to my note that the database only holds what entered since the 8-day cut: "Los antecedentes de semanas atrás tendrían que venir de archivos externos: Guardian Open Platform y NYT … y GDELT … Hagamoslo."

Design source: `docs/superpowers/specs/2026-12-07-now-design.md` 6.2a and 6.2b. A story's antecedents are retrieved without AI (shared entities, time, embedding similarity) from the own database and from external archives; the LLM only chooses 3 to 5 among the retrieved candidates; every node links a real article; fewer or none when there is no support.

## Blocked on: the terms of use

I could not read them (the sandbox cannot reach the Guardian or NYT hosts). What searches found, second-hand and **not verified**:

- NYT: the site terms forbid copying or storing content beyond personal use without written permission; a commentary says newer terms also forbid using the content to build AI systems.
- Guardian: a developer-forum user reports a clause against machine learning and text mining of the content; the "500 calls a day" in the design document is not confirmed.

The design has two steps these could forbid: **storing** archive results, and **sending them to the LLM** to choose the chain. Javier reads the terms of each API (Guardian: `theguardian.com/open-platform/terms-and-conditions`; NYT: `developer.nytimes.com/terms`) and pastes what they say about storing or caching content, AI / machine learning / text mining, attribution and non-commercial use. Then:

- If both allow it: store title, link, date and outlet only (never the text), attribute as required, and let the LLM choose among them.
- If either forbids the LLM or storage: that archive is only searched on request and shown as a link to the reader (no storage, no LLM); the chain is chosen from the own database and GDELT.

## What Javier needs to create (only after the terms are read)

A Guardian developer key (`open-platform.theguardian.com/access/`) and a NYT developer key (`developer.nytimes.com`, an app with the Article Search API enabled). They go into GitHub as **secrets** of the `production` environment (`GUARDIAN_API_KEY`, `NYT_API_KEY`); never in the chat. GDELT needs no key.

## Order of work once unblocked

1. A connector per source behind one interface with its quota declared in settings (spec 6.2b), tested against recorded fixtures (the build machine cannot call them).
2. Candidate retrieval for a story: own database first (embedding similarity and time, without AI), then archives.
3. The chain selection with the LLM, constrained to the candidates, with the labelled evaluation (is the chain reasonable; share of stories with a supported chain) as the gate before it is shown.
4. API and interface ("How we got here", DESIGN.md, end of the road).

Depends on Task 25's labelled set (clustering quality) and on Task 24 (what the database keeps).
