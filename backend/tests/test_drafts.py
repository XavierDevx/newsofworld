"""The draft dossier, its review sheet and the daily run. Invented news, Wikipedia and model."""

import datetime as dt
import json
import logging
import tempfile
from dataclasses import replace
from email.utils import format_datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx
import numpy as np
import pytest
import yaml

from now import drafts as drafts_module
from now.affairs import Group
from now.context import PENDING, Dossier, is_draft, load_dossier, publishable
from now.drafting import Candidate, Picked, Selection
from now.drafts import _ordered, build, headlines, main, sheet
from now.llm import LLMError
from now.models import EMBEDDING_DIM
from now.newsfeed import Item
from now.registry import SourceEntry

TODAY = dt.date(2026, 12, 30)
ARTICLE = "https://es.wikipedia.org/w/index.php?oldid=10"
DAY = "https://en.wikipedia.org/w/index.php?oldid=20"
HEADLINE = "SECRET HEADLINE"
# long enough for a line that repeats a feed's title to be taken as a copy
HEADLINE_RUN = "SECRET Cuba: ataque contra el puerto esta madrugada"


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


# ---- the run ---------------------------------------------------------------

AFFAIRS = {"cuba": "Cuba", "japon": "Japón"}
WORDING = {
    "a": "{t}: ataque contra el puerto esta madrugada",
    "b": "Gobierno de {t} confirma una operación militar",
    "c": "Explosiones en {t} tras la incursión de fuerzas extranjeras",
}


class ByTopic:
    def encode(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), EMBEDDING_DIM), dtype=np.float32)
        for n, text in enumerate(texts):
            out[n, 1 if "Japón" in text else 0] = 1.0
        return out


def spoken(date: dt.date) -> str:
    return f"{date.day} {date.strftime('%B')} {date.year}"


class Web:
    """Feeds a, b, c (both affairs), the two Wikipedias and the portal."""

    def __init__(
        self,
        topics: tuple[str, ...] = ("cuba",),
        refuse: tuple[str, ...] = (),
        portal_status: int = 200,
        sentences: int = 3,
        down: tuple[str, ...] = (),
        refusal: int = 503,
    ) -> None:
        self.refusal = refusal
        self.topics, self.refuse, self.down = topics, refuse, down
        self.portal_status, self.sentences = portal_status, sentences
        self.requests: list[httpx.Request] = []

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handle))

    def wikipedia(self) -> list[dict[str, list[str]]]:
        return [parse_qs(r.url.query.decode()) for r in self.requests if "wikipedia" in r.url.host]

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        host = request.url.host
        if "wikipedia" not in host:
            return self.feed(host)
        q = {k: v[0] for k, v in parse_qs(request.url.query.decode()).items()}
        if q.get("generator") == "search":
            key = "japon" if "jap" in q["gsrsearch"] else "cuba"
            if key in self.refuse:
                return httpx.Response(self.refusal)
            page = {"title": f"Crisis {AFFAIRS[key]}", "index": 1, "extract": "intro"}
            return httpx.Response(200, json={"query": {"pages": [page]}})
        if q["action"] == "parse":
            return httpx.Response(
                200, json={"parse": {"revid": 5, "wikitext": self.article(q["page"])}}
            )
        if self.portal_status != 200:
            return httpx.Response(self.portal_status)
        return httpx.Response(
            200, json={"query": {"pages": [self.day(t) for t in q["titles"].split("|")]}}
        )

    def feed(self, host: str) -> httpx.Response:
        name = host.split(".")[0]
        if name in self.down:
            return httpx.Response(500)
        date = format_datetime(dt.datetime.now(dt.UTC) - dt.timedelta(hours=2))
        items = "".join(
            f"<item><title>SECRET {WORDING[name].format(t=AFFAIRS[t])}</title>"
            f"<link>https://{host}/{t}</link><pubDate>{date}</pubDate></item>"
            for t in self.topics
        )
        return httpx.Response(
            200, text=f"<rss version='2.0'><channel><title>x</title>{items}</channel></rss>"
        )

    def article(self, title: str) -> str:
        today = dt.datetime.now(dt.UTC).date()
        return "\n".join(
            f"On {spoken(today - dt.timedelta(20 * n + 10))} WIKIPEDIA SENTENCE {n} about {title} happened."
            f"<ref>https://ref.example/{n}</ref>"
            for n in range(self.sentences)
        )

    def day(self, title: str) -> dict[str, Any]:
        yesterday = dt.datetime.now(dt.UTC).date() - dt.timedelta(5)
        mine = title.endswith(f"{yesterday.year} {yesterday.strftime('%B')} {yesterday.day}")
        text = (
            "*PORTAL ENTRY: Cuba announces measures. [https://apnews.example/x (AP)]"
            if mine
            else ""
        )
        return {"title": title, "revisions": [{"revid": 9, "slots": {"main": {"content": text}}}]}


