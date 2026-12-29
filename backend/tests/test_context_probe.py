"""Source test (Task 44, phase 2). Offline: every response here is INVENTED, shaped like the
documented API responses as remembered. None was recorded from the real services."""

import datetime as dt
import itertools
import json
import socket
import ssl
from pathlib import Path
from typing import Any

import httpx
import pytest

from now import netguard
from now.context_probe import (
    PROBE_HOSTS,
    SOURCES,
    USER_AGENT,
    Candidate,
    Probe,
    SourceError,
    load_case,
    main,
    match_expected,
    render_report,
)
from now.ingest import DomainLimiter

CASE = Path(__file__).parent / "fixtures" / "context" / "los-bronces-2026.case.json"
EVIDENCE_2024 = (
    "https://www.business-humanrights.org/en/latest-news/chile-environmental-regulator-filed-four-"
    "charges-against-los-bronces-for-noncompliance-with-environmental-permit"
)
PROSE = "PAGE-PROSE-THAT-MUST-NOT-BE-STORED"
OLD = {"url": "https://news.example/control", "title": "c", "seendate": "20170501T000000Z"}


@pytest.fixture(autouse=True)
def public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("HTTPS_PROXY", "https_proxy", "NO_PROXY", "no_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(netguard, "getaddrinfo", lambda host: [(2, 1, 6, "", ("93.184.216.34", 0))])


def time_value(time: str, precision: int) -> dict[str, Any]:
    return {"datavalue": {"type": "time", "value": {"time": time, "precision": precision}}}


def respond(request: httpx.Request) -> httpx.Response:
    host, params = request.url.host, request.url.params
    if host == "api.gdeltproject.org":
        if params["query"].startswith("Chile "):
            return httpx.Response(200, json={"articles": [OLD]})
        if params["startdatetime"].startswith("202410") and "spanish" in params["query"]:
            article = {
                "url": "https://news.example/a",
                "title": "Invented  headline\nabout Los Bronces",
                "seendate": "20241221T123000Z",
                "domain": "news.example",
                "language": "Spanish",
                "sourcecountry": "Chile",
            }
            return httpx.Response(200, json={"articles": [article]})
        return httpx.Response(200, json={})
    if host == "www.wikidata.org":
        if params["action"] == "wbsearchentities":
            return httpx.Response(200, json={"search": [{"id": "Q1", "description": PROSE}]})
        if params["ids"] == "Q2":
            return httpx.Response(
                200, json={"entities": {"Q2": {"labels": {"es": {"value": "Multa"}}}}}
            )
        claim = {
            "mainsnak": {"datavalue": {"type": "wikibase-entityid", "value": {"id": "Q2"}}},
            "qualifiers": {"P585": [time_value("+2015-05-05T00:00:00Z", 11)]},
        }
        entity = {
            "labels": {"es": {"value": "Mina Los Bronces"}},
            "claims": {
                "P571": [{"mainsnak": time_value("+1867-00-00T00:00:00Z", 9)}],
                "P793": [claim],
            },
        }
        return httpx.Response(200, json={"entities": {"Q1": entity}})
    if host.endswith("wikipedia.org"):
        if params.get("list") == "search":
            hit = {"title": "Los Bronces", "snippet": PROSE, "timestamp": "2026-01-01T00:00:00Z"}
            return httpx.Response(200, json={"query": {"search": [hit]}})
        links = [{"url": EVIDENCE_2024 + "/?utm_source=x"}, {"url": "//other.example/b"}]
        return httpx.Response(
            200, json={"query": {"pages": [{"title": "Los Bronces", "extlinks": links}]}}
        )
    assert host == "snifa.sma.gob.cl"
    return httpx.Response(200, html=f"<html><body>{PROSE}</body></html>")


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sent: list[tuple[str, float]] = []

    def sleep(self, seconds: float) -> None:
        self.now += seconds


TODAY = dt.date(2026, 12, 28)


def probe(handler: Any = respond) -> tuple[Probe, Clock, list[httpx.Request]]:
    clock = Clock()
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        clock.sent.append((request.url.host, clock.now))
        response: httpx.Response = handler(request)
        return response

    client = httpx.Client(transport=httpx.MockTransport(record))

    def limiter(interval: float) -> DomainLimiter:
        return DomainLimiter(interval, clock=lambda: clock.now, sleep=clock.sleep)

    return Probe(client, limiter, sleep=clock.sleep, today=TODAY), clock, seen


def test_case_takes_chain_events_and_dated_rejected_ones_from_the_dossier() -> None:
    case = load_case(CASE)
    chain = [e for e in case.expected if e.role == "chain"]
    assert [e.date for e in chain][:3] == ["2007-11-26", "2015-05-05", "2024-12-20"]
    assert len(chain) == 5
    assert EVIDENCE_2024 in chain[2].urls
    assert [e.id for e in case.expected if e.role == "rejected"] == [
        "permit-2023",
        "joint-plan-2026",
        "ceo-questioned-2026",
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"id": "../x"},
        {"terms": {"es": [], "en": ["x y"]}},
        {"terms": {"es": ['a "b"'], "en": ["abc"]}},
        {"start": "2026-12-28", "end": "2015-01-01"},
        {"extra": 1},
    ],
)
def test_invalid_case_is_refused(tmp_path: Path, change: dict[str, Any]) -> None:
    data = json.loads(CASE.read_text()) | {"dossier": None} | change
    path = tmp_path / "case.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_case(path)


