"""Temporary: how much of the Cuba affair the current events portal holds in 2026."""

import datetime as dt, json, re, sys, time, urllib.parse, urllib.request, urllib.error

UA = {"User-Agent": "NOW-measurement/1.0 (one-off research script)"}


def get(url):
    for attempt in range(8):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                return r.read().decode()
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 7:
                raise
            wait = int(e.headers.get("retry-after") or 30)
            print("429, waiting", wait, flush=True)
            if wait > 120:
                raise
            time.sleep(wait + 5)


days = [dt.date(2026, 1, 1) + dt.timedelta(i) for i in range(364)]
title = {f"Portal:Current events/{d.year} {d:%B} {d.day}": d for d in days}
pages = {}
keys = list(title)
for i in range(0, len(keys), 50):
    q = urllib.parse.urlencode(
        {
            "action": "query",
            "format": "json",
            "formatversion": 2,
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
            "titles": "|".join(keys[i : i + 50]),
        }
    )
    cont = {}
    while True:
        j = json.loads(
            get(
                "https://en.wikipedia.org/w/api.php?"
                + q
                + ("&" + urllib.parse.urlencode(cont) if cont else "")
            )
        )
        for p in j["query"]["pages"]:
            if "revisions" in p:
                pages[title[p["title"]]] = p["revisions"][0]["slots"]["main"]["content"]
        if "continue" not in j:
            break
        cont = j["continue"]
        time.sleep(6)
    time.sleep(6)


def clean(l):
    n = len(re.findall(r"\[https?://", l))
    l = re.sub(r"\[https?://\S+ [^\]]*\]", "", l)
    l = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", l)
    return re.sub(r"^\*+", "", l).strip(), n


hits = []
for d in sorted(pages):
    for line in pages[d].splitlines():
        if line.startswith("*") and re.search(r"\bCuba", line):
            t, n = clean(line)
            if n:
                hits.append((d, t, n))
print("days read", len(pages), "| sourced Cuba entries", len(hits))
from collections import Counter

print("by month", dict(sorted(Counter(d.month for d, _, _ in hits).items())))
for d, t, n in hits:
    print("E", d, f"[{n}]", t[:150])
for label, a, b, pat in [
    ("29 Jan oil order", (1, 29), (1, 31), r"oil|tariff|executive order"),
    ("15-20 May Raul Castro case", (5, 14), (5, 22), r"Castro|indict"),
    ("17 May drone report", (5, 16), (5, 20), r"drone"),
    ("23 Dec exercises Guantanamo", (12, 22), (12, 25), r"Guant|exercise|drill"),
    ("25 Dec UN warning", (12, 24), (12, 27), r"United Nations|UN "),
]:
    m = [
        (d, t, n)
        for d, t, n in hits
        if dt.date(2026, *a) <= d <= dt.date(2026, *b) and re.search(pat, t, re.I)
    ]
    print(f"\n{label}: {len(m)}")
    [print("  ", d, f"[{n} src]", t[:170]) for d, t, n in m[:2]]