class Model:
    def __init__(self, fail_on: str = "", chosen: int = 2) -> None:
        self.fail_on, self.chosen, self.asked = fail_on, chosen, []  # type: ignore[var-annotated]

    def generate(self, prompt: str) -> str:
        data = json.loads(prompt.split("\nDATA:\n", 1)[1])
        self.asked.append(data)
        key = "japon" if "Japón" in data["headlines"][0] else "cuba"
        if key == self.fail_on:
            raise LLMError("no answer")
        if "pages" in data:
            return json.dumps({"articles": [1, 2], "names": ["Cuba"]})
        line = {"en": "Our line", "es": "Nuestra línea"}
        return json.dumps(
            {
                "title": line,
                "now": line,
                "chosen": [
                    {"id": c["id"], "date": c["date"], "line": line, "relation": line}
                    for c in data["candidates"][: self.chosen]
                ],
                "others": {},
            }
        )


@pytest.fixture(autouse=True)
def no_pacing(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    if "slowly" in request.node.name:
        return
    monkeypatch.setattr("now.drafts.API_PACE_S", 0.0)
    monkeypatch.setattr("now.drafts.PORTAL_PACE_S", 0.0)


def run(
    tmp_path: Path, web: Web, model: Model | None = None, *extra: str, published: Path | None = None
) -> int:
    path = tmp_path / "sources.yaml"
    path.write_text(yaml.safe_dump({"sources": [source(s).model_dump() for s in "abc"]}))
    argv = [str(tmp_path / "out"), "--registry", str(path)]
    argv += ["--published", str(published or tmp_path / "published"), *extra]
    return main(argv, client=web.client(), provider=model or Model(), embedder=ByTopic())


def made(tmp_path: Path) -> list[str]:
    return sorted(p.name for p in (tmp_path / "out" / "drafts").glob("*"))


def state(tmp_path: Path) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = json.loads((tmp_path / "out" / "state.json").read_text())
    return found


def test_a_covered_affair_leaves_a_draft_a_sheet_and_a_state_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    web = Web()
    assert run(tmp_path, web) == 0
    year = (dt.datetime.now(dt.UTC) - dt.timedelta(hours=2)).year
    assert made(tmp_path) == [f"crisis-cuba-{year}.json", f"crisis-cuba-{year}.md"]
    load_dossier(tmp_path / "out" / "drafts" / f"crisis-cuba-{year}.json")
    assert state(tmp_path)[0]["articles"] == ["es:Crisis Cuba", "en:Crisis Cuba"]
    said = capsys.readouterr()
    everything = said.out + said.err + caplog.text
    assert "SECRET" not in everything and "WIKIPEDIA SENTENCE" not in everything
    assert "Our line" not in everything
    written = "".join(p.read_text() for p in (tmp_path / "out").rglob("*") if p.is_file())
    assert "SECRET" not in written and "WIKIPEDIA SENTENCE" not in written
    assert "PORTAL ENTRY" not in written


def test_the_log_counts_what_was_chosen_and_dropped_without_any_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, Web()) == 0
    out = capsys.readouterr().out
    assert (
        "milestones of es:Crisis Cuba: 2 chosen, 0 dropped for their date, "
        "0 rejected for copied words or an address, 0 of them left to write"
    ) in out
    assert "rewrite of" not in out  # nothing was rejected, so nothing was asked again
    assert "SECRET" not in out and "Our line" not in out


def test_the_sheet_says_there_are_lines_to_write() -> None:
    both_ = [candidate(1, "2026-12-01"), candidate(2, "2026-11-01")]
    chosen = selection(both_)
    d = build(GROUP, chosen, both_, TODAY, REGISTRY, "X")
    text = sheet(d, GROUP, chosen, both_, left_out=0, portal_read=True)
    assert "por redactar" not in text
    first = chosen.chosen[0].model_copy(update={"line": PENDING})
    left = chosen.model_copy(update={"chosen": [first, chosen.chosen[1]]})
    d = build(GROUP, left, both_, TODAY, REGISTRY, "X")
    text = sheet(d, GROUP, left, both_, left_out=0, portal_read=True)
    assert "Hay líneas por redactar" in text and not publishable(d)


