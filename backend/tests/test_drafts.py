"""The draft dossier, its review sheet and the daily run. Invented news, Wikipedia and model."""

import datetime as dt
from typing import Any

import pytest

from now.affairs import Group
from now.context import Dossier, is_draft, publishable
from now.drafting import Candidate, Picked, Selection
from now.drafts import build, sheet
from now.newsfeed import Item
from now.registry import SourceEntry

TODAY = dt.date(2026, 12, 30)
ARTICLE = "https://es.wikipedia.org/w/index.php?oldid=10"
DAY = "https://en.wikipedia.org/w/index.php?oldid=20"
HEADLINE = "SECRET HEADLINE"


def source(source_id: str, **over: object) -> SourceEntry:
    fields: dict[str, object] = {
        "id": source_id,
        "name": f"Outlet {source_id.upper()}",
        "feed_url": f"https://{source_id}.example/rss",
        "country": "CL",
        "language": "es",
        "type": "private",
        "ownership": "test",
        "editorial_line": "test",
        "quality": "high",
        "provenance": "test",
        "access_policy": "link_only",
        "category": "mundo",
        "news_use": "title",
    }
    return SourceEntry(**(fields | over))  # type: ignore[arg-type]


REGISTRY = [source(s) for s in "abcde"]


def item(source_id: str, n: int = 0) -> Item:
    return Item(
        url=f"https://{source_id}.example/{n}",
        title=HEADLINE,
        source=source_id,
        language="es",
        category="mundo",
        published=dt.datetime(2026, 12, 28, 10, n, tzinfo=dt.UTC),
        extract="",
    )


GROUP = Group(tuple(item(s, n) for n, s in enumerate("abcd")), 4, "mundo")


def candidate(n: int, date: str, page: str = ARTICLE, **over: Any) -> Candidate:
    return Candidate(
        **{
            "id": f"c{n}",
            "date": date,
            "text": f"WIKIPEDIA SENTENCE {n}.",
            "refs": (f"https://www.ref{n}.example/a",),
            "page_url": page,
            "source": "portal" if page == DAY else "article",
            **over,
        }
    )


def both(text: str) -> dict[str, str]:
    return {"en": text, "es": text}


def picked(c: Candidate) -> Picked:
    return Picked(id=c.id, date=c.date, line=both(f"Line {c.id}"), relation=both("Came before"))


def selection(chosen: list[Candidate], **over: Any) -> Selection:
    return Selection(
        **{
            "title": both("The strike on Cuba"),
            "now": both("A strike on the port"),
            "chosen": [picked(c) for c in chosen],
            "others": {},
            **over,
        }
    )


CANDIDATES = [
    candidate(1, "2026-12-01"),
    candidate(2, "2026-01-29", page=DAY),
    candidate(3, "2026-11-20"),
    candidate(4, "2026-12-20"),
]


def draft(chosen: list[Candidate], **over: Any) -> Dossier:
    return build(
        GROUP, selection(chosen, **over), CANDIDATES, TODAY, REGISTRY, "Crisis de Cuba: 2026"
    )


def test_a_draft_is_a_valid_unpublishable_dossier() -> None:
    d = draft(CANDIDATES[:3])
    Dossier.model_validate(d.model_dump(mode="json"))
    assert d.id == "crisis-de-cuba-2026-2026"
    assert d.licence == "CC BY-SA 4.0" and d.as_of == TODAY
    assert is_draft(d) and not publishable(d)
    assert {e.checked for e in d.evidence} == {"unopened"}
    assert {e.status for e in d.events} == {"reported"}
    assert not [e for e in d.events if e.actors or e.places]
    assert {(r.kind, r.basis, r.target) for r in d.relations} == {("precedent", "inferred", "now")}
    events = {e.id: e for e in d.events}
    evidence = {e.id: e for e in d.evidence}
    assert [events[i].date for i in d.chain] == ["2026-01-29", "2026-11-20", "2026-12-01"]
    assert [evidence[i].url for i in events["c2"].evidence] == [DAY, "https://www.ref2.example/a"]
    assert evidence[events["c2"].evidence[1]].publisher == "ref2.example"
    assert events["c1"].evidence[0] == events["c3"].evidence[0]  # one page, one link
    assert events["now"].date == "2026-12-28"
    assert [(evidence[i].publisher, evidence[i].url) for i in events["now"].evidence] == [
        ("Outlet A", "https://a.example/0"),
        ("Outlet B", "https://b.example/1"),
        ("Outlet C", "https://c.example/2"),
    ]
    assert HEADLINE not in d.model_dump_json() and "WIKIPEDIA SENTENCE" not in d.model_dump_json()


def test_a_long_empty_stretch_is_a_gap_and_a_short_chain_says_so() -> None:
    d = draft(CANDIDATES[:3])
    assert [(g.after, g.before) for g in d.gaps] == [("c2", "c3")]
    assert d.unconfirmed == []
    short = draft(CANDIDATES[2:4])
    assert len(short.unconfirmed) == 1 and short.gaps == []


def test_a_reference_the_format_refuses_is_passed_over() -> None:
    odd = candidate(5, "2026-12-02", refs=("http://plain.example/a", "https://ok.example/a"))
    d = build(GROUP, selection([odd, CANDIDATES[0]]), [odd, CANDIDATES[0]], TODAY, REGISTRY, "X")
    assert "https://ok.example/a" in {e.url for e in d.evidence}
    none = candidate(6, "2026-12-03", refs=("http://plain.example/b",))
    with pytest.raises(ValueError):
        build(GROUP, selection([none]), [none], TODAY, REGISTRY, "X")


@pytest.mark.parametrize("date", ["2026-12-28", "2026-12-29", "2026-12", "2026"])
def test_a_fact_that_does_not_end_before_the_event_is_refused(date: str) -> None:
    late = candidate(7, date)
    with pytest.raises(ValueError):
        build(GROUP, selection([late, CANDIDATES[0]]), [late, CANDIDATES[0]], TODAY, REGISTRY, "X")


def test_the_sheet_shows_what_was_chosen_and_left_out_without_outside_words() -> None:
    chosen = selection(CANDIDATES[:3], others={"c4": "Un detalle menor"})
    d = build(GROUP, chosen, CANDIDATES, TODAY, REGISTRY, "Cuba")
    text = sheet(d, GROUP, chosen, CANDIDATES, left_out=7, portal_read=True)
    for c in CANDIDATES:
        assert c.date in text and c.refs[0] in text and c.page_url in text
    assert "Un detalle menor" in text and "artículo" in text and "portal" in text
    assert "https://d.example/3" in text  # the link of the group the dossier did not cite
    assert "7" in text and "un día" in text
    assert HEADLINE not in text and "WIKIPEDIA SENTENCE" not in text
    assert "no se pudo leer" not in text
    assert "no se pudo leer" in sheet(d, GROUP, chosen, CANDIDATES, left_out=0, portal_read=False)