def window(request: httpx.Request) -> tuple[dt.date, dt.date]:
    first, last = (request.url.params[k][:8] for k in ("startdatetime", "enddatetime"))
    return (
        dt.datetime.strptime(first, "%Y%m%d").date(),
        dt.datetime.strptime(last, "%Y%m%d").date(),
    )


def test_gdelt_sends_a_control_then_quarters_from_2017_newest_first() -> None:
    p, clock, seen = probe()
    result = p.run("gdelt", load_case(CASE))
    control, slices = seen[0], seen[1:]
    assert control.url.params["query"] == "Chile sourcelang:english"
    assert window(control) == (dt.date(2017, 4, 1), dt.date(2017, 6, 30))
    assert len(slices) == 80  # 40 quarters, 2 source languages
    assert window(slices[0]) == (dt.date(2026, 10, 1), dt.date(2026, 12, 28))
    assert window(slices[-1]) == (dt.date(2017, 1, 1), dt.date(2017, 3, 31))
    assert all((last - first).days <= 92 for first, last in map(window, seen))
    english = '("Los Bronces" OR "Anglo American Sur") sourcelang:'
    assert {r.url.params["query"] for r in slices} == {english + "spanish", english + "english"}
    times = [t for _, t in clock.sent]
    assert all(b - a >= 5 for a, b in itertools.pairwise(times))
    assert (
        Candidate("2024-12-21", "Invented headline about Los Bronces", "https://news.example/a")
        in result.candidates
    )
    assert result.errors == []
    assert str(result.citation).endswith("https://www.gdeltproject.org/")


def test_gdelt_queries_use_the_english_terms(tmp_path: Path) -> None:
    data = json.loads(CASE.read_text()) | {"dossier": None}
    data["terms"] = {"es": ["palabra"], "en": ["word"]}
    path = tmp_path / "c.json"
    path.write_text(json.dumps(data))
    p, _, seen = probe()
    p.run("gdelt", load_case(path))
    assert {r.url.params["query"].split()[0] for r in seen[1:]} == {'"word"'}


def statuses(result: Any) -> dict[str, str]:
    return {m["id"]: m["status"] for m in result.expected}


def test_gdelt_verdicts_by_coverage() -> None:
    p, _, _ = probe()
    found = statuses(p.run("gdelt", load_case(CASE)))
    assert found["sma-sanction-2015"] == "out_of_coverage"
    assert found["sma-charges-2024"] == "dated_nearby"
    assert found["first-discharge-2026"] == "missing"


def test_completeness_is_judged_per_event() -> None:
    def fail_2023(request: httpx.Request) -> httpx.Response:
        if request.url.params["startdatetime"].startswith("202304"):
            return httpx.Response(400, text="bad")
        response: httpx.Response = respond(request)
        return response

    p, _, _ = probe(fail_2023)
    found = statuses(p.run("gdelt", load_case(CASE)))
    assert found["permit-2023"] == "unknown"
    assert found["first-discharge-2026"] == "missing"


