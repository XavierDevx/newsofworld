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
from urllib.parse import urlsplit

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

    def __init__(self, message: str, throttled: bool = False) -> None:
        super().__init__(message)
        self.throttled = throttled  # told to slow down: nothing more is asked in this run


@dataclass(frozen=True)
class Page:
    lang: str
    title: str
    intro: str
    item: str = ""  # the Wikidata item, the same in every language


@dataclass(frozen=True)
class Sentence:
    date: str  # YYYY, YYYY-MM or YYYY-MM-DD
    text: str
    refs: tuple[str, ...]
    year_assumed: bool = False  # the sentence has none: it was taken from the text before it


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
    topic: str = ""  # the list line it hangs from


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
                raise Refused(
                    f"{lang}.wikipedia.org answered {response.status_code}",
                    response.status_code == 429,
                )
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
    # MediaWiki reports most errors with status 200
    error = found.get("error")
    if error is not None:
        code = error.get("code") if isinstance(error, dict) else None
        if code != "missingtitle":
            raise Refused(
                f"{lang}.wikipedia.org: {str(code)[:40]}", code in ("ratelimited", "maxlag")
            )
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
                "prop": "extracts|pageprops",
                "ppprop": "wikibase_item",
                "exintro": "1",
                "explaintext": "1",
                "exlimit": "max",
            },
        )
        pages = found.get("query", {}).get("pages", [])
        if pages:
            ranked = sorted(pages, key=lambda p: p.get("index", 0))
            return [
                Page(
                    lang,
                    str(p["title"]),
                    str(p.get("extract", "")),
                    str(p.get("pageprops", {}).get("wikibase_item", "")),
                )
                for p in ranked
            ]
    return []


# ---- wikitext -------------------------------------------------------------

_ES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
_EN = "January February March April May June July August September October November December"
_MONTHS = {name.lower(): n % 12 + 1 for n, name in enumerate(f"{_ES} {_EN}".split())}
_MONTHS["setiembre"] = 9
# English months only with their capital: "12 may face charges" is not the 12th of May
_M = "(?i:" + "|".join([*_ES.split(), "setiembre"]) + ")|" + "|".join(_EN.split())
_DATES = [  # (pattern, group of day, month, year)
    (rf"\b(\d{{1,2}})(?:\.º|º)? de ({_M})\b(?: (?:de|del) (\d{{4}}))?", 1, 2, 3),
    (rf"\b(\d{{1,2}}) ({_M}),? (\d{{4}})", 1, 2, 3),
    (rf"\b({_M}) (\d{{1,2}}), (\d{{4}})", 2, 1, 3),
    (rf"\b(\d{{1,2}}) ({_M})\b", 1, 2, None),
    (rf"\b({_M}) (\d{{1,2}})\b", 2, 1, None),
    (rf"\b({_M})(?: de| of|,)? (\d{{4}})", None, 1, 2),
    (r"\b(?i:en|in|desde|since|durante|during) ((?:19|20)\d\d)\b", None, None, 1),
]
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")
# before a date, or opening it: the start of a span, not when the sentence happened
_SINCE = re.compile(r"(?i)\b(?:since|desde)(?: el)?\s*$")
_RANGE = re.compile(r"(?:19|20)\d\d\s*[-\u2013\u2014]")
_YEAR_LINE = re.compile(r"(?:19|20)\d\d")
_MARK = re.compile(r"⟦(\d+)⟧")
_LOST = "⟬⟭"  # where a template was that may have held words of the sentence
_REF = re.compile(
    r"<ref([^>/]*(?:/(?!>)[^>/]*)*)(?:/>|>(.*?)</ref>)", flags=re.DOTALL | re.IGNORECASE
)
_REF_NAME = re.compile(r"""name\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""")
_EXTERNAL = re.compile(r"\[(https?://[^\s\]]+)[^\]]*\]")
_ARCHIVES = frozenset(
    """archive.org web.archive.org archive.ph archive.today archive.is archive.li archive.md
    archive.vn archive.fo webcitation.org ghostarchive.org""".split()  # noqa: SIM905
)
# a full stop after these does not end a sentence
_ABBREVIATION = re.compile(
    r"\b(?:[A-ZÁÉÍÓÚ]|EE|UU|Mr|Mrs|Ms|Dr|Gen|Sen|Rep|Gov|Lt|Col|Sgt|Capt|Adm|Pres|St|Sr|Sra|Jr"
    r"|No|vs|Gral|Cnel)\.$"
)
# notes and marks: removing them leaves the sentence whole
_SILENT = frozenset(
    """sfn sfnp harvnb harv efn refn cn fact citation_needed clarify when who which by_whom
    dead_link failed_verification verification_needed better_source_needed update_inline
    page_needed as_of_? main see_also further short_description snd spaced_ndash ndash mdash nbsp
    webarchive""".split()  # noqa: SIM905
)


