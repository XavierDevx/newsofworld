# NOW is paused (since 2026-12-25)

Javier paused the project: it did not work the way he expected and running it at this design does not fit the free tiers.
Nothing was deleted. Read this first, then `docs/HANDOFF.md`.

## State at the pause

- **Stopped:** the `worker` and `health` GitHub workflows are disabled. Nothing ingests, summarises or deletes.
- **Neon:** refusing queries (HTTP 402, transfer quota) until 2027-01-01 00:00 UTC. The data stays there.
  Snapshot `antes-de-now-prune-2026-12-22` was taken before deletion was switched on (restore never tested).
- **Cloudflare:** Worker `https://now-api.newsofworld.workers.dev` is deployed; D1 `now-snapshots` is empty.
  The only publish attempt failed (`PublishError`, probably the D1 token; not confirmed).
- **Netlify:** the front end is still up, pointing `/api` at Fly. No news is shown.
- **Never built at the pause:** the context graph and "how we got here", which was the point of the project.
  Since then a first version of context pages was built from reviewed JSON files, with no API or database
  (`docs/superpowers/plans/2026-12-29-context-mode.md`). It publishes nothing until a person has opened every
  link and a licence is chosen. It does not need anything above to be turned back on.

## Outside the repository (Javier)

- Disable the job in cron-job.org and revoke its GitHub token.
- Check Fly billing; destroy the app `newsofworld-api` if it costs anything.
- Optional: revoke the two Cloudflare tokens and the Gemini key.

## Before turning anything back on

1. **Delete the repository variable `NOW_PRUNE`** (or set `report`). Left as `delete`, the first cycle removes
   nearly everything: all the data will be more than 8 days old.
2. Rethink cost first. The limit that broke was Neon's 5 GB of transfer per month; storage (1 GiB) was next.
3. Re-enable the workflows (Actions tab) and recreate the cron and tokens.
4. Settle the feed terms on the database path: it does not read `news_use`, so the worker would store, and the
   API and D1 would serve, titles and extracts of the outlets the review marks `none`.
5. Purge the stored rows of the feeds removed in task 46: `un-news`, `xinhua-english`, `as-chile`, `times-of-israel`,
   `as-es`, `independent-world`, `who-news`. The worker fetches any row missing from the registry, and Xinhua's own
   articles would then count its wire twice. Follow "Removing a source that was already stored" in
   `docs/deployment.md`, and read finding I4 of `docs/reviews/retention-purge-review.md` first (a purge can make
   retention delete other outlets' stories).

## The new front end

The site no longer uses the API: it is one screen fed by static files, and its job is off (see "The static
site" in `docs/deployment.md`). Netlify rebuilds from `main` without news files, so after a merge that site
shows no news: decide whether to turn it off first. The `Workers Builds: newsofworld` check was already
failing on `main`.

## Unmerged work

- `task-35-t8`: Netlify pointing at the Worker. Only after a publish works.
- `task-42-43-design`: design of the status page and of related stories.

The repository holds code and documents only: no article data, no secrets, no service configuration.