def test_an_archive_that_is_not_searchable_leaves_only_recent_months() -> None:
    p, _, seen = probe(lambda r: httpx.Response(200, json={}))
    result = p.run("gdelt", load_case(CASE))
    assert result.errors[0]["error"] == "archive not searchable"
    assert min(window(r)[0] for r in seen[1:]) == TODAY - dt.timedelta(days=92)
    found = statuses(result)
    assert found["sma-charges-2024"] == "out_of_coverage"
    assert found["first-discharge-2026"] == "missing"


def test_a_failed_control_does_not_allow_missing_for_old_events() -> None:
    def fail_control(request: httpx.Request) -> httpx.Response:
        if request.url.params["query"].startswith("Chile "):
            return httpx.Response(400, text="no")
        return httpx.Response(200, json={})

    p, _, _ = probe(fail_control)
    found = statuses(p.run("gdelt", load_case(CASE)))
    assert found["permit-2023"] == "unknown"
    assert found["first-discharge-2026"] == "missing"


def test_every_request_identifies_the_project_without_an_email() -> None:
    p, _, seen = probe()
    for source in SOURCES:
        p.run(source, load_case(CASE))
    assert {r.headers["user-agent"] for r in seen} == {USER_AGENT}
    assert "https://github.com/XavierDevx/newsofworld" in USER_AGENT
    assert "@" not in USER_AGENT
    assert {r.url.scheme for r in seen} == {"https"}


def test_wikidata_reports_dates_at_their_precision() -> None:
    p, _, _ = probe()
    result = p.run("wikidata", load_case(CASE))
    url = "https://www.wikidata.org/wiki/Q1"
    assert Candidate("1867", "Mina Los Bronces (inception)", url) in result.candidates
    assert Candidate("2015-05-05", "Mina Los Bronces: Multa", url) in result.candidates
    assert result.errors == []
    assert statuses(result)["sma-sanction-2015"] == "dated_nearby"
    assert statuses(result)["first-discharge-2026"] == "missing"


def entity_service(claims: dict[str, Any], extra: dict[str, Any] | None = None) -> Any:
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.params["action"] == "wbsearchentities":
            return httpx.Response(200, json={"search": [{"id": "Q1"}]} | (extra or {}))
        return httpx.Response(200, json={"entities": {"Q1": {"claims": claims}}})

    return answer


def test_wikidata_undated_items_are_not_a_missing_event() -> None:
    p, _, _ = probe(entity_service({}))
    result = p.run("wikidata", load_case(CASE))
    assert result.undated == 1
    assert set(statuses(result).values()) == {"undated"}


def test_wikidata_skips_deprecated_statements() -> None:
    claims = {
        "P585": [
            {"rank": "deprecated", "mainsnak": time_value("+2015-05-05T00:00:00Z", 11)},
            {"rank": "normal", "mainsnak": time_value("+1999-01-01T00:00:00Z", 11)},
        ]
    }
    p, _, _ = probe(entity_service(claims))
    result = p.run("wikidata", load_case(CASE))
    assert [c.date for c in result.candidates if c.date] == ["1999-01-01"]


