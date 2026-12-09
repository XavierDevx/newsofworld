# Task 8: API, reader mode and OPML

A large task according to `CLAUDE.md` (public API, source access policy, more than one module). This document fixes the spec before any code is written.

(Original wording of the user quote below was Spanish; translated here.)

## User's literal spec

> "Yes, let's continue with Task 8" (Javier, 2026-12-08), about Task 8 of the plan `docs/superpowers/plans/2026-12-08-now-fase1-nucleo.md`, which is taken as the literal spec:

- `GET /stories?section=` and `GET /digest` (finite: a list plus `{"end": true}`), `GET /stories/{id}`, `GET /sources`, `POST /sources/opml`, `GET /read?url=`.
- `reader.fetch_reader(url, source, client) -> ReaderResult`, which raises `ReaderRefused` if `access_policy == "link_only"` or robots.txt forbids it.
- `opml.parse_opml(xml: bytes) -> list[OpmlFeed]`.
- Tests named in the plan (Step 1), written test-first.

## Invariants this task must not break

- Reader mode stores nothing: no table contains the extracted body.
- A `link_only` source, or one blocked by robots.txt, is refused (HTTP 403) without requesting the page.
- No left-right score: the editorial profile is descriptive and carries provenance.
- The digest is finite and ends with an explicit marker.

## Decisions the spec does not settle

They are recorded as `Ruling:` entries in the ledger (`docs/revisiones/ledger-fase1.md`).