class Copying(Model):
    """Its lines repeat the headline, and its second answer has nothing in it."""

    def generate(self, prompt: str) -> str:
        if "items" in json.loads(prompt.split("\nDATA:\n", 1)[1]):
            return "{}"
        found = json.loads(super().generate(prompt))
        for picked in found.get("chosen", []):
            picked["line"] = {"en": HEADLINE_RUN, "es": HEADLINE_RUN}
        return json.dumps(found)


def test_the_log_says_what_became_of_a_rewrite(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, Web(), Copying()) == 0
    out = capsys.readouterr().out
    assert (
        "rewrite of es:Crisis Cuba: 2 lines asked, 0 used, 0 copied again, 0 badly shaped, "
        "2 not answered; 0 answers ignored; failure: no list of lines"
    ) in out
    assert "SECRET" not in out


@pytest.mark.parametrize("waiting, recent", [(4, 0), (0, 2)])
def test_the_caps_ask_nothing_of_anyone(tmp_path: Path, waiting: int, recent: int) -> None:
    drafts = tmp_path / "out" / "drafts"
    drafts.mkdir(parents=True)
    for n in range(waiting):
        (drafts / f"w{n}.json").write_text("{}")
    today = dt.datetime.now(dt.UTC).date().isoformat()
    entries = [{"id": f"r{n}", "articles": [], "created": today} for n in range(recent)]
    (tmp_path / "out" / "state.json").write_text(json.dumps(entries))
    web, model = Web(), Model()
    assert run(tmp_path, web, model) == 0
    assert web.requests == [] and model.asked == []


def test_an_affair_already_drafted_or_published_is_not_repeated(tmp_path: Path) -> None:
    assert run(tmp_path, Web()) == 0
    for p in (tmp_path / "out" / "drafts").iterdir():
        p.unlink()  # discarded: the state remembers it
    model = Model()
    assert run(tmp_path, Web(), model) == 0
    assert made(tmp_path) == [] and all("candidates" not in data for data in model.asked)

    other = tmp_path / "second"
    published = other / "published"
    published.mkdir(parents=True)
    (published / "cuba.json").write_text(
        json.dumps({"evidence": [{"url": "https://en.wikipedia.org/wiki/Crisis_Cuba"}]})
    )
    assert run(other, Web(), published=published) == 0
    assert made(other) == []


def test_two_affairs_read_the_portal_once_and_stop_at_two(tmp_path: Path) -> None:
    web = Web(topics=("cuba", "japon"))
    assert run(tmp_path, web) == 0
    assert len(made(tmp_path)) == 4
    portal_requests = [q for q in web.wikipedia() if "titles" in q]
    assert len(portal_requests) == 8  # 365 days, 50 to a request


@pytest.mark.parametrize(
    "web, model",
    [
        (Web(("cuba", "japon"), refuse=("cuba",)), Model()),
        (Web(("cuba", "japon")), Model(fail_on="cuba")),
    ],
)
def test_one_affair_failing_does_not_cost_the_other(tmp_path: Path, web: Web, model: Model) -> None:
    assert run(tmp_path, web, model) == 0
    assert [name.split("-")[1] for name in made(tmp_path)] == ["japon", "japon"]


def test_a_refused_portal_is_not_retried_and_the_sheet_says_so(tmp_path: Path) -> None:
    web = Web(portal_status=429)
    assert run(tmp_path, web) == 0
    assert len([q for q in web.wikipedia() if "titles" in q]) == 1
    sheet_text = next((tmp_path / "out" / "drafts").glob("*.md")).read_text()
    assert "no se pudo leer" in sheet_text


def test_two_hundred_candidates_reach_the_model_as_150(tmp_path: Path) -> None:
    web, model = Web(sentences=200), Model()
    assert run(tmp_path, web, model) == 0
    listed = next(d for d in model.asked if "candidates" in d)["candidates"]
    assert len(listed) == 150
    assert not [c for c in listed if "PORTAL ENTRY" in c["text"]]
    assert "Quedaron fuera" in next((tmp_path / "out" / "drafts").glob("*.md")).read_text()


def test_fewer_than_two_milestones_is_no_draft(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, Web(), Model(chosen=1)) == 0
    assert made(tmp_path) == []
    assert "nothing to propose" in capsys.readouterr().out