def test_a_continued_search_is_truncated() -> None:
    claims = {"P585": [{"mainsnak": time_value("+1999-01-01T00:00:00Z", 11)}]}
    p, _, _ = probe(entity_service(claims, {"search-continue": 10}))
    result = p.run("wikidata", load_case(CASE))
    assert len(result.truncated) == 4
    assert set(statuses(result).values()) == {"unknown"}

    def continued(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("list") == "search":
            return httpx.Response(200, json={"query": {"search": []}, "continue": {"sroffset": 10}})
        return httpx.Response(200, json={})

    p, _, _ = probe(continued)
    assert len(p.run("wikipedia", load_case(CASE)).truncated) == 4


def test_wikipedia_returns_pages_and_cited_links_without_dates_or_prose() -> None:
    p, _, seen = probe()
    result = p.run("wikipedia", load_case(CASE))
    assert {r.url.host for r in seen} == {"es.wikipedia.org", "en.wikipedia.org"}
    urls = [c.url for c in result.candidates]
    assert "https://es.wikipedia.org/wiki/Los_Bronces" in urls
    assert "https://other.example/b" in urls
    assert all(c.date is None for c in result.candidates)
    assert PROSE not in repr(result)
    assert statuses(result)["first-discharge-2026"] == "no_shared_link"


def test_mediawiki_requests_send_maxlag_and_retry_after_it() -> None:
    lagged: list[str] = []

    def lag_once(request: httpx.Request) -> httpx.Response:
        assert request.url.params["maxlag"] == "5"
        if not lagged:
            lagged.append("x")
            return httpx.Response(
                200, headers={"retry-after": "7"}, json={"error": {"code": "maxlag"}}
            )
        response: httpx.Response = respond(request)
        return response

    p, clock, seen = probe(lag_once)
    result = p.run("wikipedia", load_case(CASE))
    assert result.errors == []
    assert str(seen[0].url) == str(seen[1].url)
    assert clock.sent[1][1] - clock.sent[0][1] >= 7
    assert result.requests == len(seen)


def waits(clock: Any) -> list[float]:
    """Time between the first three requests, which are the attempts of one query."""
    times = [t for _, t in clock.sent[:3]]
    return [b - a for a, b in itertools.pairwise(times)]


def test_gdelt_429_without_retry_after_waits_30_then_90_seconds() -> None:
    p, clock, seen = probe(lambda r: httpx.Response(429, text="slow"))
    p.run("gdelt", load_case(CASE))
    assert str(seen[0].url) == str(seen[2].url)
    assert str(seen[2].url) != str(seen[3].url)
    assert waits(clock) == [30, 90]


@pytest.mark.parametrize("header", [40, 120])
def test_retry_after_is_honoured(header: int) -> None:
    p, clock, _ = probe(lambda r: httpx.Response(429, headers={"retry-after": str(header)}))
    p.run("wikipedia", load_case(CASE))
    assert waits(clock) == [header, header]


def no_local_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(host: str) -> Any:
        raise socket.gaierror("no local resolver")

    monkeypatch.setattr(netguard, "getaddrinfo", fail)


def test_behind_an_https_proxy_the_constant_hosts_skip_the_local_dns_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    no_local_dns(monkeypatch)
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    p, _, seen = probe()
    case = load_case(CASE)
    for source in SOURCES:
        assert p.run(source, case).errors == []
    assert {r.url.host for r in seen} == set(PROBE_HOSTS)


def test_a_host_excluded_from_the_proxy_keeps_the_local_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    no_local_dns(monkeypatch)
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "snifa.sma.gob.cl")
    p, _, seen = probe()
    assert p.run("snifa", load_case(CASE)).reachability == {"reached": False, "failure": "dns"}
    assert seen == []