def _when(sentence: str, context_year: int | None) -> tuple[str, bool, bool] | None:
    """The date written first in a sentence, whether its year came from the context and whether it
    only starts a span ("since ..."); None when it has no date, no year to take, or an impossible one."""
    best: tuple[int, int, re.Match[str], int | None, int | None, int | None] | None = None
    for pattern, day, month, year in _DATES:
        found = re.search(pattern, sentence)
        if found and (best is None or (found.start(), -found.end()) < (best[0], best[1])):
            best = (found.start(), -found.end(), found, day, month, year)
    if best is None:
        return None
    _, _, found, day, month, year = best
    written = int(found[year]) if year and found[year] else None
    y = written or context_year
    if y is None:
        return None
    assumed = written is None
    since = bool(_SINCE.search(sentence[: found.start()])) or found[0].lower().startswith(
        ("since", "desde")
    )
    if month is None:
        return f"{y:04d}", assumed, since
    m = _MONTHS[found[month].lower()]
    if day is None:
        return f"{y:04d}-{m:02d}", assumed, since
    try:
        return dt.date(y, m, int(found[day])).isoformat(), assumed, since
    except ValueError:
        return None


def _one_year(text: str) -> int | None:
    """The year a title or heading is about; None when it names none, several or a range."""
    years = set(_YEAR.findall(text))
    return int(years.pop()) if len(years) == 1 and not _RANGE.search(text) else None


def _template(match: re.Match[str]) -> str:
    """The words a template shows, nothing for a note, `_LOST` for one not known."""
    name, *rest = match[1].split("|")
    key = "_".join(name.lower().split())
    words = [p.strip() for p in rest if "=" not in p]
    if key in _SILENT or key.startswith(("cite", "use_", "infobox")):
        return ""
    if words:
        if key in ("ill", "interlanguage_link", "nowrap", "abbr", "linktext", "as_written"):
            return words[0]
        if key in ("lang", "transliteration") or key.startswith("lang-"):
            return words[-1]
        if key in ("flag", "flagcountry"):
            return words[0]
        if key == "us$":
            return f"US${words[0]}"
        if key == "convert" and len(words) > 1:
            return f"{words[0]} {words[1]}"
    return _LOST


def _clean(text: str) -> str:
    """Wikitext to plain words: templates, tables, file links and markup out."""
    text = re.sub(r"&nbsp;|\{\{\s*nbsp\s*\}\}", " ", text)
    while True:  # templates and tables, innermost first
        text, n = re.subn(r"\{\{([^{}]*)\}\}", _template, text)
        text, tables = re.subn(r"\{\|(?:(?!\{\|).)*?\|\}", "", text, flags=re.DOTALL)
        if not n and not tables:
            break
    text = re.sub(
        r"\[\[(?:Archivo|File|Image|Imagen|Category|Categoría):(?:\[\[[^\]]*\]\]|[^\[\]])*\]\]",
        "",
        text,
    )
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)
    return re.sub(r"'{2,}|<[^<>]*>|\[https?://[^\]]*\]", "", text)


def _outside(url: str) -> bool:
    """A page someone published, not an archive's copy of one."""
    try:
        host = (urlsplit(url).hostname or "").removeprefix("www.")
    except ValueError:
        return False
    return bool(host) and host not in _ARCHIVES


def _links(body: str) -> list[str]:
    return [u for u in re.findall(r"https?://[^\s|}<\]]+", body) if _outside(u)]


def _split(line: str) -> list[str]:
    pieces: list[str] = []
    for piece in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿\"«“])", line):
        if pieces and _ABBREVIATION.search(_MARK.sub("", pieces[-1])):
            pieces[-1] += f" {piece}"
        else:
            pieces.append(piece)
    return pieces


