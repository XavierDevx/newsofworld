# Timeline drafts: the private repository

The job proposes drafts; nothing is public until you review one and open a pull request here. Design:
`docs/superpowers/specs/2026-12-30-now-timeline-drafts-design.md`.

## Set up (once)

1. Create a **private** repository, `newsofworld-drafts`.
2. Copy `ops/drafts/draft.yml` to `.github/workflows/draft.yml` in it.
3. Settings, Secrets and variables, Actions:
   - secret `GEMINI_API_KEY` or `DEEPSEEK_API_KEY`;
   - variable `NOW_LLM_PROVIDER` (`gemini` or `deepseek`) and `NOW_LLM_MODEL` (required for Gemini).
4. The workflow runs the code on this repository's `main`: the drafts code has to be merged there.

## First run

Actions, `drafts`, Run workflow, with `dry_run` on (the default). It writes nothing and lists, per group of news,
the Wikipedia articles the model chose. Read them: that choice has never been tested. If they are general context
(a country, a person) instead of the affair, stop here and say so.

Then run it once with `dry_run` off.

## Review a draft

`drafts/<id>.md` shows the timeline, every candidate with its links, and what was left out.

- Open each link and check it says what the line says. A date from the portal may be a day late.
- Look for what is missing: the discarded list and your own knowledge.
- **Discard:** delete both files. `state.json` remembers the affair, so it is not proposed again.
- **Publish:** correct `drafts/<id>.json`, set each evidence `checked` to `reviewed`, move it to
  `context/dossiers/` here in a pull request, then delete the draft in the private repository. The licence of a
  dossier written from Wikipedia is CC BY-SA 4.0.

At most 4 drafts wait and at most 2 are made in 7 days.

## Condition to keep it

After the first 4 drafts, at least 2 must be publishable with corrections only (no more than one missing milestone
each). Otherwise disable the workflow and record why.

## Check in the first week

- Actions minutes used against the free allowance of a private repository.
- A skipped `failed (LLMError)`: a long answer may be cut by the model's output limit, which was not verified.
- `portal not read`: Wikipedia refused; it has refused a shared address before.