@pytest.mark.parametrize("url", ["https://other.example/x", "http://www.wikidata.org/w/api.php"])
def test_the_proxy_does_not_exempt_other_urls(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    no_local_dns(monkeypatch)
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    p, _, seen = probe()
    with pytest.raises(SourceError, match="DNS failure"):
        p._get(url, {})
    assert seen == []


def test_a_busy_wikimedia_search_is_retried() -> None:
    busy = {"error": {"code": "cirrussearch-too-busy-error"}}
    p, _, seen = probe(lambda r: httpx.Response(200, json=busy))
    p.run("wikidata", load_case(CASE))
    assert str(seen[0].url) == str(seen[2].url)


def test_a_proxy_refusal_is_not_retried() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ProxyError("403 Forbidden", request=request)

    p, _, seen = probe(refuse)
    result = p.run("snifa", load_case(CASE))
    assert result.reachability == {"reached": False, "failure": "proxy"}
    result = p.run("wikidata", load_case(CASE))
    assert result.errors[0]["error"] == "refused by the proxy: 403"
    assert len(seen) == 5  # one per request


def test_snifa_records_reachability_only() -> None:
    p, _, seen = probe()
    result = p.run("snifa", load_case(CASE))
    assert [str(r.url) for r in seen] == ["https://snifa.sma.gob.cl/"]
    assert result.reachability == {"reached": True, "status": 200, "content_type": "text/html"}
    assert result.candidates == []
    assert PROSE not in repr(result)


def test_match_states() -> None:
    case = load_case(CASE)
    near = Candidate("2015-05-07", "t", "https://news.example/n")
    before = Candidate("2026-11-24", "t", "https://news.example/early")
    cited = Candidate(None, "t", EVIDENCE_2024.replace("www.", "") + "?utm_medium=y")
    year = Candidate("2026", "t", "https://news.example/y")
    result = match_expected(case, [near, before, cited, year], lambda event: "missing")
    found = {m["id"]: m for m in result}
    assert found["sma-sanction-2015"]["status"] == "dated_nearby"
    assert found["sma-sanction-2015"]["matches"] == [near.url]
    assert found["sma-charges-2024"]["status"] == "link"
    assert found["first-discharge-2026"]["status"] == "missing"  # nothing before the event counts
    assert (found["sma-sanction-2015"]["age"], found["first-discharge-2026"]["age"]) == (
        "old",
        "recent",
    )


def test_the_number_of_matches_is_the_total() -> None:
    near = [Candidate("2015-05-06", "t", f"https://news.example/{n}") for n in range(15)]
    result = match_expected(load_case(CASE), near, lambda event: "missing")
    found = next(m for m in result if m["id"] == "sma-sanction-2015")
    assert (found["matches_total"], len(found["matches"])) == (15, 10)


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(429, text="slow down"), "HTTP 429: slow down"),
        (httpx.Response(503, html=f"<p>{PROSE}</p>"), "HTTP 503"),
    ],
)
def test_transient_failures_stop_a_source(response: httpx.Response, message: str) -> None:
    p, _, seen = probe(lambda request: response)
    result = p.run("gdelt", load_case(CASE))
    assert result.errors[0]["error"] == message
    assert len(seen) == 12  # four requests in a row, three attempts each
    assert "requests not made" in result.errors[-1]["error"]
    assert "missing" not in statuses(result).values()
    assert PROSE not in repr(result)


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (
            httpx.Response(200, text="Your query was too short.\nmore"),
            "not JSON: Your query was too short.",
        ),
        (
            httpx.Response(200, html="Your query was too short."),
            "not JSON: Your query was too short.",
        ),
        (httpx.Response(200, html=f"<p>{PROSE}</p>"), "not JSON (text/html)"),
        (httpx.Response(302, headers={"location": "https://x.example/"}), "HTTP 302"),
        (httpx.Response(200, json=[1]), "unexpected response shape"),
    ],
)
def test_other_errors_are_recorded_without_giving_up(
    response: httpx.Response, message: str
) -> None:
    p, _, seen = probe(lambda request: response)
    result = p.run("gdelt", load_case(CASE))
    assert result.errors[0]["error"] == message
    assert len(seen) == 81  # no retry and no giving up
    assert PROSE not in repr(result)


def test_empty_bodies_are_recorded_separately() -> None:
    p, _, seen = probe(lambda request: httpx.Response(200, content=b""))
    result = p.run("gdelt", load_case(CASE))
    assert len(seen) == len(result.empty) == 81
    assert result.errors == []
    assert "missing" not in statuses(result).values()


def test_network_errors_and_mediawiki_errors() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("secret detail", request=request)

    p, _, _ = probe(fail)
    assert p.run("wikidata", load_case(CASE)).errors[0]["error"] == "ConnectError"
    p, _, _ = probe(
        lambda r: httpx.Response(200, json={"error": {"code": "badvalue", "info": PROSE}})
    )
    assert p.run("wikipedia", load_case(CASE)).errors[0]["error"] == "API error: badvalue"


def test_snifa_failures_are_told_apart(monkeypatch: pytest.MonkeyPatch) -> None:
    def tls(request: httpx.Request) -> httpx.Response:
        try:
            raise ssl.SSLCertVerificationError("bad certificate")
        except ssl.SSLError as cause:
            raise httpx.ConnectError("x", request=request) from cause

    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("x", request=request)

    case = load_case(CASE)
    for handler, failure in ((tls, "tls"), (refused, "network")):
        p, _, _ = probe(handler)
        assert p.run("snifa", case).reachability == {"reached": False, "failure": failure}
    p, _, _ = probe(
        lambda r: httpx.Response(302, headers={"location": "https://login.example/a?t=1"})
    )
    assert p.run("snifa", case).reachability == {
        "reached": True,
        "status": 302,
        "content_type": "",
        "redirect_host": "login.example",
    }

    def no_dns(host: str) -> Any:
        raise socket.gaierror("no such host")

    monkeypatch.setattr(netguard, "getaddrinfo", no_dns)
    p, _, seen = probe()
    assert p.run("snifa", case).reachability == {"reached": False, "failure": "dns"}
    assert seen == []


