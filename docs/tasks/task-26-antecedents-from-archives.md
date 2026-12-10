# Task 26: antecedents from outside archives (terms read; Guardian and NYT out as sources for the chain)

> Javier (2026-12-10), to my note that the database only holds what entered since the 8-day cut: "Los antecedentes de semanas atrás tendrían que venir de archivos externos: Guardian Open Platform y NYT … y GDELT … Hagamoslo."

Design source: `docs/superpowers/specs/2026-12-07-now-design.md` 6.2a and 6.2b. A story's antecedents are retrieved without AI (shared entities, time, embedding similarity) from the own database and from external archives; the LLM only chooses 3 to 5 among the retrieved candidates; every node links a real article; fewer or none when there is no support.

## What the terms say (Javier pasted both on 2026-12-10)

**Guardian Open Platform**
- 4(b): **500 requests per key per day** (the figure in the design document is right).
- 5: all content must be replaced or deleted **at least every 24 hours**: "you must not keep any OP Content for longer than 24 hours". An archive cannot be stored.
- 6(g): no use of the API or its content "for any machine learning … or artificial intelligence-related purposes", "for any text and data aggregation, analysis or mining purposes", nor "with any machine learning and/or artificial intelligence technologies to generate any data or content or to synthesise or combine with any other data or content". Sending Guardian headlines to Gemini to choose a chain is that.
- 6(c)(i), 6(b): content cannot be edited or altered; headline, byline and copyright notice stay; a link to the original and a "Powered by The Guardian" logo must be on the same page.

**NYT APIs**
- 1(e)(i), (ii): no commercial purpose (a non-commercial portfolio passes), and no use of the APIs or any content "to develop a software product or train a machine learning or artificial intelligence (AI) system". The first half is ambiguous for an app that is itself a non-commercial software product; the second is clear.
- The free Gemini tier may use what it receives to improve Google's products: sending NYT text to it could be read as feeding an AI system. 1(e)(iii): no handing archived or cached datasets to anyone else. The site terms (incorporated) forbid storing for other than personal use. The rate limit is not in the terms (the API FAQ).

## Consequence

For both, the two steps the design needed are out: **storing** results (Guardian: not beyond 24 h; NYT: doubtful) and **sending them to the LLM** (Guardian: forbidden; NYT: forbidden or at best doubtful with the free tier). What is left of them is a link-out on request: search at the moment a reader opens a story, show headline, date and link with the required attribution, keep nothing, no LLM. That is not a chain with a relation line per link, so it does not replace the antecedents of the design.

Antecedents come instead from (1) the **own database**, which now keeps stories covered by several outlets for 90 days (Task 24) and has titles and extracts already used with the LLM; (2) **GDELT** (no key; from memory, not read: free for any use with citation, article titles and links up to about three months back; to verify before building). The design document's section 6.2b (which lists the Guardian and the NYT as integrations) is superseded by this.

## Not decided: the link-out

Whether to also offer the Guardian and NYT link-outs (two keys, attribution rules, a request per story opened against 500 a day) is Javier's call. No keys should be created until it is.

## Order of work (changed by the above: own database and GDELT, no Guardian or NYT in the chain)

1. A connector per source behind one interface with its quota declared in settings (spec 6.2b), tested against recorded fixtures (the build machine cannot call them).
2. Candidate retrieval for a story: own database first (embedding similarity and time, without AI), then archives.
3. The chain selection with the LLM, constrained to the candidates, with the labelled evaluation (is the chain reasonable; share of stories with a supported chain) as the gate before it is shown.
4. API and interface ("How we got here", DESIGN.md, end of the road).

Depends on Task 25's labelled set (clustering quality) and on Task 24 (what the database keeps).
