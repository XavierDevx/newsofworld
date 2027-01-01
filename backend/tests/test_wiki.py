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
    return read(client, no_wait(), Page("en", "A crisis", ""))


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
    assert read(gone, no_wait(), Page("es", "Nada", "")) is None
    seen: list[httpx.Request] = []
    for status in (429, 403, 503):
        seen.clear()
        client = client_for(lambda _, s=status: httpx.Response(s), seen)
        with pytest.raises(Refused):
            read(client, no_wait(), Page("en", "A", ""))
        assert len(seen) == 1


def test_requests_name_the_project_and_go_to_the_language_asked() -> None:
    seen: list[httpx.Request] = []
    read(
        client_for(lambda _: answer({"parse": {"revid": 1, "wikitext": ""}}), seen),
        no_wait(),
        Page("es", "A", ""),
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


# ---- what the review found --------------------------------------------------


def dated(wikitext: str) -> list[tuple[str, bool]]:
    return [(s.date, s.year_assumed) for s in read_article(wikitext).sentences]


def cited(sentence: str, n: int = 1) -> str:
    return f"{sentence}<ref>https://example.org/{n}</ref>\n"


def test_a_date_without_a_year_takes_the_year_of_the_context_and_says_so() -> None:
    text = cited("The war began on 7 October 2023 with an attack across the border.") + cited(
        "On 27 October the army entered the northern part of the strip.", 2
    )
    assert dated(text) == [("2023-10-07", False), ("2023-10-27", True)]
    heading = "== Events of 2024 ==\n" + cited("On January 29, the president signed the decree.")
    assert dated(heading) == [("2024-01-29", True)]
    assert dated(cited("On 27 October the army entered the northern part of the strip.")) == []


@pytest.mark.parametrize(
    ("sentence", "date"),
    [
        ("On January 5, 2026, the court annulled the decree of 3 May 2019.", "2026-01-05"),
        ("On 5 May, the minister resigned over the contract signed on 3 March 2024.", "2026-05-05"),
        ("On January 3, the president said the embargo in force since 2019 stays.", "2026-01-03"),
        ("On 29&nbsp;January 2026 the government signed the order on oil.", "2026-01-29"),
    ],
)
def test_the_first_date_of_the_sentence_is_the_one_read(sentence: str, date: str) -> None:
    found = read_article("== 2026 ==\n" + cited(sentence)).sentences
    assert [s.date for s in found] == [date]


def test_a_mention_of_the_past_does_not_date_what_follows() -> None:
    war = cited("On 28 February 2026 the war began with strikes on several cities.")
    later = cited("On 20 March the foreign minister condemned the attack on the field.", 3)
    since = cited(
        "Relations between both governments had been strained since 1979 in the region.", 2
    )
    assert dated(war + since + later)[-1] == ("2026-03-20", True)
    past = cited("Analysts recalled the embassy crisis of 4 November 1979 between both states.", 2)
    assert [d for d, _ in dated(war + past + later)] == ["2026-02-28", "1979-11-04"]


def test_a_background_paragraph_keeps_its_own_year() -> None:
    war = cited("On 28 February 2026 the war began with strikes on several cities.")
    background = (
        "On 14 July 2015 the nuclear agreement was signed by the parties."
        "<ref>https://example.org/2</ref> On 20 October the agreement came into force."
        "<ref>https://example.org/3</ref>\n"
    )
    later = cited("On 20 March the foreign minister condemned the attack on the field.", 4)
    assert [d for d, _ in dated(war + background + later)] == [
        "2026-02-28",
        "2015-07-14",
        "2015-10-20",
    ]


def test_in_a_year_counts_inside_its_paragraph_only() -> None:
    paragraph = (
        "Talks broke down in 2015 after a long dispute between the parties."
        "<ref>https://example.org/1</ref> On 14 July they signed the agreement after all."
        "<ref>https://example.org/2</ref>\n"
    )
    assert dated(paragraph)[-1] == ("2015-07-14", True)
    other = cited("On 20 March the foreign minister condemned the attack on the field.", 3)
    assert [d for d, _ in dated(paragraph + other)] == ["2015", "2015-07-14"]


def test_a_year_still_to_come_dates_nothing_else() -> None:
    war = cited("On 28 February 2026 the war began with strikes on several cities.")
    term = cited("The mandate of the mission ends on 31 October 2999 by its own terms.", 2)
    later = cited("On 20 March the foreign minister condemned the attack on the field.", 3)
    assert dated(war + term + later)[-1] == ("2026-03-20", True)


def test_the_year_in_the_title_dates_what_comes_before_any_other() -> None:
    body = (
        cited("On 3 March the government of Spain closed its airspace to flights.")
        + cited("Analysts recalled the embassy crisis of 4 November 1979 between both states.", 2)
        + cited("On 20 March the foreign minister condemned the attack on the field.", 3)
    )
    client = client_for(lambda _: answer({"parse": {"revid": 7, "wikitext": body}}))
    article = read(client, no_wait(), Page("en", "Reactions to the 2026 war", ""))
    assert article is not None
    assert [s.date for s in article.sentences] == ["2026-03-03", "1979-11-04"]


WAR = "On 28 February 2026 the war began with strikes on several cities."
LATER = "On 20 March the foreign minister condemned the attack on the field."


def titled(title: str, body: str) -> list[str]:
    client = client_for(lambda _: answer({"parse": {"revid": 7, "wikitext": body}}))
    article = read(client, no_wait(), Page("en", title, ""))
    assert article is not None
    return [s.date for s in article.sentences]


def test_a_background_of_several_paragraphs_is_not_dated_with_the_current_year() -> None:
    text = (
        cited(WAR)
        + "== Background ==\n"
        + cited("The nuclear agreement was signed on 14 July 2015 by the parties.", 2)
        + cited("On 20 October the agreement came into force in all the countries.", 3)
    )
    assert [d for d, _ in dated(text)] == ["2026-02-28", "2015-07-14"]


def test_in_a_past_year_leaves_the_next_paragraph_undated() -> None:
    text = (
        cited("The first talks between the parties were held on 3 May 2023 abroad.")
        + cited("In 2025 the dispute between both governments started over again.", 2)
        + cited(LATER, 3)
    )
    assert [d for d, _ in dated(text)] == ["2023-05-03", "2025"]


def test_since_a_date_moves_no_year() -> None:
    for aside in (
        "Relations had been strained since 1979 between both of the governments.",
        "Desde el 4 de noviembre de 1979 no hay relaciones entre ambos gobiernos.",
        "The measure has been in force since May 2019 without any interruption.",
    ):
        body = cited(WAR) + f"{aside}<ref>https://e.example/2</ref> {cited(LATER, 3)}"
        assert dated(body)[-1] == ("2026-03-20", True), aside


def test_since_elsewhere_in_the_sentence_does_not_hide_its_year() -> None:
    paragraph = (
        "In 2015 they signed the first deal since 1979 between both governments."
        "<ref>https://e.example/2</ref> On 20 October it came into force for both."
        "<ref>https://e.example/3</ref>\n"
    )
    assert dated(cited(WAR) + paragraph)[-1] == ("2015-10-20", True)


@pytest.mark.parametrize(
    "title",
    ["Timeline of the 2025–2026 protests", "2025–present crisis", "Saudi Vision 2999"],
)
def test_a_title_with_a_range_or_a_coming_year_dates_nothing(title: str) -> None:
    assert titled(title, cited(LATER)) == []


def test_a_year_heading_ends_with_its_section() -> None:
    old = cited("The agreement was signed on 14 July 2015 by all of the parties.", 2)
    for heading in ("== Background (1979–2015) ==", "== Talks of 2015 =="):
        body = f"{heading}\n{old}== Course of the war ==\n{cited(LATER, 3)}"
        assert titled("2026 Iran war", body) == ["2015-07-14", "2026-03-20"], heading
    deeper = "== 2025 ==\n=== June ===\n" + cited(LATER)
    assert dated(deeper) == [("2025-03-20", True)]
    older = "== 2025 ==\n== 2024 ==\n" + cited(LATER)
    assert dated(older) == [("2024-03-20", True)]
    assert dated("== 2019–2021 ==\n" + cited(LATER)) == []


def test_a_line_that_is_only_a_year_is_a_heading() -> None:
    text = cited(WAR) + "'''2025'''\n" + cited(LATER, 2)
    assert dated(text)[-1] == ("2025-03-20", True)


def test_january_after_december_is_not_given_the_old_year() -> None:
    text = cited("On 28 December 2025 the protests began in the largest of the cities.") + cited(
        "On 3 January the police fired at the people gathered in the square.", 2
    )
    assert [d for d, _ in dated(text)] == ["2025-12-28"]


def test_the_verb_may_is_not_a_month() -> None:
    assert dated("== 2026 ==\n" + cited("Of those detained, 12 may face charges of treason.")) == []


def test_reference_names_with_symbols_stay_apart() -> None:
    text = (
        '<ref name="BBC/1">https://example.org/first</ref>'
        '<ref name="BBC/2">https://example.org/second</ref>\n'
        '<ref name="O\'Brien">https://example.org/brien</ref>'
        '<ref name="O\'Neil">https://example.org/neil</ref>\n'
        'On 3 March 2026 the company stopped all deliveries.<ref name="BBC/1" />\n'
        'On 4 March 2026 the company resumed all deliveries.<ref name="O\'Brien"/>\n'
        "On 5 March 2026 the company halted all deliveries again.{{r|BBC/2}}\n"
    )
    assert [s.refs[0].rsplit("/", 1)[1] for s in read_article(text).sentences] == [
        "first",
        "brien",
        "second",
    ]


@pytest.mark.parametrize(
    "sentence",
    [
        "On 29 January 2026, U.S. President Trump signed the order on oil.",
        "El 29 de enero de 2026 el presidente de EE. UU. firmó la orden sobre petróleo.",
        "On 29 January 2026 Gen. Smith signed the order on oil shipments.",
    ],
)
def test_an_abbreviation_does_not_split_a_sentence(sentence: str) -> None:
    assert [s.text for s in read_article(cited(sentence)).sentences] == [sentence]


def test_text_templates_keep_their_words_and_an_unknown_one_drops_the_sentence() -> None:
    text = cited(
        "On 3 March 2026 {{ill|Juan Pérez|es}} accused {{lang|es|Ana Díaz}} of taking "
        "{{US$|5 million}}.{{citation needed|date=May 2026}}"
    ) + cited("On 4 March 2026 the court summoned {{some odd thing|Ana}} to testify.", 2)
    assert [s.text for s in read_article(text).sentences] == [
        "On 3 March 2026 Juan Pérez accused Ana Díaz of taking US$5 million."
    ]


def test_an_archive_copy_is_not_a_source() -> None:
    text = "On 3 March 2026 the company stopped all deliveries.<ref>https://archive.ph/abc</ref>"
    assert read_article(text).sentences == ()


@pytest.mark.parametrize(
    "body",
    [
        {"error": {"code": "ratelimited"}},
        {"error": {"code": "internal_api_error_X"}},
        {"parse": {"wikitext": ""}},
    ],
)
def test_an_error_answered_with_200_is_a_refusal(body: object) -> None:
    client = client_for(lambda _: answer(body))
    with pytest.raises(Refused):
        read(client, no_wait(), Page("en", "A", ""))
    broken = {"title": "Portal:Current events/2026 January 5", "revisions": [{}]}
    said = {"query": {"pages": [broken]}} if "parse" in body else body  # type: ignore[operator]
    seen: list[httpx.Request] = []
    with pytest.raises(Refused):
        portal(
            client_for(lambda _: answer(said), seen),
            no_wait(),
            dt.date(2026, 1, 1),
            dt.date(2026, 3, 1),
        )
    assert len(seen) == 1


def test_a_429_says_it_was_throttled() -> None:
    with pytest.raises(Refused) as refused:
        read(client_for(lambda _: httpx.Response(429)), no_wait(), Page("en", "A", ""))
    assert refused.value.throttled


def test_a_portal_line_carries_the_topic_above_it() -> None:
    day = dt.date(2026, 1, 5)
    title = "Portal:Current events/2026 January 5"
    text = "*[[2026 Cuban crisis]]\n**The navy seizes a tanker. [https://apnews.com/1 (AP)]\n"
    page = {"title": title, "revisions": [{"revid": 1, "slots": {"main": {"content": text}}}]}
    [one] = portal(client_for(lambda _: answer({"query": {"pages": [page]}})), no_wait(), day, day)
    assert (one.topic, one.text) == ("2026 Cuban crisis", "The navy seizes a tanker.")
    assert naming([one], ["Cuban"]) == [one]


def test_search_brings_the_wikidata_item() -> None:
    page = {"title": "A", "index": 1, "pageprops": {"wikibase_item": "Q42"}}
    client = client_for(lambda _: answer({"query": {"pages": [page]}}))
    assert search(client, no_wait(), "en", ["a", "b"])[0].item == "Q42"


def test_an_answer_over_the_size_limit_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("now.wiki.MAX_BYTES", 100)
    with pytest.raises(Refused):
        read_article("x" * 500)