def test_bad_records_are_skipped_and_the_rest_kept() -> None:
    good = {"url": "https://news.example/a", "title": "t", "seendate": "20261217T000000Z"}
    bad = [
        {"url": "https://news.example/b", "seendate": "20261399T000000Z"},
        {"title": "no url"},
        {"url": "https://news.example/\u0001"},
        {"url": "javascript:x"},
        "text",
        ["list"],
    ]
    body = json.dumps({"articles": [*bad, good]}).replace('"t"', '"t\x07\\ud800"')
    p, _, _ = probe(lambda r: httpx.Response(200, content=body.encode()))
    result = p.run("gdelt", load_case(CASE))
    assert [c.url for c in result.candidates] == [good["url"]]
    assert result.candidates[0].title == "t"
    assert result.errors[0]["error"] == "6 bad records skipped"
    result.candidates[0].title.encode()
    assert statuses(result)["permit-2023"] == "unknown"


@pytest.mark.parametrize(
    "payload",
    [{"query": []}, {"query": {"search": {}}}, {"search": "x", "entities": []}, {"articles": 1}],
)
@pytest.mark.parametrize("source", ["gdelt", "wikidata", "wikipedia"])
def test_a_wrong_shape_never_crashes_or_stops_a_source(
    source: str, payload: dict[str, Any]
) -> None:
    p, _, seen = probe(lambda r: httpx.Response(200, json=payload))
    result = p.run(source, load_case(CASE))
    assert len(seen) >= 4
    assert not any("not made" in e["error"] for e in result.errors)


def test_a_full_gdelt_slice_is_marked_truncated() -> None:
    article = {"url": "https://news.example/a", "title": "t", "seendate": "bad"}
    p, _, _ = probe(lambda r: httpx.Response(200, json={"articles": [article] * 250}))
    result = p.run("gdelt", load_case(CASE))
    assert len(result.truncated) == 80
    assert result.candidates[0].date is None


def test_markdown_cannot_be_broken_by_a_title() -> None:
    p, _, _ = probe()
    result = p.run("snifa", load_case(CASE))
    result.candidates = [Candidate(None, "a | [b](c) <d>", "https://x.example/a b|c>")]
    text = render_report(result)
    assert "a \\| \\[b\\](c) \\<d\\>" in text
    assert "<https://x.example/a%20b%7Cc%3E>" in text


def test_main_writes_json_and_markdown_per_source(tmp_path: Path) -> None:
    p, _, _ = probe()
    assert main([str(CASE), "--out", str(tmp_path)], probe=p) == 0
    names = sorted(f.name for f in tmp_path.iterdir())
    assert names == sorted(f"los-bronces-2026-{s}.{x}" for s in SOURCES for x in ("json", "md"))
    data = json.loads((tmp_path / "los-bronces-2026-wikipedia.json").read_text())
    statuses = {m["id"]: m["status"] for m in data["expected"]}
    assert statuses["sma-charges-2024"] == "link"
    report = (tmp_path / "los-bronces-2026-wikipedia.md").read_text()
    for heading in ("## Older antecedents", "## Recent antecedents", "## Retrieval checks"):
        assert heading in report
    assert "later article" in report
    gdelt = (tmp_path / "los-bronces-2026-gdelt.md").read_text()
    assert "The GDELT Project" in gdelt and "https://www.gdeltproject.org/" in gdelt
    for f in tmp_path.iterdir():
        assert PROSE not in f.read_text()


def test_main_on_an_invalid_case(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(tmp_path / "nope.json"), "--out", str(tmp_path)]) == 2
    assert len(capsys.readouterr().err.splitlines()) == 1


def test_reports_are_not_written_inside_the_repository(capsys: pytest.CaptureFixture[str]) -> None:
    out = CASE.parent / "probe-output"
    p, _, seen = probe()
    assert main([str(CASE), "--out", str(out)], probe=p) == 2
    assert not out.exists() and not seen
    assert "repository" in capsys.readouterr().err


def test_wikidata_requests_send_no_maxlag() -> None:
    p, _, seen = probe(respond)
    p.run("wikidata", load_case(CASE))
    assert seen
    assert all("maxlag" not in r.url.params for r in seen)
