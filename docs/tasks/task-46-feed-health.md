# Task 46: feed health (2027-01-01)

Javier, literally: "revisa ahora la salud de los feeds y actualiza", then "Si, elimina los sitios que no traen información".

Publish runs of 2027-01-01 (02:09 and 06:59 UTC) and a check from the build sandbox with the project User-Agent.

| Source | In the runs | From the sandbox | Reading |
|---|---|---|---|
| elespectador | no items | redirects to an empty comments feed | **changed**: the home page declares `/arc/outboundfeeds/discover/` (20 items of the day) |
| xinhua-english | no items | 20 items, newest 2018-01-24 | dead feed; open |
| as-chile | no items | empty channel, built 2024-03-18 | dead feed; open |
| as-es | no items | host cannot be allowed here | not checked; open |
| who-news | no items | 83 items, newest 2026-10-10 | looks abandoned; open |
| times-of-israel | 403, both runs | 403 | the site refuses the reader; not to be worked around; open |
| independent-world | 429, both runs | host cannot be allowed here | throttled every time; open |
| un-news | 404, both runs | 200, items of 2026-12-31 | fails only from GitHub Actions; cause unknown; open |
| nasa-news | 429 once | 200, current | transient |
| kff-health, nature-news | no items | newest 2026-12-24 and 12-23 | alive, nothing in the last 7 days |
| espn-us | no items, both runs | 37 items of the day | unexplained; the run does not log what an empty feed answered |

Terms: the El Espectador verdict in `docs/reviews/feed-terms-review.md` (`title`) is about the site, not one address; unchanged.

## Removed from the registry

Seven that brought nothing in both runs: xinhua-english, as-chile and who-news (dead or abandoned), times-of-israel, independent-world and
un-news (refusing or failing), as-es (no items in both runs, cause not checked). Kept: kff-health and nature-news (quiet this week), nasa-news
(transient), espn-us (current when read from the sandbox; open). This closes the "open" of the table for the seven.

In the feed terms review only their verdict is kept; the rows are in git history. Restoring one is reverting its part of the commit: registry
block, terms row, and `OWN_AGENCY` for Xinhua.

The database keeps their rows, and the worker fetches any row missing from the registry: purge these seven ids before resuming it
(`docs/RESUMING.md`).
