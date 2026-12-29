# Source registry schema

File: `sources/sources.yaml`, list `sources`. Validated in CI by `now.registry.SourceEntry`.

| Field | Values | Notes |
|---|---|---|
| `id` | unique slug `[a-z0-9-]` | |
| `name`, `country`, `language` | text; ISO country or `INT`; ISO language | |
| `type` | agency, state, public, private, partisan, tabloid, independent, specialized | |
| `ownership` | text | who owns or funds it |
| `editorial_line` | descriptive text | no left-right score |
| `quality` | high, medium, low | |
| `provenance` | required text | where each label comes from |
| `access_policy` | link_only, reader_transient, reader_licensed | |
| `feed_url` | RSS or Atom URL | |
| `reader_hosts` | list of host names | required unless `access_policy` is `link_only`: reader mode only fetches pages on these hosts (or their subdomains), because a feed can link to sites whose terms nobody reviewed |
| `license_url` | URL | required if `access_policy` is `reader_licensed` |
| `category` | chile, mundo, tecnologia, salud, deporte, cine-tv, videojuegos, economia | filter of the news list, by the feed's own subject: a general Chilean outlet is chile, any other general feed mundo, science goes with salud |
| `news_use` | extract (default), title, none | what the news list shows, per the terms review |

Rules: start at `link_only`; move up to `reader_transient` only after reviewing the site's robots.txt and terms; `reader_licensed` only with an open license verified one by one.
