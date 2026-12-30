"""Reading Wikipedia and its current events portal. No network: a mock transport and invented
wikitext."""

import datetime as dt
import json
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from now.ingest import DomainLimiter
from now.wiki import Entry, Page, Refused, naming, portal, read, search, terms

ARTICLE = """{{Infobox|date=1 January 2026}}
The crisis began. <!-- 3 May 2026 hidden -->
== Background ==
On 29 January 2026 the government signed an [[Executive order|order]] on oil shipments.<ref name=a>{{cite web|url=https://www.example.org/order|title=x}}</ref>
On 3 March the state company stopped all fuel deliveries to the island.<ref name="a" />
In May 2026 the talks between both governments were broken off for good.<ref>https://news.example.net/talks</ref>
On 4 May 2026 the army held a large exercise close to the naval base.
The leader gave a long speech about sovereignty and the blockade.<ref>https://example.org/speech</ref>
On 5 May 2026 a report mentioned drones bought by the island's army.<ref>https://web.archive.org/web/2026/x</ref>
{| class="wikitable"
| 6 May 2026 in a table<ref>https://example.org/t</ref>
|}
[[File:Map.png|thumb|On 7 May 2026 a [[map]] caption that is long enough to count]]
"""


def client_for(handler: Any, seen: list[httpx.Request] | None = None) -> httpx.Client:
    def wrapped(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return handler(request)

    return httpx.Client(transport=httpx.MockTransport(wrapped))


def answer(body: object) -> httpx.Response:
    return httpx.Response(200, content=json.dumps(body).encode())


def no_wait() -> DomainLimiter:
    return DomainLimiter(0.0)


def read_article(wikitext: str = ARTICLE) -> Any:
    client = client_for(lambda _: answer({"parse": {"revid": 77, "wikitext": wikitext}}))
    return read(client, no_wait(), Page("en", "A crisis", ""), 2026)


def test_dated_referenced_sentences_are_read() -> None:
    article = read_article()
    assert article.url == "https://en.wikipedia.org/w/index.php?oldid=77"
    found = {s.date: s for s in article.sentences}
    assert sorted(found) == ["2026-01-29", "2026-03-03", "2026-05"]
    assert found["2026-01-29"].refs == ("https://www.example.org/order",)
    assert found["2026-03-03"].refs == ("https://www.example.org/order",)  # the reused reference
    assert found["2026-05"].refs == ("https://news.example.net/talks",)
    assert found["2026-01-29"].text == (
        "On 29 January 2026 the government signed an order on oil shipments."
    )


def test_a_missing_page_is_none_and_a_refusal_is_one_request() -> None:
    gone = client_for(lambda _: answer({"error": {"code": "missingtitle"}}))
    assert read(gone, no_wait(), Page("es", "Nada", ""), 2026) is None
    seen: list[httpx.Request] = []
    for status in (429, 403, 503):
        seen.clear()
        client = client_for(lambda _, s=status: httpx.Response(s), seen)
        with pytest.raises(Refused):
            read(client, no_wait(), Page("en", "A", ""), 2026)
        assert len(seen) == 1


def test_requests_name_the_project_and_go_to_the_language_asked() -> None:
    seen: list[httpx.Request] = []
    read(
        client_for(lambda _: answer({"parse": {"revid": 1, "wikitext": ""}}), seen),
        no_wait(),
        Page("es", "A", ""),
        2026,
    )
    assert seen[0].url.host == "es.wikipedia.org"
    assert "newsofworld" in seen[0].headers["user-agent"]


def test_search_tries_fewer_words_until_something_answers() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if len(parse_qs(request.url.query.decode())["gsrsearch"][0].split()) > 2:
            return answer({"batchcomplete": True})
        pages = [
            {"title": "Second", "index": 2, "extract": "b"},
            {"title": "First", "index": 1, "extract": "a"},
        ]
        return answer({"query": {"pages": pages}})

    found = search(client_for(handler, seen), no_wait(), "en", ["cuba", "attack", "havana", "us"])
    assert [(p.lang, p.title, p.intro) for p in found] == [
        ("en", "First", "a"),
        ("en", "Second", "b"),
    ]
    assert len(seen) == 3
    assert search(client_for(handler), no_wait(), "en", ["cuba"]) == []


def test_terms_prefers_the_shared_proper_names() -> None:
    words = terms(["US strikes Havana harbor", "Havana hit as Cuba reports strikes"])
    assert words[0] == "havana"
    assert "the" not in words and len(words) <= 4


def day_page(date: dt.date) -> dict[str, Any]:
    title = f"Portal:Current events/{date.year} {date.strftime('%B')} {date.day}"
    text = f"""{{{{Current events|year={date.year}|content=
;Armed conflicts
*[[Cuban crisis]]
**[[Cuba]] suspends flights on day {date.day} by {{{{convert|1|nmi|km mi}}}}. [https://apnews.com/{date.day} (AP)] [https://bbc.example/x (BBC)]
**Cuban authorities say something. [https://apnews.com/c{date.day} (AP)]
**Something about Cuba without any source.
}}}}"""
    return {
        "title": title,
        "revisions": [{"revid": 1000 + date.day, "slots": {"main": {"content": text}}}],
    }


def test_portal_reads_batches_of_day_pages_and_follows_continue() -> None:
    first, last = dt.date(2026, 1, 1), dt.date(2026, 3, 1)  # 60 days
    by_title = {
        day_page(first + dt.timedelta(n))["title"]: first + dt.timedelta(n) for n in range(60)
    }
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        query = parse_qs(urlsplit(str(request.url)).query)
        titles = query["titles"][0].split("|")
        assert len(titles) <= 50
        if len(titles) == 50 and "rvcontinue" not in query:
            pages = [day_page(by_title[t]) for t in titles[:25]]
            return answer(
                {"continue": {"rvcontinue": "x", "continue": "||"}, "query": {"pages": pages}}
            )
        rest = titles[25:] if "rvcontinue" in query else titles
        pages = [day_page(by_title[t]) for t in rest]
        if pages:
            pages[-1] = {"title": pages[-1]["title"], "missing": True}
        return answer({"query": {"pages": pages}})

    entries = portal(client_for(handler, seen), no_wait(), first, last)
    assert len(seen) == 3
    days = sorted({e.date for e in entries})
    assert days[0] == "2026-01-01" and len(days) == 58  # two days have no page
    one = next(e for e in entries if e.date == "2026-01-05" and "flights" in e.text)
    assert one.page_url == "https://en.wikipedia.org/w/index.php?oldid=1005"
    assert one.refs == ("https://apnews.com/5", "https://bbc.example/x")
    assert one.text == "Cuba suspends flights on day 5 by 1 nmi."
    assert (
        len([e for e in entries if e.date == "2026-01-05"]) == 2
    )  # the unsourced line is left out


def test_naming_matches_whole_words_only() -> None:
    def entry(text: str) -> Entry:
        return Entry("2026-01-01", text, ("https://a.example",), "https://en.wikipedia.org/x")

    entries = [entry("Cuba says no."), entry("Cuban boats."), entry("Cubas wins a prize.")]
    assert [e.text for e in naming(entries, ["cuba"])] == ["Cuba says no."]
    assert [e.text for e in naming(entries, ["Cuba", "Cuban"])] == ["Cuba says no.", "Cuban boats."]
    assert naming(entries, []) == []
