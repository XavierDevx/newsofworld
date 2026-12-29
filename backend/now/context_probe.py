"""Source test (Task 44, phase 2): what each source returns for a case with known antecedents.

Writes one JSON and one Markdown report per source: candidates (date, title, URL), which expected
antecedents were found, and errors. Response bodies are never kept. No database and no LLM.
`missing` is only written when the source covers the event's date and was searched completely.

    python -m now.context_probe CASE.json --out DIR [--source gdelt]

The reports hold third-party headlines: do not commit them.
"""

import argparse
import datetime as dt
import json
import re
import socket
import ssl
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote, urlsplit
from urllib.request import getproxies, proxy_bypass

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from now import netguard
from now.context import load_dossier, period
from now.ingest import DomainLimiter, _parse_retry_after
from now.netguard import (
    ACCEPT_ENCODING,
    BlockedAddress,
    BodyTimeout,
    BodyTooLarge,
    BodyUndecodable,
    assert_public_url,
    read_body,
)
from now.urls import canonicalize_url

USER_AGENT = (
    "NowContextProbe/0.1 (+https://github.com/XavierDevx/newsofworld; noncommercial research)"
)
SOURCES = ("gdelt", "wikidata", "wikipedia", "snifa")
GDELT_API = "https://api.gdeltproject.org/api/v2/doc/doc"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
SNIFA_URL = "https://snifa.sma.gob.cl/"
# the only hosts this tool asks: constants, never taken from a response or a case file
PROBE_HOSTS = (
    "api.gdeltproject.org",
    "www.wikidata.org",
    "es.wikipedia.org",
    "en.wikipedia.org",
    "snifa.sma.gob.cl",
)
GDELT_INTERVAL_S = 5.5  # the service asks for at most one request every 5 seconds
OTHER_INTERVAL_S = 1.0
GDELT_MAX_RECORDS = 250
GDELT_LANGS = {"es": "spanish", "en": "english"}
SEARCH_LIMIT = 10
EXTLINK_PAGES = 3  # continuations followed per Wikipedia page, 500 links each
MAX_FAILURES = 4  # network, 429 or 5xx failures in a row before a source is given up
RETRIES = 2
GDELT_BACKOFF_S = 60.0
OTHER_BACKOFF_S = 5.0
RATE_LIMIT_BACKOFF_S = (30.0, 90.0)  # a 429 that does not say how long to wait
MAX_WAIT_S = 300.0  # a longer Retry-After is not waited for
MAXLAG_S = "5"  # MediaWiki etiquette: refuse the request while the replicas lag
BUSY_CODES = ("maxlag", "cirrussearch-too-busy-error")  # MediaWiki: try again later
# the article search is said to reach back to 2017 and to take about 3 months per query
GDELT_FIRST_DAY = dt.date(2017, 1, 1)
GDELT_RECENT = dt.timedelta(days=92)
CONTROL_TERM = "Chile"
CONTROL_FIRST, CONTROL_LAST = dt.date(2017, 4, 1), dt.date(2017, 6, 30)
GDELT_CITATION = "Source: The GDELT Project, https://www.gdeltproject.org/"
REPOSITORY = Path(__file__).resolve().parents[2]
OLD = dt.timedelta(days=365)
LINK_NOTE = (
    "A `link` match says the source holds one of the event's evidence links. That link may be "
    "a later article that recalls the event, so it does not show the source surfaced it then."
)
MAX_BYTES = 5_000_000
DEADLINE_S = 30.0
NEARBY = dt.timedelta(days=3)
MAX_MATCHES = 10
TITLE_MAX = 300
WIKIDATA_DATES = {"P571": "inception", "P580": "start", "P582": "end", "P585": "point in time"}
LANGS: tuple[Literal["es", "en"], ...] = ("es", "en")


