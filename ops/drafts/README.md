# Timeline drafts: the private repository

The job proposes drafts; nothing is public until you review one and open a pull request here. Design:
`docs/superpowers/specs/2026-12-30-now-timeline-drafts-design.md`.

## Set up (once)

1. Create a **private** repository, `newsofworld-drafts`.
2. Copy `ops/drafts/draft.yml` to `.github/workflows/draft.yml` in it.
3. Settings, Secrets and variables, Actions:
   - secret `GEMINI_API_KEY` or `DEEPSEEK_API_KEY`;
   - variable `NOW_LLM_PROVIDER` (`gemini` or `deepseek`) and `NOW_LLM_MODEL` (required for Gemini);
   - variable `NOW_EMBEDDER_REVISION`: the Hugging Face commit of the grouping model, as in this repository.
     Unset, the revision floats in a job that holds the key.

   The job sends headlines to the model. The free Gemini tier may use what is sent to improve Google's
   products (`docs/HANDOFF.md`): use a paid tier or DeepSeek if that matters.
4. The workflow runs the code on this repository's `main`: the drafts code has to be merged there.

## First run

Actions, `drafts`, Run workflow, with `dry_run` on (the default). It writes nothing and lists, per group of news,
the Wikipedia articles the model chose. Read them: that choice has never been tested. If they are general context
(a country, a person) instead of the affair, stop here and say so.

Then run it once with `dry_run` off.

## Review a draft

`drafts/<id>.md` shows the timeline, every candidate with its links, and what was left out.

- Open each link and check it says what the line says. A date from the portal may be a day late.
- A candidate marked "año supuesto" had no year in its sentence: check it first.
- A line that names a person next to a crime must say accused or charged, and its link must say so too.
- A line "(Por redactar)" had no wording that passed the filter (it repeated a source or held an address): write it in your own words, in `en` and `es`, in the
  JSON. While one is left, the dossier is not published.
- Look for what is missing: the discarded list and your own knowledge.
- **Discard:** delete both files. `state.json` remembers the affair, so it is not proposed again.
- **Publish:** correct `drafts/<id>.json`, set each evidence `checked` to `reviewed`, move it to
  `context/dossiers/` here in a pull request, then delete the draft in the private repository. The licence of a
  dossier written from Wikipedia is CC BY-SA 4.0.

At most 4 drafts wait and at most 2 are made in 7 days.

## Condition to keep it

After the first 4 drafts, at least 2 must be publishable with corrections only (no more than one missing milestone
each; writing a pending line counts as a correction). Otherwise disable the workflow and record why.

## Check in the first week

- Actions minutes used against the free allowance of a private repository.
- A skipped `failed (LLMCut)`: the answer reached the output limit (8192 tokens asked; the provider's own maximum
  was not verified).
- `portal not read`: Wikipedia refused; it has refused a shared address before.
