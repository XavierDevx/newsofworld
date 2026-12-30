"""Read Wikipedia for the timeline drafts (design 2026-12-30): find an article about an affair,
and its dated and referenced sentences; read the current events portal.

Nothing read here is stored: the sentences live in memory during one run. A refusal ends the
matter (`Refused`): no retry and no way round it."""

import datetime as dt
import json
import re
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import httpx

from now.ingest import DomainLimiter
from now.netguard import ACCEPT_ENCODING, read_body

USER_AGENT = "NowDrafts/0.1 (+https://github.com/XavierDevx/newsofworld; noncommercial research)"
MAX_BYTES = 5_000_000
BATCH = 50  # the most titles one query takes
MAX_CONTINUES = 20  # a query that keeps saying "continue" is left there
SENTENCE_MIN = 30


class Refused(Exception):
    """Wikipedia could not be read: refused, failed or unreadable."""


@dataclass(frozen=True)
class Page:
    lang: str
    title: str
    intro: str


@dataclass(frozen=True)
class Sentence:
    date: str  # YYYY, YYYY-MM or YYYY-MM-DD
    text: str
    refs: tuple[str, ...]


@dataclass(frozen=True)
class Article:
    lang: str
    title: str
    url: str  # the revision that was read
    sentences: tuple[Sentence, ...]


@dataclass(frozen=True)
class Entry:
    date: str  # YYYY-MM-DD, the day the portal files it under
    text: str
    refs: tuple[str, ...]
    page_url: str


_STOP = frozenset(
    """the a an of in on at to for and or but with from by as is are was were be has have had will
    after over new says said how why what who its his her their this that not no más el la los las
    un una unos unas de del en y o que con por para al se su sus es son fue como tras sobre ante
    entre hasta desde pero ya lo le les este esta estos estas""".split()  # noqa: SIM905
)


def terms(titles: list[str]) -> list[str]:
    """Up to four words the titles of a group share, proper names first."""
    seen: Counter[str] = Counter()
    proper: set[str] = set()
    for title in titles:
        words = [w for w in re.findall(r"[^\W\d_][\w'’-]+", title) if w.lower() not in _STOP]
        seen.update({w.lower() for w in words})
        proper |= {w.lower() for w in words[1:] if w[0].isupper()}
    ranked = sorted(seen, key=lambda w: (-(seen[w] + (w in proper)), -len(w), w))
    return ranked[:4]


def _api(
    client: httpx.Client, limiter: DomainLimiter, lang: str, params: dict[str, str]
) -> dict[str, Any]:
    url = f"https://{lang}.wikipedia.org/w/api.php"
    query = {"format": "json", "formatversion": "2", **params}
    try:
        with (
            limiter.slot(url),
            client.stream(
                "GET",
                url,
                params=query,
                headers={"User-Agent": USER_AGENT, "Accept-Encoding": ACCEPT_ENCODING},
                timeout=30.0,
                follow_redirects=False,
            ) as response,
        ):
            if response.status_code != 200:
                raise Refused(f"{lang}.wikipedia.org answered {response.status_code}")
            body = read_body(
                response.iter_raw(),
                response.headers.get("content-encoding", ""),
                MAX_BYTES,
                time.monotonic() + 60.0,
            )
        found = json.loads(body)
    except Refused:
        raise
    except Exception as exc:  # network, size limit or not JSON: the message carries the type only
        raise Refused(f"{lang}.wikipedia.org: {type(exc).__name__}") from exc
    if not isinstance(found, dict):
        raise Refused(f"{lang}.wikipedia.org: unexpected answer")
    return found


def search(client: httpx.Client, limiter: DomainLimiter, lang: str, words: list[str]) -> list[Page]:
    """Up to five articles for the words, trying fewer of them until something answers."""
    for size in (4, 3, 2):
        if len(words) < 2:
            break
        found = _api(
            client,
            limiter,
            lang,
            {
                "action": "query",
                "generator": "search",
                "gsrsearch": " ".join(words[:size]),
                "gsrlimit": "5",
                "prop": "extracts",
                "exintro": "1",
                "explaintext": "1",
                "exlimit": "max",
            },
        )
        pages = found.get("query", {}).get("pages", [])
        if pages:
            ranked = sorted(pages, key=lambda p: p.get("index", 0))
            return [Page(lang, str(p["title"]), str(p.get("extract", ""))) for p in ranked]
    return []