class Terms(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    es: list[str] = Field(min_length=1, max_length=5)
    en: list[str] = Field(min_length=1, max_length=5)


class _CaseFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z0-9-]+$")
    terms: Terms
    start: dt.date
    end: dt.date
    dossier: str | None = None

    @model_validator(mode="after")
    def _usable(self) -> "_CaseFile":
        if self.start > self.end:
            raise ValueError("start is after end")
        for term in [*self.terms.es, *self.terms.en]:
            if len(term.strip()) < 3 or '"' in term or "|" in term:
                raise ValueError("a term has 3 or more characters and no quotes or pipes")
        return self


@dataclass(frozen=True)
class Expected:
    id: str
    date: str
    urls: tuple[str, ...]
    role: Literal["chain", "rejected"]
    old: bool  # ended more than 12 months before the end of the case


@dataclass(frozen=True)
class Case:
    id: str
    terms: Terms
    start: dt.date
    end: dt.date
    expected: tuple[Expected, ...]


@dataclass(frozen=True)
class Candidate:
    date: str | None  # YYYY, YYYY-MM or YYYY-MM-DD; None when the source gives no event date
    title: str
    url: str


@dataclass
class Result:
    case: str
    source: str
    run_at: str
    requests: int = 0
    candidates: list[Candidate] = field(default_factory=list)
    expected: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, str]] = field(default_factory=list)
    truncated: list[str] = field(default_factory=list)
    empty: list[str] = field(default_factory=list)  # requests answered with no body at all
    undated: int = 0  # Wikidata items or significant events with no date
    citation: str | None = None
    reachability: dict[str, Any] | None = None


def load_case(path: Path) -> Case:
    """Raises OSError if a file cannot be read and ValueError if the case or dossier is invalid.

    Expected antecedents are the chain of the dossier (path relative to the case file); its
    rejected events, all dated, are added as checks of what a source retrieves."""
    raw = _CaseFile.model_validate_json(path.read_bytes())
    expected: tuple[Expected, ...] = ()
    if raw.dossier:
        dossier = load_dossier(path.parent / raw.dossier)
        events = {e.id: e for e in dossier.events}
        links = {e.id: e.url for e in dossier.evidence}
        rejected = sorted((r.event for r in dossier.rejected), key=lambda i: events[i].date)
        listed: list[tuple[str, Literal["chain", "rejected"]]] = [
            *((i, "chain") for i in dossier.chain),
            *((i, "rejected") for i in rejected),
        ]
        expected = tuple(
            Expected(
                i,
                events[i].date,
                tuple(links[ref] for ref in events[i].evidence),
                role,
                period(events[i].date)[1] < raw.end - OLD,
            )
            for i, role in listed
        )
    return Case(raw.id, raw.terms, raw.start, raw.end, expected)


class SourceError(Exception):
    """One request failed. The message never carries a response body beyond one short line."""

    def __init__(
        self,
        message: str,
        *,
        transient: bool = False,
        retry_after: float | None = None,
        empty: bool = False,
        failure: str = "network",
        rate_limited: bool = False,
    ) -> None:
        super().__init__(message)
        self.transient, self.retry_after = transient, retry_after
        self.empty, self.failure = empty, failure
        self.rate_limited = rate_limited


@dataclass(frozen=True)
class _Response:
    status: int
    kind: str
    headers: httpx.Headers
    body: bytes


def _text(value: object) -> str:
    cleaned = "".join(c if c.isprintable() else " " for c in str(value))
    return " ".join(cleaned.split())[:TITLE_MAX]


def _match_key(url: str) -> str | None:
    try:
        return canonicalize_url(url).replace("https://www.", "https://", 1)
    except ValueError:
        return None


def match_expected(
    case: Case, candidates: Iterable[Candidate], verdict: Callable[[Expected], str]
) -> list[dict[str, Any]]:
    """`link`: a candidate is one of the event's evidence links. `dated_nearby`: candidates are
    dated from the event to 3 days after it, which a person must read before it counts. With
    neither, the source says what that means (`verdict`)."""
    found = list(candidates)
    out = []
    for event in case.expected:
        wanted = {_match_key(u) for u in event.urls}
        matches = [c.url for c in found if _match_key(c.url) in wanted]
        status = "link"
        if not matches:
            first, last = period(event.date)
            for c in found:
                if c.date:
                    start, end = period(c.date)
                    if start >= first and end <= last + NEARBY:
                        matches.append(c.url)
            status = "dated_nearby" if matches else verdict(event)
        matches = list(dict.fromkeys(matches))
        out.append(
            {
                "id": event.id,
                "date": event.date,
                "role": event.role,
                "age": "old" if event.old else "recent",
                "status": status,
                "matches_total": len(matches),
                "matches": matches[:MAX_MATCHES],
            }
        )
    return out


