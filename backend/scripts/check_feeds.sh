#!/usr/bin/env bash
# Check candidate feed URLs the way the worker asks for them (same User-Agent, gzip/deflate only,
# no redirects to other schemes). Run it from a normal computer: the build machine cannot reach
# the outlets. Usage: scripts/check_feeds.sh scripts/sports_candidates.txt
# Input: one "id url" per line (# comments allowed). Output: id, HTTP status, final scheme, kind.
set -u
UA="NOW-NewsOfWorld/0.1 (+https://github.com/XavierDevx; noncommercial reader)"
while read -r id url; do
  [[ -z "${id:-}" || "$id" == \#* ]] && continue
  tmp=$(mktemp)
  meta=$(curl -sL --max-time 30 -A "$UA" -H "Accept-Encoding: gzip, deflate" --compressed \
    -o "$tmp" -w "%{http_code} %{url_effective}" "$url") || meta="000 curl-failed"
  code=${meta%% *}; final=${meta#* }
  if head -c 2000 "$tmp" | grep -qiE "<rss|<feed|<rdf:RDF"; then kind=feed; else kind=NOT-A-FEED; fi
  scheme=${final%%:*}
  printf '%-22s %s  %-6s %s\n' "$id" "$code" "$scheme" "$kind"
  rm -f "$tmp"
done < "${1:?usage: check_feeds.sh candidates.txt}"
