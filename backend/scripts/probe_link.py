"""Temporary probe: the real Interferencia feed through the fixed reader. Prints paths only."""

from urllib.parse import urlsplit

import httpx

from now.ingest import fetch_feed
from now.newsfeed import REGISTRY
from now.registry import load_registry

entry = next(e for e in load_registry(REGISTRY) if e.id == "interferencia")
with httpx.Client(timeout=30.0) as client:
    result = fetch_feed(entry, client, None)
    paths = [urlsplit(i.url).path for i in result.items]
    broken = [p for p in paths if "%3C" in p or "<" in p]
    print(f"RESULT {result.status} items={len(paths)} broken={len(broken)}")
    for item in result.items[:10]:
        code = client.get(item.url, follow_redirects=True).status_code
        print(f"RESULT {code} {urlsplit(item.url).path[:80]} markup_in_title={'<' in item.title}")