def _is_tls(exc: BaseException | None) -> bool:
    while exc is not None:
        if isinstance(exc, ssl.SSLError) or "[SSL" in str(exc):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def _resolved_by_proxy(url: str) -> bool:
    """True for one of the probe's own hosts over https when a proxy takes the request: the
    proxy resolves the name, so there may be no local DNS to check it against."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    return (
        parts.scheme == "https"
        and host in PROBE_HOSTS
        and "https" in getproxies()
        and not proxy_bypass(host)
    )


class Probe:
    def __init__(
        self,
        client: httpx.Client,
        limiter: Callable[[float], DomainLimiter] = DomainLimiter,
        sleep: Callable[[float], None] = time.sleep,
        today: dt.date | None = None,
    ) -> None:
        self._client = client
        self._gdelt = limiter(GDELT_INTERVAL_S)
        self._other = limiter(OTHER_INTERVAL_S)
        self._sleep = sleep
        self.today = today or dt.date.today()
        self.sent = 0

    def _get(self, url: str, params: dict[str, str]) -> _Response:
        """One rate-limited GET, public addresses only, no redirects, bounded body."""
        limiter = self._gdelt if url == GDELT_API else self._other
        local_check = not _resolved_by_proxy(url)
        if local_check:
            try:
                # asked first so that a name that does not resolve is not reported as blocked
                netguard.getaddrinfo(httpx.URL(url).host)
            except (socket.gaierror, UnicodeError) as exc:
                raise SourceError("DNS failure", transient=True, failure="dns") from exc
        try:
            if local_check:
                assert_public_url(url)
            self.sent += 1
            with (
                limiter.slot(url),
                self._client.stream(
                    "GET",
                    url,
                    params=params or None,
                    headers={"User-Agent": USER_AGENT, "Accept-Encoding": ACCEPT_ENCODING},
                    timeout=20.0,
                    follow_redirects=False,
                ) as resp,
            ):
                body = read_body(
                    resp.iter_raw(),
                    resp.headers.get("content-encoding", ""),
                    MAX_BYTES,
                    time.monotonic() + DEADLINE_S,
                )
                kind = resp.headers.get("content-type", "").split(";")[0].strip().lower()
                return _Response(resp.status_code, kind, resp.headers, body)
        except BlockedAddress as exc:
            raise SourceError(f"blocked: {exc}", failure="blocked") from exc
        except BodyTooLarge as exc:
            raise SourceError("response too large") from exc
        except BodyTimeout as exc:
            raise SourceError("timeout", transient=True) from exc
        except BodyUndecodable as exc:
            raise SourceError("response body could not be decoded") from exc
        except httpx.ProxyError as exc:
            # a refusal by the network policy is final; anything else the proxy says is retried
            code = str(exc)[:3]
            if code in ("403", "407"):
                raise SourceError(f"refused by the proxy: {code}", failure="proxy") from exc
            raise SourceError("ProxyError", transient=True, failure="proxy") from exc
        except httpx.TransportError as exc:
            failure = "tls" if _is_tls(exc) else "network"
            raise SourceError(type(exc).__name__, transient=True, failure=failure) from exc
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            raise SourceError(type(exc).__name__) from exc

    def _parse(self, url: str, response: _Response) -> dict[str, Any]:
        status, kind = response.status, response.kind
        retry_after = _parse_retry_after(response.headers.get("retry-after"))
        try:
            # strict=False: a stray control character in a title must not lose the response
            data = json.loads(response.body, strict=False)
        except (ValueError, RecursionError):
            data = None
        error = data.get("error") if isinstance(data, dict) else None
        code = _text(error.get("code")) if isinstance(error, dict) else ""
        # the service's own error line is kept, never a page: GDELT labels some as HTML
        note = ""
        own = kind == "text/plain" or url == GDELT_API
        if data is None and own and b"<" not in response.body:
            text = response.body.decode("utf-8", errors="replace").strip()
            note = _text(text.split("\n")[0])[:120]
        suffix = f": {note}" if note else ""
        transient = status == 429 or status >= 500 or code in BUSY_CODES
        limited = status == 429
        if code:
            raise SourceError(
                f"API error: {code}",
                transient=transient,
                retry_after=retry_after,
                rate_limited=limited,
            )
        if status != 200:
            raise SourceError(
                f"HTTP {status}{suffix}",
                transient=transient,
                retry_after=retry_after,
                rate_limited=limited,
            )
        if not response.body.strip():
            raise SourceError("empty body", empty=True)
        if data is None:
            raise SourceError(
                f"not JSON{suffix}" if note else f"not JSON ({kind or 'no content type'})"
            )
        if not isinstance(data, dict):
            raise SourceError("unexpected response shape")
        return data

    def _json(self, url: str, params: dict[str, str]) -> dict[str, Any]:
        base = GDELT_BACKOFF_S if url == GDELT_API else OTHER_BACKOFF_S
        for attempt in range(RETRIES + 1):
            try:
                return self._parse(url, self._get(url, params))
            except SourceError as exc:
                if exc.retry_after is not None:
                    wait = max(exc.retry_after, OTHER_BACKOFF_S)
                elif exc.rate_limited:
                    wait = RATE_LIMIT_BACKOFF_S[min(attempt, 1)]
                else:
                    wait = base
                if not exc.transient or attempt == RETRIES or wait > MAX_WAIT_S:
                    raise
                self._sleep(wait)
        raise AssertionError("unreachable")

    def run(self, source: str, case: Case) -> Result:
        result = Result(case.id, source, dt.datetime.now(dt.UTC).isoformat(timespec="seconds"))
        before = self.sent
        verdict: Callable[[Expected], str] = lambda event: "not_checked"
        if source == "snifa":
            self._snifa(result)
        else:
            kinds = {"gdelt": _Gdelt, "wikidata": _Wikidata, "wikipedia": _Wikipedia}
            runner = kinds[source](self, result)
            runner.run(case)
            verdict = runner.verdict
        result.requests = self.sent - before
        result.candidates = list(dict.fromkeys(result.candidates))
        result.candidates.sort(key=lambda c: (c.date is None, c.date or "", c.url))
        result.expected = match_expected(case, result.candidates, verdict)
        return result

    def _snifa(self, result: Result) -> None:
        """Its interface is unknown, so only the home page is asked for and its body dropped."""
        try:
            response = self._get(SNIFA_URL, {})
        except SourceError as exc:
            result.reachability = {"reached": False, "failure": exc.failure}
            result.errors.append({"request": "home page", "error": str(exc)})
            return
        result.reachability = {
            "reached": True,
            "status": response.status,
            "content_type": response.kind,
        }
        location = response.headers.get("location")
        if 300 <= response.status < 400 and location:
            try:
                # the host only: a redirect can carry tokens in its path or query
                host = httpx.URL(SNIFA_URL).join(location).host
            except httpx.InvalidURL:
                host = "unreadable"
            result.reachability["redirect_host"] = _text(host)


_BAD_SHAPE = (AttributeError, IndexError, KeyError, TypeError, ValueError)


def _list(value: object) -> list[Any]:
    if not isinstance(value, list):
        raise TypeError("not a list")
    return value


def _records(data: object, *keys: str) -> list[Any]:
    """The list (or the items of the object) at `keys`; empty if a key is absent."""
    for key in keys:
        if not isinstance(data, dict):
            raise TypeError("not an object")
        if key not in data:
            return []
        data = data[key]
    return list(data.items()) if isinstance(data, dict) else _list(data)


class _Source:
    def __init__(self, probe: Probe, result: Result) -> None:
        self.probe, self.result = probe, result
        self.failures = 0
        self.skipped = 0

    def ask(self, label: str, url: str, params: dict[str, str]) -> dict[str, Any] | None:
        if self.failures >= MAX_FAILURES:
            self.skipped += 1
            return None
        try:
            data = self.probe._json(url, params)
        except SourceError as exc:
            if exc.transient:
                self.failures += 1
            if exc.empty:
                self.result.empty.append(label)
            else:
                self.result.errors.append({"request": label, "error": str(exc)})
            return None
        self.failures = 0
        return data

    def fail(self, label: str, message: str) -> None:
        self.result.errors.append({"request": label, "error": message})

    def read(
        self, label: str, data: object, keys: tuple[str, ...], one: Callable[[Any], None]
    ) -> bool:
        """Handles each record of a response; a bad one is skipped and counted. True if all
        of them were read."""
        try:
            records = _records(data, *keys)
        except _BAD_SHAPE:
            self.fail(label, "unexpected response shape")
            return False
        bad = 0
        for record in records:
            try:
                one(record)
            except _BAD_SHAPE:
                bad += 1
        if bad:
            self.fail(label, f"{bad} bad records skipped")
        return not bad

    def try_add(self, label: str, date: str | None, title: str, url: str) -> None:
        try:
            self.add(date, title, url)
        except _BAD_SHAPE:
            self.fail(label, "1 bad records skipped")

    def add(self, date: str | None, title: object, url: object) -> None:
        if not isinstance(url, str) or not url.isprintable():
            raise ValueError("unusable link")
        if not url.startswith(("https://", "http://")):
            raise ValueError("unusable link")
        httpx.URL(url)
        if date:
            period(date)  # refuses a day that does not exist
        self.result.candidates.append(Candidate(date, _text(title or ""), url))

    def run(self, case: Case) -> None:
        try:
            self.search(case)
        except Exception as exc:  # noqa: BLE001 - one source must not take the others
            self.fail("source", f"stopped: {type(exc).__name__}")
        if self.skipped:
            self.fail("stopped", f"{self.skipped} requests not made")

    def incomplete(self) -> bool:
        return bool(self.result.errors or self.result.empty)

    def search(self, case: Case) -> None:
        raise NotImplementedError

    def verdict(self, event: Expected) -> str:
        """What it means that this source matched nothing for the event."""
        raise NotImplementedError


def _quarters(first: dt.date, last: dt.date) -> list[tuple[dt.date, dt.date]]:
    """Calendar quarters cut to the range, newest first."""
    out = []
    end = last
    while end >= first:
        start = dt.date(end.year, (end.month - 1) // 3 * 3 + 1, 1)
        out.append((max(start, first), end))
        end = start - dt.timedelta(days=1)
    return out


class _Gdelt(_Source):
    def __init__(self, probe: Probe, result: Result) -> None:
        super().__init__(probe, result)
        result.citation = GDELT_CITATION
        self.first = GDELT_FIRST_DAY
        self.last = GDELT_FIRST_DAY
        self.archive_seen = False  # an old quarter was shown to return articles
        self.slices: list[tuple[dt.date, dt.date, bool]] = []  # first day, last day, complete

    def params(self, query: str, first: dt.date, last: dt.date) -> dict[str, str]:
        return {
            "query": query,
            "mode": "artlist",
            "format": "json",
            "maxrecords": str(GDELT_MAX_RECORDS),
            "sort": "hybridrel",
            "startdatetime": f"{first:%Y%m%d}000000",
            "enddatetime": f"{last:%Y%m%d}235959",
        }

    def control(self) -> bool:
        """Asks an old quarter for a term that must be there. False if it came back empty."""
        label = f"control {CONTROL_FIRST.year} Q2"
        query = f"{CONTROL_TERM} sourcelang:english"
        data = self.ask(label, GDELT_API, self.params(query, CONTROL_FIRST, CONTROL_LAST))
        if data is None:
            return True
        articles = data.get("articles", [])
        if not isinstance(articles, list):
            self.fail(label, "unexpected response shape")
        elif not articles:
            self.fail(label, "archive not searchable")
            return False
        else:
            self.archive_seen = True
        return True

    def search(self, case: Case) -> None:
        self.first = max(case.start, GDELT_FIRST_DAY)
        self.last = case.end
        if not self.control():
            self.first = max(self.first, self.probe.today - GDELT_RECENT)
        # GDELT searches its English translation of every article: English terms for both
        terms = " OR ".join(f'"{t}"' for t in case.terms.en)
        if len(case.terms.en) > 1:
            terms = f"({terms})"
        for first, last in _quarters(self.first, self.last):
            complete = True
            for lang in LANGS:
                label = f"{lang} {first}..{last}"
                query = f"{terms} sourcelang:{GDELT_LANGS[lang]}"
                data = self.ask(label, GDELT_API, self.params(query, first, last))
                complete = data is not None and self.slice(label, data) and complete
            self.slices.append((first, last, complete))

    def slice(self, label: str, data: dict[str, Any]) -> bool:
        def article(a: Any) -> None:
            seen = re.match(r"(\d{4})(\d{2})(\d{2})T", str(a.get("seendate", "")))
            # the day GDELT saw the article, which is not the day of the event
            self.add("-".join(seen.groups()) if seen else None, a.get("title"), a["url"])

        complete = self.read(label, data, ("articles",), article)
        articles = data.get("articles", [])
        if isinstance(articles, list) and len(articles) >= GDELT_MAX_RECORDS:
            self.result.truncated.append(label)
            return False
        return complete

    def verdict(self, event: Expected) -> str:
        first, last = period(event.date)
        if first < self.first or first > self.last:
            return "out_of_coverage"
        end = min(last + NEARBY, self.last)
        if not self.archive_seen and first < self.probe.today - GDELT_RECENT:
            return "unknown"
        covering = [done for a, b, done in self.slices if a <= end and b >= first]
        return "missing" if covering and all(covering) else "unknown"


def _wikidata_date(snak: dict[str, Any]) -> str | None:
    value = snak.get("datavalue", {}).get("value")
    if not isinstance(value, dict):
        return None
    match = re.match(r"\+(\d{4})-(\d{2})-(\d{2})T", str(value.get("time", "")))
    length = {9: 1, 10: 2, 11: 3}.get(value.get("precision", 0))
    if not match or not length:
        return None
    return "-".join(match.groups()[:length])


def _statements(claims: dict[str, Any], prop: str) -> list[Any]:
    return [c for c in _list(claims.get(prop, [])) if c.get("rank") != "deprecated"]


def _label(entity: object, fallback: str) -> str:
    try:
        labels = entity["labels"]  # type: ignore[index]
        return str((labels.get("es") or labels["en"])["value"])
    except _BAD_SHAPE:
        return fallback


class _Wikidata(_Source):
    """Items found by name, their own dates and their `significant event` (P793) statements.

    No `maxlag` here: Wikidata counts the lag of its query service in it and refused these reads."""

    def entities(self, ids: list[str], props: str, one: Callable[[Any], None]) -> None:
        for n in range(0, len(ids), 50):
            label = f"entities {n // 50 + 1} ({props})"
            data = self.ask(
                label,
                WIKIDATA_API,
                {
                    "action": "wbgetentities",
                    "ids": "|".join(ids[n : n + 50]),
                    "props": props,
                    "languages": "es|en",
                    "format": "json",
                },
            )
            if data is not None:
                self.read(label, data, ("entities",), one)

    def search(self, case: Case) -> None:
        ids: list[str] = []
        for lang in LANGS:
            for term in getattr(case.terms, lang):
                label = f"search {lang} {term}"
                data = self.ask(
                    label,
                    WIKIDATA_API,
                    {
                        "action": "wbsearchentities",
                        "search": term,
                        "language": lang,
                        "type": "item",
                        "limit": str(SEARCH_LIMIT),
                        "format": "json",
                    },
                )
                if data is None:
                    continue
                if "search-continue" in data:
                    self.result.truncated.append(label)
                self.read(label, data, ("search",), lambda hit: ids.append(str(hit["id"])))

        events: list[tuple[str | None, str, str, str]] = []

        def item(pair: tuple[str, Any]) -> None:
            qid, entity = pair
            name, url = _label(entity, qid), f"https://www.wikidata.org/wiki/{qid}"
            claims = entity.get("claims", {})
            self.add(None, name, url)
            dated = False
            for prop, what in WIKIDATA_DATES.items():
                for claim in _statements(claims, prop):
                    date = _wikidata_date(claim.get("mainsnak", {}))
                    if date:
                        self.add(date, f"{name} ({what})", url)
                        dated = True
            for claim in _statements(claims, "P793"):
                value = claim.get("mainsnak", {}).get("datavalue", {}).get("value", {})
                qualifiers = claim.get("qualifiers", {})
                snaks = qualifiers.get("P585") or qualifiers.get("P580") or []
                date = _wikidata_date(snaks[0]) if snaks else None
                if date:
                    dated = True
                else:
                    self.result.undated += 1
                if "id" in value:
                    events.append((date, name, str(value["id"]), url))
            if not dated:
                self.result.undated += 1

        self.entities(list(dict.fromkeys(ids)), "labels|claims", item)
        labels: dict[str, Any] = {}

        def keep(pair: tuple[str, Any]) -> None:
            labels[pair[0]] = pair[1]

        self.entities(list(dict.fromkeys(e[2] for e in events)), "labels", keep)
        for date, name, event_id, url in events:
            title = f"{name}: {_label(labels.get(event_id), event_id)}"
            self.try_add(f"event {event_id}", date, title, url)

    def verdict(self, event: Expected) -> str:
        if self.incomplete() or self.result.truncated:
            return "unknown"
        # an undated item could be the event: a person has to look
        return "undated" if self.result.undated else "missing"


class _Wikipedia(_Source):
    """Pages found by search and the external links each one cites. No snippet or page text is
    read into the report; a page's last-edit time is not an event date, so there are no dates."""

    def search(self, case: Case) -> None:
        for lang in LANGS:
            api = f"https://{lang}.wikipedia.org/w/api.php"
            base = {"action": "query", "format": "json", "formatversion": "2", "maxlag": MAXLAG_S}
            titles: list[str] = []
            for term in getattr(case.terms, lang):
                self.find(f"search {lang} {term}", api, base, term, titles)
            for title in dict.fromkeys(titles):
                page = f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
                self.try_add(f"page {lang}", None, title, page)
                self.links(f"links {lang} {_text(title)}", api, base, title)

    def find(
        self, label: str, api: str, base: dict[str, str], term: str, titles: list[str]
    ) -> None:
        params = base | {"list": "search", "srsearch": f'"{term}"', "srlimit": str(SEARCH_LIMIT)}
        data = self.ask(label, api, params)
        if data is None:
            return
        if "continue" in data:
            self.result.truncated.append(label)
        self.read(label, data, ("query", "search"), lambda hit: titles.append(str(hit["title"])))

    def links(self, label: str, api: str, base: dict[str, str], title: str) -> None:
        def link(entry: Any) -> None:
            url = entry["url"]
            url = f"https:{url}" if url.startswith("//") else url
            # a page may cite other schemes (ftp, mailto): not an error, just not a candidate
            if url.startswith(("https://", "http://")):
                self.add(None, f"link cited by: {title}", url)

        more: dict[str, str] = {}
        for _ in range(EXTLINK_PAGES):
            params = base | {"prop": "extlinks", "titles": title, "ellimit": "max"} | more
            data = self.ask(label, api, params)
            if data is None:
                return
            try:
                links = [
                    entry
                    for page in _records(data, "query", "pages")
                    for entry in _records(page, "extlinks")
                ]
                more = {k: str(v) for k, v in data.get("continue", {}).items()}
            except _BAD_SHAPE:
                self.fail(label, "unexpected response shape")
                return
            self.read(label, {"links": links}, ("links",), link)
            if not more:
                return
        self.result.truncated.append(label)

    def verdict(self, event: Expected) -> str:
        # no dates, so it can never show that an event is absent
        return "unknown" if self.incomplete() else "no_shared_link"