# ---- wikitext -------------------------------------------------------------

_ES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
_EN = "January February March April May June July August September October November December"
_MONTHS = {name.lower(): n % 12 + 1 for n, name in enumerate(f"{_ES} {_EN}".split())}
_MONTHS["setiembre"] = 9
_M = "|".join(_MONTHS)
_DATES = [  # (pattern, group of day, month, year)
    (rf"(\d{{1,2}})(?:\.º|º)? de ({_M})(?: (?:de|del) (\d{{4}}))?", 1, 2, 3),
    (rf"(\d{{1,2}}) ({_M}),? (\d{{4}})", 1, 2, 3),
    (rf"({_M}) (\d{{1,2}}), (\d{{4}})", 2, 1, 3),
    (rf"(\d{{1,2}}) ({_M})\b", 1, 2, None),
    (rf"({_M})(?: de| of|,)? (\d{{4}})", None, 1, 2),
    (r"\b(?:en|in|desde|since|durante|during) ((?:19|20)\d\d)\b", None, None, 1),
]
_MARK = re.compile(r"⟦(\d+)⟧")
_REF = re.compile(
    r"<ref([^>/]*(?:/(?!>)[^>/]*)*)(?:/>|>(.*?)</ref>)", flags=re.DOTALL | re.IGNORECASE
)
_EXTERNAL = re.compile(r"\[(https?://[^\s\]]+)[^\]]*\]")


def _when(sentence: str, year_hint: int) -> str | None:
    """The first date of a sentence; None when it has none or the date does not exist."""
    for pattern, day, month, year in _DATES:
        found = re.search(pattern, sentence, re.IGNORECASE)
        if not found:
            continue
        y = int(found[year]) if year and found[year] else year_hint
        if month is None:
            return f"{y:04d}"
        m = _MONTHS[found[month].lower()]
        if day is None:
            return f"{y:04d}-{m:02d}"
        try:
            return dt.date(y, m, int(found[day])).isoformat()
        except ValueError:
            return None
    return None


def _clean(text: str) -> str:
    """Wikitext to plain words: templates, tables, file links and markup out."""
    text = re.sub(r"\{\{\s*convert\s*\|([^|{}]*)\|([^|{}]*)[^{}]*\}\}", r"\1 \2", text)
    while True:  # templates and tables, innermost first
        text, n = re.subn(r"\{\{[^{}]*\}\}|\{\|(?:(?!\{\|).)*?\|\}", "", text, flags=re.DOTALL)
        if not n:
            break
    text = re.sub(
        r"\[\[(?:Archivo|File|Image|Imagen|Category|Categoría):(?:\[\[[^\]]*\]\]|[^\[\]])*\]\]",
        "",
        text,
    )
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)
    return re.sub(r"'{2,}|<[^<>]*>|\[https?://[^\]]*\]", "", text)


def _links(body: str) -> list[str]:
    return [u for u in re.findall(r"https?://[^\s|}<\]]+", body) if "archive.org" not in u]


