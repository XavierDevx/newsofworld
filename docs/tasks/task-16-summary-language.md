# Task 16: the language of the summaries

## Javier's literal request (2026-12-09)

> "Los resúmenes siguen en inglés. - En settings pedir al usuario el idioma de los resúmenes."

His answer to the design question (2026-12-09): **"Los dos idiomas en una sola llamada (Recomendado)"**: the worker writes the English and the Spanish version of every claim in the same model call, not one call per language.

## Why this is a large task

It changes the LLM prompt and its output contract (worker), the shape of what is stored, and the public API (`GET /stories/{id}` takes `lang`). No schema migration: `story_summaries.summary_json` is already JSON.

## Decisions (mine, to be confirmed by Javier)

1. **One call, both languages.** The prompt asks for `{"claims": [{"text": English, "text_es": Spanish, "article_ids": [...]}]}`: the same claim and the **same citations** in both, so the citation rule (every claim links to real articles of the story, otherwise "no source") applies to both by construction and is verified once. Cost: about twice the output tokens of a summary, no extra requests. **Gemini free-tier quota has not been measured** against that.
2. **Storage** (`summary_json`, no migration): `claims` stays the English version exactly as before; the Spanish version is `translations.es.claims`, claim by claim in the same order with the same `article_ids`, `supported` and `label`. The Spanish version is kept **only if every claim has a usable Spanish text**: all or nothing, so the two lists are always aligned one to one and a reader never gets a half-translated summary. If the Spanish part is missing or malformed the English summary is still stored (the call is not wasted).
3. **Existing summaries.** The prompt changes, so `PROMPT_VERSION` changes and every cached summary is rebuilt by the worker over the next cycles (the same mechanism as any prompt change); until a story is rebuilt it has English only and the API falls back to it.
4. **API.** `GET /stories/{id}?lang=en|es` (default `en`; anything else is 422). The summary in the answer carries `lang`: the language it is really written in. A request for `es` on a story with no Spanish version gets the English one with `lang: "en"`, never an empty summary and never a machine translation done at read time (the API never calls an LLM). List cards carry the English summary as before (the list rows do not show claims).
5. **Settings.** A new setting, "Summary language" (English / Español), separate from the interface language. It starts as the interface language (a Spanish reader gets Spanish summaries without doing anything) and, once the reader chooses, it is stored (`now.summaryLang`) and no longer follows the interface language. The story page asks for it with `?lang=`, marks the claims with the language the API says they are written in, and when it had to fall back says so in one line ("This summary is not available in Spanish yet; it is shown in English.").
6. The line "Por ahora los resúmenes están en inglés" (`summaryNote`) goes away.

## Not verified (accepted limits)

- **Spanish quality is unmeasured.** The model writes the Spanish from the same articles in the same call; nobody has checked it against the Spanish articles. It is a summary written by a model and is labelled like the English one by the claims-with-sources rule, nothing more.
- **Quota/cost**: about 2x output tokens per summary, and every existing summary is rebuilt once; if the free tier is too small, fewer stories get a summary per cycle (the existing order, most-covered first, still applies).
- **Only English and Spanish.** Portuguese sources exist, but there is no Portuguese version of the summaries.
- The model could place in the Spanish version a fact that is not in the English one. Both are bound to the same ids, but a claim's text is not checked against the articles in either language (same limit as before).

## Built

`llm.py` (prompt asks for `text` and `text_es`; `Claim.text_es`; Spanish text cleaned with the same sanitiser as the English one), `enrich.py` (`translations.es.claims` only when every claim has one), `api.py` (`SummaryLang`, `public_summary`, `?lang=` on `/stories/{id}`). Frontend: second radio group in Settings, `summaryLang` in the i18n context (`now.summaryLang`), `api.story(id, lang)`, claims marked with the language the API reports, the fallback note. Tests: backend 13 new (five mutations checked), frontend 5 end-to-end and 1 unit, the Settings tests now address the interface group explicitly because there are two groups with the same radio names. Release order: **no migration**, so the API can be deployed from the branch or from `main` in either order; the worker (cron, `main` only) starts writing both languages after the merge and rebuilds the existing summaries over the following cycles.

## Out of scope

Translating article titles and extracts (third-party text: it is never stored or machine-translated here), a language filter for the news.