def _md(value: str) -> str:
    return re.sub(r"([\\`*_\[\]<>|])", r"\\\1", value)


def _md_url(url: str) -> str:
    return "<" + quote(url, safe=":/?#[]@!$&'()*+,;=%-._~") + ">"


def render_report(r: Result) -> str:
    out = [
        f"# {r.source}: {r.case}",
        "",
        f"Run at {r.run_at}. Requests: {r.requests}. Candidates: {len(r.candidates)}.",
    ]
    if r.reachability is not None:
        out += ["", "## Reachability", ""]
        out.append(", ".join(f"{k}: {_md(str(v))}" for k, v in r.reachability.items()))
        out.append("Only the home page was requested. No interface was searched or assumed.")
    groups = [
        ("Older antecedents (more than 12 months before the end of the range)", "chain", "old"),
        ("Recent antecedents", "chain", "recent"),
        ("Retrieval checks (events the dossier rejected, not antecedents)", "rejected", None),
    ]
    out += [
        "",
        LINK_NOTE,
    ]
    for heading, role, age in groups:
        out += ["", f"## {heading}", "", "| Event | Date | Status | Matches | Links |"]
        out.append("|---|---|---|---|---|")
        for e in r.expected:
            if e["role"] != role or (age and e["age"] != age):
                continue
            links = " ".join(_md_url(u) for u in e["matches"])
            out.append(
                f"| {_md(e['id'])} | {e['date']} | {e['status']} | {e['matches_total']} | {links} |"
            )
    out += ["", "## Errors", ""]
    out += [f"- {_md(e['request'])}: {_md(e['error'])}" for e in r.errors] or ["None."]
    if r.truncated:
        out += ["", "## Cut at the result limit", ""]
        out += [f"- {_md(label)}" for label in r.truncated]
    if r.empty:
        out += ["", "## Answered with an empty body", ""]
        out += [f"- {_md(label)}" for label in r.empty]
    if r.undated:
        out += ["", f"Items or significant events with no date: {r.undated}."]
    out += ["", "## Candidates", "", "| Date | Title | URL |", "|---|---|---|"]
    out += [f"| {c.date or ''} | {_md(c.title)} | {_md_url(c.url)} |" for c in r.candidates]
    if r.citation:
        out += ["", r.citation]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None, probe: Probe | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m now.context_probe", description="Test sources against a case."
    )
    parser.add_argument("case", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="directory for the reports")
    parser.add_argument("--source", choices=SOURCES, action="append", help="default: all")
    args = parser.parse_args(argv)
    if args.out.resolve().is_relative_to(REPOSITORY):
        print("error: --out is inside the repository: reports hold headlines", file=sys.stderr)
        return 2
    try:
        case = load_case(args.case)
        args.out.mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError) as exc:
        reason = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
        print(_text(f"error: {args.case}: {reason}"), file=sys.stderr)
        return 2
    with httpx.Client() as client:
        runner = probe or Probe(client)
        for source in dict.fromkeys(args.source or SOURCES):
            result = runner.run(source, case)
            stem = args.out / f"{case.id}-{source}"
            stem.with_suffix(".json").write_text(
                json.dumps(asdict(result), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            stem.with_suffix(".md").write_text(render_report(result), encoding="utf-8")
            counts = []
            for name, role, age in (
                ("older", "chain", "old"),
                ("recent", "chain", "recent"),
                ("checks", "rejected", None),
            ):
                group = [
                    e
                    for e in result.expected
                    if e["role"] == role and (age is None or e["age"] == age)
                ]
                link = sum(e["status"] == "link" for e in group)
                nearby = sum(e["status"] == "dated_nearby" for e in group)
                counts.append(f"{name} {link}+{nearby}/{len(group)}")
            print(
                f"{source}: {len(result.candidates)} candidates, {len(result.errors)} errors; "
                f"by link + dated nearby: {', '.join(counts)}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