def _sentences(wikitext: str, year_hint: int) -> Iterator[Sentence]:
    """Every dated sentence of the prose that carries a reference."""
    text = re.sub(r"<!--.*?-->", "", wikitext, flags=re.DOTALL)
    named: dict[str, list[str]] = {}
    refs: list[tuple[str | None, list[str]]] = []

    def keep(match: re.Match[str]) -> str:
        name = re.search(r"name\s*=\s*[\"']?([^\"'/>]+)", match[1] or "")
        key = name[1].strip() if name else None
        links = _links(match[2] or "")
        if key and match[2]:
            named[key] = links
        refs.append((key, links))
        return f"⟦{len(refs) - 1}⟧"

    text = _clean(_REF.sub(keep, text))
    # a reference written after the stop belongs to that sentence; never across a line break
    text = re.sub(r"([.!?])[ \t]*((?:⟦\d+⟧[ \t]*)+)", r"\2\1 ", text)
    for line in text.split("\n"):
        line = line.strip()
        if not line or line[0] in "=|!{}":
            continue
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿\"«“])", line.lstrip("*#:; ")):
            urls: list[str] = []
            for mark in _MARK.findall(sentence):
                key, links = refs[int(mark)]
                urls += links or named.get(key or "", [])
            clean = _MARK.sub("", sentence).strip()
            date = _when(clean, year_hint)
            if date and urls and len(clean) > SENTENCE_MIN:
                yield Sentence(date, clean, tuple(dict.fromkeys(urls)))


def _revision(lang: str, revid: object) -> str:
    return f"https://{lang}.wikipedia.org/w/index.php?oldid={int(str(revid))}"


def read(
    client: httpx.Client, limiter: DomainLimiter, page: Page, year_hint: int
) -> Article | None:
    """The article's dated, referenced sentences; None when there is no such page. A date with no
    year takes `year_hint`."""
    found = _api(
        client,
        limiter,
        page.lang,
        {"action": "parse", "page": page.title, "prop": "wikitext|revid", "redirects": "1"},
    )
    parsed = found.get("parse")
    if not isinstance(parsed, dict):
        return None
    return Article(
        page.lang,
        page.title,
        _revision(page.lang, parsed["revid"]),
        tuple(_sentences(str(parsed["wikitext"]), year_hint)),
    )


# ---- current events portal -------------------------------------------------


def _day_title(date: dt.date) -> str:
    return f"Portal:Current events/{date.year} {_EN.split()[date.month - 1]} {date.day}"


def _entries(date: str, url: str, wikitext: str) -> Iterator[Entry]:
    """The list lines of a day page that cite an outside page."""
    text = re.sub(r"<!--.*?-->", "", wikitext, flags=re.DOTALL)
    for line in _REF.sub("", text).split("\n"):
        if not line.startswith("*"):
            continue
        refs = tuple(u for u in _EXTERNAL.findall(line) if "archive.org" not in u)
        words = " ".join(_clean(_EXTERNAL.sub("", line.lstrip("* "))).split())
        if refs and words:
            yield Entry(date, words, refs, url)


def portal(
    client: httpx.Client, limiter: DomainLimiter, first: dt.date, last: dt.date
) -> list[Entry]:
    """Every referenced entry of the English portal from `first` to `last`. The caller spaces the
    requests with its limiter."""
    days = {
        _day_title(day): day.isoformat()
        for day in (first + dt.timedelta(n) for n in range((last - first).days + 1))
    }
    titles = list(days)
    found: list[Entry] = []
    for start in range(0, len(titles), BATCH):
        params = {
            "action": "query",
            "prop": "revisions",
            "rvprop": "ids|content",
            "rvslots": "main",
            "titles": "|".join(titles[start : start + BATCH]),
        }
        more: dict[str, str] = {}
        for _ in range(MAX_CONTINUES):
            body = _api(client, limiter, "en", params | more)
            for page in body.get("query", {}).get("pages", []):
                if page.get("title") in days and page.get("revisions"):
                    revision = page["revisions"][0]
                    found += _entries(
                        days[page["title"]],
                        _revision("en", revision["revid"]),
                        str(revision["slots"]["main"]["content"]),
                    )
            if "continue" not in body:
                break
            more = {k: str(v) for k, v in body["continue"].items()}
    return found


def naming(entries: list[Entry], names: list[str]) -> list[Entry]:
    """The entries holding one of the names as a whole word."""
    if not names:
        return []
    wanted = re.compile(
        r"(?<!\w)(?:" + "|".join(re.escape(n) for n in names) + r")(?!\w)", re.IGNORECASE
    )
    return [e for e in entries if wanted.search(e.text)]