def test_a_dry_run_writes_nothing_and_names_the_articles(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    model = Model()
    assert run(tmp_path, Web(), model, "--dry-run") == 0
    assert not (tmp_path / "out").exists()
    out = capsys.readouterr().out
    assert "3 outlets" in out and "es:Crisis Cuba" in out and "WIKIPEDIA SENTENCE" not in out
    assert all("candidates" not in data for data in model.asked)


def test_a_dry_run_shows_what_each_group_was_about(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, Web(), Model(), "--dry-run") == 0
    lines = capsys.readouterr().out.splitlines()
    shown = [line for line in lines if line.startswith("  - ")]
    assert shown and all(": SECRET " in line for line in shown)
    assert any(line.startswith("  - a: ") for line in shown)  # who said it


def test_a_headline_cannot_speak_for_the_log() -> None:
    # a feed's title is untrusted: a line break in it must not start a runner command
    hostile = replace(
        GROUP, items=(item("a").model_copy(update={"title": "x\n::error::y\x1b[31m"}),)
    )
    assert headlines(hostile) == ["  - a: x ::error::y[31m"]


def test_only_the_first_headlines_of_a_group_are_shown() -> None:
    many = replace(GROUP, items=tuple(item("a", n) for n in range(9)))
    assert len(headlines(many)) == 6 and headlines(many)[-1] == "  - and 4 more"


def test_a_missing_key_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("NOW_LLM_MODEL", "some-model")
    monkeypatch.delenv("NOW_LLM_PROVIDER", raising=False)
    web = Web()
    argv = [str(tmp_path / "out"), "--published", str(tmp_path / "p")]
    assert main(argv, client=web.client(), embedder=ByTopic()) == 2
    assert "GEMINI_API_KEY" in capsys.readouterr().err
    assert web.requests == []


def test_half_the_feeds_failing_writes_nothing(tmp_path: Path) -> None:
    assert run(tmp_path, Web(down=("a", "b"))) == 1
    assert not (tmp_path / "out").exists()


def test_a_429_ends_the_use_of_wikipedia(tmp_path: Path) -> None:
    web = Web(("cuba", "japon"), refuse=("cuba",), refusal=429)
    assert run(tmp_path, web) == 0
    assert made(tmp_path) == [] and len(web.wikipedia()) == 1


def test_the_portal_gives_candidates_from_the_first_fact_on(tmp_path: Path) -> None:
    web, model = Web(), Model()
    assert run(tmp_path, web, model) == 0
    listed = next(d for d in model.asked if "candidates" in d)["candidates"]
    assert [c for c in listed if "PORTAL ENTRY" in c["text"]]
    # the article's facts first, newest first
    assert [c["date"] for c in listed[:3]] == sorted((c["date"] for c in listed[:3]), reverse=True)
    assert "Quedaron fuera" not in next((tmp_path / "out" / "drafts").glob("*.md")).read_text()


def test_a_fact_of_today_is_never_offered(tmp_path: Path) -> None:
    class Today(Web):
        def article(self, title: str) -> str:
            now = spoken(dt.datetime.now(dt.UTC).date())
            late = f"On {now} WIKIPEDIA SENTENCE late about it.<ref>https://ref.example/l</ref>"
            return super().article(title) + "\n" + late

    model = Model()
    assert run(tmp_path, Today(), model) == 0
    listed = next(d for d in model.asked if "candidates" in d)["candidates"]
    assert not [c for c in listed if "late" in c["text"]]


def test_the_same_affair_is_drafted_once_in_a_run_and_across_runs(tmp_path: Path) -> None:
    class Same(Web):
        def handle(self, request: httpx.Request) -> httpx.Response:
            found = super().handle(request)
            if "generator" in str(request.url) and found.status_code == 200:
                # one Wikidata item under two names
                page = found.json()["query"]["pages"][0]
                page["pageprops"] = {"wikibase_item": "Q1"}
                return httpx.Response(200, json={"query": {"pages": [page]}})
            return found

    assert run(tmp_path, Same(("cuba", "japon"))) == 0
    assert len(made(tmp_path)) == 2  # one draft and its sheet
    assert "wd:Q1" in state(tmp_path)[0]["articles"]


def test_a_published_dossier_that_was_a_draft_is_recognised(tmp_path: Path) -> None:
    published = tmp_path / "published"
    published.mkdir()
    evidence = {
        "url": "https://es.wikipedia.org/w/index.php?oldid=5",
        "publisher": "Wikipedia",
        "title": "Crisis Cuba",
    }
    (published / "c.json").write_text(
        json.dumps({"title": {"es": "El ataque"}, "evidence": [evidence]})
    )
    model = Model()
    assert run(tmp_path, Web(), model, published=published) == 0
    assert made(tmp_path) == []
    assert next(d for d in model.asked if "pages" in d)["covered"] == ["El ataque"]


def test_known_affairs_do_not_use_up_the_run_and_chile_is_reached() -> None:
    def group(category: str, n: int) -> Group:
        return Group((item("a", n),), 3, category)

    groups = [group("mundo", n) for n in range(12)] + [group("chile", 20), group("chile", 21)]
    order = [g.category for g in _ordered(groups)]
    assert order[:5] == ["mundo", "chile", "mundo", "mundo", "chile"]
    assert [g.category for g in _ordered(groups[-2:])] == ["chile", "chile"]


def test_a_big_known_affair_leaves_room_for_the_next(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("now.drafts.MAX_GROUPS", 1)
    published = tmp_path / "published"
    published.mkdir()
    cuba = {"url": "https://es.wikipedia.org/wiki/Crisis_Cuba"}
    (published / "c.json").write_text(json.dumps({"evidence": [cuba]}))
    assert run(tmp_path, Web(("cuba", "japon")), published=published) == 0
    assert [name.split("-")[1] for name in made(tmp_path)] == ["japon", "japon"]


def test_only_the_groups_allowed_are_looked_at(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("now.drafts.MAX_GROUPS", 1)
    model = Model()
    assert run(tmp_path, Web(("cuba", "japon")), model, "--dry-run") == 0
    assert len(model.asked) == 1


def test_a_partly_full_queue_leaves_room_for_what_fits(tmp_path: Path) -> None:
    drafts = tmp_path / "out" / "drafts"
    drafts.mkdir(parents=True)
    for n in range(3):
        (drafts / f"w{n}.json").write_text("{}")
    old = (dt.datetime.now(dt.UTC).date() - dt.timedelta(8)).isoformat()
    entries = [{"id": f"r{n}", "articles": [], "created": old} for n in range(2)]
    (tmp_path / "out" / "state.json").write_text(json.dumps(entries))
    assert run(tmp_path, Web(("cuba", "japon"))) == 0
    assert len(list(drafts.glob("*.json"))) == 4


def test_a_dry_run_is_not_held_back_by_the_caps(tmp_path: Path) -> None:
    drafts = tmp_path / "out" / "drafts"
    drafts.mkdir(parents=True)
    for n in range(4):
        (drafts / f"w{n}.json").write_text("{}")
    model = Model()
    assert run(tmp_path, Web(), model, "--dry-run") == 0
    assert model.asked


def test_two_spellings_of_a_link_are_one_and_an_assumed_year_is_marked() -> None:
    one = candidate(1, "2026-12-01", refs=("https://r.example/x?utm_source=a",))
    two = candidate(2, "2026-11-01", refs=("https://r.example/x/",), year_assumed=True)
    d = build(GROUP, selection([one, two]), [one, two], TODAY, REGISTRY, "X")
    assert len([e for e in d.evidence if "r.example" in e.url]) == 1
    text = sheet(d, GROUP, selection([one, two]), [one, two], left_out=0, portal_read=True)
    assert text.count("año supuesto") == 1


def test_the_run_asks_wikipedia_slowly() -> None:
    assert drafts_module.PORTAL_PACE_S >= 6.0 and drafts_module.API_PACE_S >= 1.0


def test_the_portal_is_not_read_before_the_first_fact_of_the_article() -> None:
    today = dt.datetime.now(dt.UTC).date()

    class Old(Web):
        def day(self, title: str) -> dict[str, Any]:
            old = today - dt.timedelta(200)
            page = super().day(title)
            if title.endswith(f"{old.year} {old.strftime('%B')} {old.day}"):
                text = "*PORTAL OLD: Cuba did a thing. [https://apnews.example/o (AP)]"
                page["revisions"][0]["slots"]["main"]["content"] = text
            return page

    model = Model()
    with tempfile.TemporaryDirectory() as folder:
        assert run(Path(folder), Old(), model) == 0
    listed = next(d for d in model.asked if "candidates" in d)["candidates"]
    assert [c for c in listed if "PORTAL ENTRY" in c["text"]]
    assert not [c for c in listed if "PORTAL OLD" in c["text"]]