def _sentences(wikitext: str, title: str = "") -> Iterator[Sentence]:
    """Every dated sentence of the prose that carries a reference."""
    text = re.sub(r"<!--.*?-->", "", wikitext, flags=re.DOTALL)
    # {{r|name}} is another way to reuse a reference
    text = re.sub(r"\{\{\s*r\s*\|([^|{}]+)\}\}", r'<ref name="\1" />', text)
    named: dict[str, list[str]] = {}
    refs: list[tuple[str | None, list[str]]] = []

    def keep(match: re.Match[str]) -> str:
        name = _REF_NAME.search(match[1] or "")
        key = next((g for g in name.groups() if g is not None), "").strip() if name else ""
        links = _links(match[2] or "")
        if key and match[2]:
            named[key] = links
        refs.append((key or None, links))
        return f"⟦{len(refs) - 1}⟧"

    text = _clean(_REF.sub(keep, text))
    # a reference written after the stop belongs to that sentence; never across a line break
    text = re.sub(r"([.!?])[ \t]*((?:⟦\d+⟧[ \t]*)+)", r"\2\1 ", text)
    # A date with no year takes the one written in its paragraph. Without one, the year the article
    # has reached, but only if the last date written agrees: after a passage about the past there are
    # two readings, and the sentence is dropped rather than guessed.
    today = dt.date.today().isoformat()
    titled = _one_year(title)
    reached = titled if titled and titled <= int(today[:4]) else None
    last = str(reached) if reached else ""  # the last date written: "YYYY", "YYYY-MM" or longer
    outside: list[tuple[int, int | None, str]] = []  # what held before each year heading
    for line in text.split("\n"):
        line = line.strip()
        if line.startswith("=") or _YEAR_LINE.fullmatch(line):
            level = len(line) - len(line.lstrip("=")) or 6
            while outside and outside[-1][0] >= level:
                _, reached, last = outside.pop()
            if _YEAR.search(line):
                outside.append((level, reached, last))
                year = _one_year(line)
                reached, last = (year, str(year)) if year else (reached, "")
            continue
        if not line or line[0] in "|!{}":
            continue
        here: int | None = None  # this paragraph's
        for sentence in _split(line.lstrip("*#:; ")):
            urls: list[str] = []
            for mark in _MARK.findall(sentence):
                key, links = refs[int(mark)]
                urls += links or named.get(key or "", [])
            clean = _MARK.sub("", sentence).strip()
            agreed = reached if reached and last.startswith(str(reached)) else None
            when = _when(clean, here or agreed)
            if not when:
                continue
            date, assumed, since = when
            # January after a December: probably the next year, which nobody wrote
            turned = (
                assumed and last[:4] == date[:4] and last[5:7] >= "11" and "01" <= date[5:7] <= "02"
            )
            if not assumed and not since and date <= today[: len(date)]:
                here, last = int(date[:4]), date
                # a date with a month moves the article forward, never back
                if len(date) > 4 and here >= (reached or here):
                    reached = here
            if urls and not turned and len(clean) > SENTENCE_MIN and _LOST not in clean:
                yield Sentence(date, clean, tuple(dict.fromkeys(urls)), assumed)


def _revision(lang: str, revid: object) -> str:
    return f"https://{lang}.wikipedia.org/w/index.php?oldid={int(str(revid))}"


def read(client: httpx.Client, limiter: DomainLimiter, page: Page) -> Article | None:
    """The article's dated, referenced sentences; None when there is no such page."""
    found = _api(
        client,
        limiter,
        page.lang,
        {"action": "parse", "page": page.title, "prop": "wikitext|revid", "redirects": "1"},
    )
    parsed = found.get("parse")
    if not isinstance(parsed, dict):
        return None
    try:
        url = _revision(page.lang, parsed["revid"])
        wikitext = str(parsed["wikitext"])
    except (KeyError, ValueError) as exc:
        raise Refused(f"{page.lang}.wikipedia.org: unexpected answer") from exc
    return Article(page.lang, page.title, url, tuple(_sentences(wikitext, page.title)))


# ---- current events portal -------------------------------------------------


def _day_title(date: dt.date) -> str:
    return f"Portal:Current events/{date.year} {_EN.split()[date.month - 1]} {date.day}"


def _entries(date: str, url: str, wikitext: str) -> Iterator[Entry]:
    """The list lines of a day page that cite an outside page, each with the line above it."""
    text = re.sub(r"<!--.*?-->", "", wikitext, flags=re.DOTALL)
    above: dict[int, str] = {}  # list depth -> the words of the last line at it
    for line in _REF.sub("", text).split("\n"):
        if not line.startswith("*"):
            above = {}
            continue
        depth = len(line) - len(line.lstrip("*"))
        refs = tuple(u for u in _EXTERNAL.findall(line) if _outside(u))
        words = " ".join(_clean(_EXTERNAL.sub("", line.lstrip("* "))).split())
        above = {d: w for d, w in above.items() if d < depth}
        topic = above[max(above)] if above else ""
        above[depth] = words
        if refs and words and _LOST not in words:
            yield Entry(date, words, refs, url, "" if _LOST in topic else topic)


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
            try:
                for page in body.get("query", {}).get("pages", []):
                    if page.get("title") in days and page.get("revisions"):
                        revision = page["revisions"][0]
                        found += _entries(
                            days[page["title"]],
                            _revision("en", revision["revid"]),
                            str(revision["slots"]["main"]["content"]),
                        )
            except (KeyError, TypeError, ValueError, AttributeError, IndexError) as exc:
                raise Refused("en.wikipedia.org: unexpected portal answer") from exc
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
    return [e for e in entries if wanted.search(e.text) or wanted.search(e.topic)]
