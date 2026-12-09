# Fix the critical findings of the risk review (F1, F2, F3)

A large task according to `CLAUDE.md` (ingestion, public API, source policy). Source: `docs/revisiones/fase1-riesgo.md`.

(Original wording of the user quotes below was Spanish; translated here.)

## User's literal spec

> "Fix the critical findings first" (Javier, 2026-12-08), after the independent risk review.
> "XavierDevx" (Javier), answering what his GitHub handle is; fixes the contact in `ingest.py`'s `USER_AGENT`.

## Scope

- **F1** A feed item or header cannot stop the cycle: invalid or overlong URL, absurd dates, non-finite `Retry-After`, unexpected error per source or per article.
- **F2** SSRF: the worker does not request non-public addresses, whether directly, through redirects, or in alternative numeric forms.
- **F3** `POST /sources/opml` requires an admin token (disabled if no token is configured) and caps the number of feeds per request.

Out of scope (important and minor, F4 to F18): left open in the report.

## Extension (2026-12-09)

> "Always fix everything first before taking on a new task." (Javier)

Scope extended to all open findings: F4 to F18 and N1 to N5. Status and accepted limits are in the "Estado de corrección" (fix status) section of `docs/revisiones/fase1-riesgo.md`.
