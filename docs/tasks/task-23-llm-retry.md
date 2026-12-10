# Task 23: pauses when the LLM provider says "too many requests"

> Javier (2026-12-10), after seeing the Gemini usage page: "Si, esta bien." (to my question whether the worker should space its calls or retry after a 429).

## Why

The first cycles with a backlog asked for 30 summaries in about two minutes. The free tier's per-minute limit answered 429 to about a third of them (11 of 30 in the 03:14 UTC run; Google's page showed 12 errors of that kind and one 503 the day before). Those stories stayed without a summary and the next cycle took them, so nothing was lost, but a cycle with a few more failures than half would have turned the run red (`ENRICH_FAIL_RATIO`).

## What changed (`now/llm.py`)

- Both providers (`GeminiProvider`, `DeepSeekProvider`) ask again after **429 or 503**: up to three retries, after 5, 15 and 45 seconds, or after the server's `Retry-After` when it sends one of at most 60 seconds. Any other status is not retried.
- A provider spends at most **300 seconds** in pauses per run (`RETRY_BUDGET_S`). If the quota of the day is gone every call would otherwise wait 65 seconds and the summary stage would sleep for half an hour; with the budget spent, calls fail at once, as before, and the cycle deadline of Task 20 still applies.
- After the last retry the error is raised as before (`HTTPStatusError`), counted as an enrich failure, and the story is taken by the next cycle.
- `sleep` is a constructor argument (tests pass a recorder). `DeepSeekProvider`'s default model is now the constant `DEFAULT_DEEPSEEK_MODEL` (same value).

## Not done

No pacing between calls: the pauses react to the limit instead of guessing it, which I do not know for `gemini-3.5-flash-lite` (AI Studio shows it). If 429s keep coming in steady state, a fixed gap between calls is the next step.

## Tests

Seven new in `test_llm.py`: a 429 then a 503 then success, DeepSeek too, `Retry-After` used, a `Retry-After` of 120 s not waited for, three pauses then the error, a 400 not retried, the budget. Seven mutants caught (no retry, 400 retried, `Retry-After` ignored, no cap on it, no budget, one more retry). Backend 444 passed. Not independently reviewed; the real provider was not called.
