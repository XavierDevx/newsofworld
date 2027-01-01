"""Context dossiers (Task 44, first slice): the format, its checks and the text output.

No database and no network: each failing case changes a copy of the fixture and loads it."""

import itertools
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from now.context import (
    PENDING,
    Dossier,
    is_draft,
    load_dossier,
    main,
    publishable,
    render_markdown,
    reviewed_links,
)
from now.context_export import export

FIXTURE = Path(__file__).parents[2] / "context" / "dossiers" / "los-bronces-2026.json"
Data = dict[str, Any]
LANGS = ("en", "es")


def raw() -> Data:
    data: Data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return data


def write(tmp_path: Path, data: Data) -> Path:
    path = tmp_path / "dossier.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def event(data: Data, event_id: str) -> Data:
    found: Data = next(e for e in data["events"] if e["id"] == event_id)
    return found


def evidence(data: Data, evidence_id: str) -> Data:
    found: Data = next(e for e in data["evidence"] if e["id"] == evidence_id)
    return found


def relation(data: Data, source: str, target: str) -> Data:
    found: Data = next(
        r for r in data["relations"] if (r["source"], r["target"]) == (source, target)
    )
    return found


def every_gap(data: Data) -> None:
    """For a test that rearranges the timeline: declares every pair of neighbours as a gap."""
    line = {"en": "test", "es": "prueba"}
    line_up = [*data["chain"], *data["now"]]
    data["gaps"] = [{"after": a, "before": b, "line": line} for a, b in itertools.pairwise(line_up)]


def cut_the_chain(data: Data) -> None:
    """Drops the only relation leading on from the 2024 charges, and the evidence it cited."""
    data["relations"].remove(relation(data, "sma-charges-2024", "sma-charges-2026"))
    data["evidence"].remove(evidence(data, "E16"))


def link(source: str, target: str) -> Data:
    line = {"en": "added by a test", "es": "agregado por una prueba"}
    return {
        "source": source,
        "target": target,
        "kind": "precedent",
        "basis": "inferred",
        "line": line,
        "evidence": [],
    }


def reject(data: Data, event_id: str) -> None:
    """Moves a chain event to the rejected list, with its relations."""
    data["chain"].remove(event_id)
    data["rejected"].append({"event": event_id, "reason": {"en": "test", "es": "prueba"}})
    data["relations"] = [r for r in data["relations"] if event_id not in (r["source"], r["target"])]


def two_event_chain(data: Data) -> None:
    for event_id in ("rca-approval-2007", "sma-sanction-2015", "dga-finding-2025"):
        reject(data, event_id)
    # E15 was cited only by a removed relation
    data["evidence"].remove(evidence(data, "E15"))


def same_day_relation(data: Data) -> None:
    event(data, "stoppage-2026")["date"] = "2026-12-22"
    data["relations"].append(link("stoppage-2026", "cde-lawsuit-2026"))


# the fixture


def test_fixture_loads() -> None:
    d = load_dossier(FIXTURE)
    assert (len(d.now), len(d.chain), len(d.rejected)) == (4, 5, 3)
    assert len(d.events) == 12
    assert len(d.relations) == 8
    assert len(d.evidence) == 23
    assert is_draft(d)
    assert not [r for r in d.relations if r.source == "sma-sanction-2015" and r.kind == "cause"]


def test_not_a_draft_once_every_link_was_opened(tmp_path: Path) -> None:
    data = raw()
    for item in data["evidence"]:
        item["checked"] = "opened"
    d = load_dossier(write(tmp_path, data))
    assert not is_draft(d)
    assert "Draft" not in render_markdown(d, "en")
    assert "Borrador" not in render_markdown(d, "es")


def test_models_are_frozen() -> None:
    d = load_dossier(FIXTURE)
    with pytest.raises(ValueError):
        d.id = "other"


# one failing case per check


def set_in(finder: Callable[[Data], Data], key: str, value: object) -> Callable[[Data], None]:
    def change(data: Data) -> None:
        finder(data)[key] = value

    return change


def on_event(event_id: str, key: str, value: object) -> Callable[[Data], None]:
    return set_in(lambda d: event(d, event_id), key, value)


def on_evidence(evidence_id: str, key: str, value: object) -> Callable[[Data], None]:
    return set_in(lambda d: evidence(d, evidence_id), key, value)


def on_top(key: str, value: object) -> Callable[[Data], None]:
    return set_in(lambda d: d, key, value)


def short_chain_without_a_gap(data: Data) -> None:
    two_event_chain(data)
    every_gap(data)
    data["unconfirmed"] = []


BAD: list[tuple[str, Callable[[Data], None], str]] = [
    # 1. ids and references
    ("duplicate event id", lambda d: d["events"].append(dict(d["events"][0])), "rca-approval-2007"),
    ("duplicate evidence id", lambda d: d["evidence"].append(dict(d["evidence"][0])), "E1"),
    ("unknown evidence id", on_event("permit-2023", "evidence", ["E3", "E99"]), "E99"),
    ("unknown evidence in position", lambda d: d["positions"][0]["evidence"].append("E98"), "E98"),
    ("unknown event in list", lambda d: d["rejected"].append({"event": "ghost", "reason": {"en": "a", "es": "b"}}), "ghost"),
    ("unknown event in relation", lambda d: d["relations"].append(link("ghost", "closure-2026")), "ghost"),
    ("unused evidence", lambda d: d["evidence"].append({**d["evidence"][0], "id": "E77"}), "E77"),
    ("event with no evidence", on_event("permit-2023", "evidence", []), "permit-2023"),
    ("event with four pieces of evidence", on_event("permit-2023", "evidence", ["E1", "E2", "E3", "E4"]), "permit-2023"),
    ("position with no evidence", lambda d: d["positions"][0].update(evidence=[]), "Chilean government"),
    # 2. each event in exactly one list
    ("event in two lists", lambda d: d["rejected"].append({**d["rejected"][0], "event": "first-discharge-2026"}), "first-discharge-2026"),
    ("event listed twice", lambda d: d["rejected"].append({**d["rejected"][0], "event": "closure-2026"}), "closure-2026"),
    ("event in no list", lambda d: d["rejected"].pop(0), "permit-2023"),
    # 3. dates
    ("chain not before now", on_event("first-discharge-2026", "date", "2026-12-17"), "first-discharge-2026"),
    ("chain out of date order", lambda d: d["chain"].reverse(), "chain"),
    ("now out of date order", lambda d: d["now"].reverse(), "now"),
    ("event after as_of", on_event("joint-plan-2026", "date", "2027-01-01"), "joint-plan-2026"),
    # 4. relations
    ("backward relation", lambda d: d["relations"].append(link("closure-2026", "stoppage-2026")), "closure-2026"),
    ("same-day relation", same_day_relation, "go forward"),
    ("relation to a rejected event", lambda d: d["relations"].append(link("permit-2023", "closure-2026")), "permit-2023"),
    ("repeated relation", lambda d: d["relations"].append(link("stoppage-2026", "closure-2026")), "stoppage-2026"),
    # 5. the chain leads to what happened
    ("chain event with no path to now", cut_the_chain, "sma-charges-2024"),
    # 6. gaps (the caps have their own tests)
    ("short chain with nothing unconfirmed", short_chain_without_a_gap, "unconfirmed"),
    # 7. urls, text and dates
    ("http link", on_evidence("E3", "url", "http://www.emol.com/x"), "E3"),
    ("link without host", on_evidence("E3", "url", "https:///x"), "E3"),
    ("link with a space", on_evidence("E3", "url", "https://www.emol.com/a b"), "E3"),
    ("link with parentheses", on_evidence("E3", "url", "https://www.emol.com/a_(b)"), "E3"),
    ("link with brackets", on_evidence("E3", "url", "https://www.emol.com/a[1]"), "E3"),
    ("link with angle brackets", on_evidence("E3", "url", "https://www.emol.com/<a>"), "E3"),
    ("link with a pipe", on_evidence("E3", "url", "https://www.emol.com/a|b"), "E3"),
    ("link with a newline", on_evidence("E3", "url", "https://www.emol.com/a\nb"), "E3"),
    ("link with user info", on_evidence("E3", "url", "https://user@www.emol.com/x"), "E3"),
    ("link with a bad port", on_evidence("E3", "url", "https://www.emol.com:abc/x"), "E3"),
    ("markup in a line", on_event("permit-2023", "line", {"en": "a <b>", "es": "b"}), "permit-2023"),
    ("pipe in a publisher", on_evidence("E3", "publisher", "Emol | x"), "E3"),
    ("control character in an actor", on_event("permit-2023", "actors", ["a\tb"]), "permit-2023"),
    ("line separator in a title", on_top("title", {"en": "a\u2028b", "es": "b"}), "title"),
    ("empty line", on_event("permit-2023", "line", {"en": "", "es": "b"}), "permit-2023"),
    ("line too long", on_event("permit-2023", "line", {"en": "a" * 241, "es": "b"}), "permit-2023"),
    ("month 13", on_event("permit-2023", "date", "2024-13"), "permit-2023"),
    ("30 February", on_event("permit-2023", "date", "2023-02-30"), "permit-2023"),
    ("date in another form", on_event("permit-2023", "date", "17/04/2023"), "permit-2023"),
    ("as_of as a number", on_top("as_of", 0), "as_of"),
    # text cannot carry links or Markdown
    ("address in a line", on_event("permit-2023", "line", {"en": "see https://x.example", "es": "b"}), "permit-2023"),
    ("other scheme in a line", on_event("permit-2023", "line", {"en": "a", "es": "ftp://x"}), "permit-2023"),
    ("www in a line", on_event("permit-2023", "line", {"en": "see WWW.x.example", "es": "b"}), "permit-2023"),
    ("www in a publisher", on_evidence("E3", "publisher", "www.emol.com"), "E3"),
    ("backslash in a publisher", on_evidence("E3", "publisher", "Emol\\"), "E3"),
    ("backtick in a line", on_event("permit-2023", "line", {"en": "a ` b", "es": "b"}), "permit-2023"),
    ("asterisk in a line", on_event("permit-2023", "line", {"en": "a *b*", "es": "b"}), "permit-2023"),
    ("underscore in a publisher", on_evidence("E3", "publisher", "_Emol_"), "E3"),
    ("blank line", on_event("permit-2023", "line", {"en": "   ", "es": "b"}), "permit-2023"),
    ("blank publisher", on_evidence("E3", "publisher", "  "), "E3"),
    # links and citations
    ("link with a backslash", on_evidence("E3", "url", "https://www.emol.com\\@x.example/a"), "E3"),
    ("link with a backslash in the path", on_evidence("E3", "url", "https://www.emol.com/a\\b"), "E3"),
    ("link to an IP address", on_evidence("E3", "url", "https://93.184.216.34/x"), "E3"),
    ("link to a numeric host", on_evidence("E3", "url", "https://2130706433/x"), "E3"),
    ("link to a hex host", on_evidence("E3", "url", "https://0x7f000001/x"), "E3"),
    ("link to a dot-only host", on_evidence("E3", "url", "https://./x"), "E3"),
    ("evidence repeated in an event", on_event("permit-2023", "evidence", ["E3", "E3"]), "permit-2023"),
    ("one link under two ids", lambda d: evidence(d, "E2").update(url=evidence(d, "E1")["url"] + "/"), "E2"),
    ("position actor in one language", lambda d: d["positions"][0].update(actor="Chilean government"), "actor"),
    # the format
    ("article text field", on_event("permit-2023", "body", "full text"), "permit-2023"),
    ("unknown relation kind", lambda d: relation(d, "stoppage-2026", "closure-2026").update(kind="sequel"), "stoppage-2026"),
    ("stated without evidence", lambda d: relation(d, "stoppage-2026", "closure-2026").update(basis="stated"), "stoppage-2026"),
]  # fmt: skip


@pytest.mark.parametrize(
    ("change", "named"), [(c, n) for _, c, n in BAD], ids=[name for name, _, _ in BAD]
)
def test_invalid_dossier_is_refused(
    tmp_path: Path, change: Callable[[Data], None], named: str
) -> None:
    data = raw()
    change(data)
    with pytest.raises(ValueError) as err:
        load_dossier(write(tmp_path, data))
    assert named in str(err.value)
    assert "\n" not in str(err.value)


# 6. caps: each dossier is valid apart from the list length


def test_at_most_five_chain_events(tmp_path: Path) -> None:
    data = raw()
    data["rejected"] = [r for r in data["rejected"] if r["event"] != "joint-plan-2026"]
    data["chain"].insert(4, "joint-plan-2026")
    data["relations"].append(link("joint-plan-2026", "cde-lawsuit-2026"))
    every_gap(data)
    with pytest.raises(ValueError, match="chain.*at most 5"):
        load_dossier(write(tmp_path, data))
    reject(data, "dga-finding-2025")
    every_gap(data)
    assert len(load_dossier(write(tmp_path, data)).chain) == 5


def test_at_most_four_current_events(tmp_path: Path) -> None:
    data = raw()
    data["events"].append({**event(data, "closure-2026"), "id": "extra", "date": "2026-12-24"})
    data["now"].append("extra")
    with pytest.raises(ValueError, match="now.*at most 4"):
        load_dossier(write(tmp_path, data))
    data["events"].pop()
    data["now"].pop()
    assert len(load_dossier(write(tmp_path, data)).now) == 4


def test_at_least_one_current_event(tmp_path: Path) -> None:
    data = raw()
    only = event(data, "closure-2026")
    data.update(events=[only], now=[], chain=[], relations=[], positions=[])
    data["rejected"] = [{"event": only["id"], "reason": {"en": "test", "es": "prueba"}}]
    data["evidence"] = [evidence(data, "E13")]
    data["gaps"] = []
    with pytest.raises(ValueError, match="now.*at least 1"):
        load_dossier(write(tmp_path, data))
    data.update(now=["closure-2026"], rejected=[])
    assert load_dossier(write(tmp_path, data)).now == ["closure-2026"]


def test_text_is_stripped_before_its_length_is_checked(tmp_path: Path) -> None:
    data = raw()
    event(data, "permit-2023")["line"]["en"] = f"  {'a' * 240}  "
    d = load_dossier(write(tmp_path, data))
    assert next(e for e in d.events if e.id == "permit-2023").line.en == "a" * 240


def test_short_chain_with_a_stated_gap_loads(tmp_path: Path) -> None:
    data = raw()
    two_event_chain(data)
    every_gap(data)
    assert len(load_dossier(write(tmp_path, data)).chain) == 2


@pytest.mark.parametrize(("start", "ok"), [("2024-12-31", False), ("2025-01-01", True)])
def test_a_month_date_lasts_the_whole_month(tmp_path: Path, start: str, ok: bool) -> None:
    """`2024-12` in the chain ends on 31 December, so what happened must start after that."""
    data = raw()
    data["now"] = ["closure-2026"]
    data["chain"] = ["sma-charges-2024"]
    event(data, "sma-charges-2024")["date"] = "2024-12"
    data["events"] = [event(data, "sma-charges-2024"), event(data, "closure-2026")]
    event(data, "closure-2026")["date"] = start
    data["relations"] = [link("sma-charges-2024", "closure-2026")]
    data["positions"] = []
    data["rejected"] = []
    data["evidence"] = [e for e in data["evidence"] if e["id"] in ("E4", "E13", "E20", "E21")]
    every_gap(data)
    if ok:
        load_dossier(write(tmp_path, data))
    else:
        with pytest.raises(ValueError, match="sma-charges-2024"):
            load_dossier(write(tmp_path, data))


@pytest.mark.parametrize(
    ("first", "second", "ok"),
    [("2024-12", "2024-12-31", True), ("2024-12-31", "2024-12", False), ("2024-12", "2025-01-01", True)],
)  # fmt: skip
def test_a_month_date_sorts_by_its_first_day(
    tmp_path: Path, first: str, second: str, ok: bool
) -> None:
    data = raw()
    event(data, "sma-sanction-2015")["date"] = first
    event(data, "sma-charges-2024")["date"] = second
    if ok:
        load_dossier(write(tmp_path, data))
    else:
        with pytest.raises(ValueError, match="chain"):
            load_dossier(write(tmp_path, data))


# output

LABELS = {
    "en": {
        "draft": "Draft:",
        "now": "## What happened",
        "chain": "## How we got here",
        "end": "End of the road",
        "positions": "## Positions",
        "unconfirmed": "## Unconfirmed",
        "basis": ("inferred", "stated, per a search summary", "stated by the source"),
        "uncited": "No linked source supports these notes.",
        "none": "No supported antecedent was found.",
    },
    "es": {
        "draft": "Borrador:",
        "now": "## Qué pasó",
        "chain": "## Cómo llegamos aquí",
        "end": "Fin del camino",
        "positions": "## Posturas",
        "unconfirmed": "## Sin confirmar",
        "basis": (
            "inferido",
            "lo dice la fuente, según un resumen de búsqueda",
            "lo dice la fuente",
        ),
        "uncited": "Ningún enlace respalda estas notas.",
        "none": "No se encontró ningún antecedente respaldado.",
    },
}


def rows(text: str) -> list[str]:
    """Table rows of the chain, without the header and its rule."""
    return [ln for ln in text.splitlines() if ln.startswith("|")][2:]


@pytest.mark.parametrize("lang", LANGS)
def test_output(lang: str) -> None:
    d = load_dossier(FIXTURE)
    text = render_markdown(d, "en" if lang == "en" else "es")
    labels = LABELS[lang]
    events = {e.id: e for e in d.events}
    urls = {e.id: e.url for e in d.evidence}

    def line(event_id: str) -> str:
        found: str = getattr(events[event_id].line, lang)
        return found

    assert text.startswith(f"# {getattr(d.title, lang)}\n")
    assert "2026-12-28" in text
    order = [
        text.index(str(labels[k]))
        for k in ("draft", "now", "chain", "end", "positions", "unconfirmed")
    ]
    assert order == sorted(order)

    table = rows(text)
    assert len(table) == 5
    for row, event_id in zip(table, d.chain, strict=True):
        assert events[event_id].date in row
        assert line(event_id) in row
        assert any(f"]({urls[i]})" in row for i in events[event_id].evidence)
        assert any(f"({b}" in row for b in labels["basis"])
    for event_id in d.now:
        assert line(event_id) in text
    for r in d.relations:
        assert getattr(r.line, lang) in text
        for i in r.evidence:
            assert urls[i] in text
    for item in d.unconfirmed:
        assert getattr(item, lang) in text
    assert text.index(str(labels["unconfirmed"])) < text.index(str(labels["uncited"]))
    assert text.index(str(labels["uncited"])) < text.index(getattr(d.unconfirmed[0], lang))
    for rejected in d.rejected:
        assert line(rejected.event) not in text
        assert getattr(rejected.reason, lang) not in text
        for i in events[rejected.event].evidence:
            assert urls[i] not in text
    positions = [
        text.index(getattr(p.line, lang)) for p in sorted(d.positions, key=lambda p: not p.local)
    ]
    assert positions == sorted(positions)
    assert str(labels["none"]) not in text


E4 = "https://www.business-humanrights.org/en/latest-news/chile-environmental-regulator-filed-four-charges-against-los-bronces-for-noncompliance-with-environmental-permit"
E13 = "https://www.latercera.com/nacional/noticia/sernageomin-ordena-clausura-temporal-de-los-bronces-hasta-que-cumpla-exigencias-solicitadas/"
E16 = "https://www.reporteminero.cl/noticia/noticias/2026/12/sma-formula-cargos-los-bronces-arriesga-13-8-millones"
E19 = "https://www.elmostrador.cl/noticias/pais/2026/12/23/anglo-american-pide-rechazar-cautelares-del-cde-y-descarta-culpa-o-dolo-por-dano-al-mapocho/"
E20 = "https://snifa.sma.gob.cl/Sancionatorio/Ficha/3981"
E21 = "https://portal.sma.gob.cl/index.php/sma-formula-cuatro-cargos-en-contra-de-la-empresa-anglo-american-sur-s-a-titular-del-proyecto-minero-los-bronces-por-incumplimientos-a-sus-permisos-ambientales/"
E22 = "https://interferencia.cl/articulos/informe-de-la-dga-sugiere-que-relave-de-anglo-american-contamino-el-rio-mapocho-y-sus"

EXACT = {
    "en": [
        # a current event
        (
            "- **D.** 2026-12-23 (official act): The mining regulator, Sernageomin, orders a temporary "
            f"closure until its safety demands are met. [La Tercera]({E13})"
        ),
        # a chain row with a stated relation
        (
            "| 3 | 2024-12-20 | The SMA files four charges, among them alleged failures to give a "
            "definitive solution to acid drainage at the Donoso waste dump and to set up a system to "
            "return the captured acid water. (official act) | → A: precedent (stated, per a search "
            "summary): The company already used a compliance programme in the earlier case, so it "
            f"cannot use one now. [Reporte Minero]({E16}) | [SMA]({E21}), [SMA (SNIFA)]({E20}), "
            f"[Business & Human Rights Resource Centre]({E4}) |"
        ),
        # a chain row with an inferred relation
        (
            "| 4 | 2025-06-02 | A DGA report suggests high copper, manganese and arsenic in the "
            "Mapocho could come from Anglo American's Pérez Caldera tailings dam, Interferencia "
            "reports; the company says it recorded no operational incident affecting quality. "
            "(reported) "
            "| → 5: precedent (inferred): An earlier warning about the same river, concerning a "
            "different facility; nothing read connects it with the discharges. "
            f"| [Interferencia]({E22}) |"
        ),
        # a position
        (
            "- **Anglo American:** Asks the court to reject the precautionary measures and denies "
            f"intent or fault. [El Mostrador]({E19})"
        ),
    ],
    "es": [
        (
            "- **D.** 2026-12-23 (acto oficial): Sernageomin ordena la clausura temporal hasta que se "
            f"cumplan sus exigencias de seguridad. [La Tercera]({E13})"
        ),
        (
            "| 3 | 2024-12-20 | La SMA formula cuatro cargos, entre ellos no haber dado "
            "presuntamente una solución definitiva al drenaje ácido del botadero Donoso ni un sistema "
            "para devolver las aguas ácidas captadas. (acto oficial) | → A: precedente (lo dice la "
            "fuente, según un resumen de búsqueda): La empresa ya usó un programa de cumplimiento en "
            f"el caso anterior, así que ahora no puede usar otro. [Reporte Minero]({E16}) "
            f"| [SMA]({E21}), [SMA (SNIFA)]({E20}), [Business & Human Rights Resource Centre]({E4}) |"
        ),
        (
            "| 4 | 2025-06-02 | Según Interferencia, un informe de la DGA sugiere que el alto cobre, "
            "manganeso y arsénico en el Mapocho podría venir del relave Pérez Caldera de Anglo "
            "American; la empresa dice no registrar incidentes operacionales que la afectaran. "
            "(reportado) | → 5: "
            "precedente (inferido): Una alerta anterior sobre el mismo río, por una instalación "
            f"distinta; nada de lo leído la conecta con las descargas. | [Interferencia]({E22}) |"
        ),
        (
            "- **Anglo American:** Pide al tribunal rechazar las medidas cautelares y niega dolo o "
            f"culpa. [El Mostrador]({E19})"
        ),
    ],
}


@pytest.mark.parametrize("lang", LANGS)
def test_exact_lines(lang: str) -> None:
    text = render_markdown(load_dossier(FIXTURE), "en" if lang == "en" else "es")
    printed = text.splitlines()
    for expected in EXACT[lang]:
        assert expected in printed


@pytest.mark.parametrize(
    ("lang", "label", "other"),
    [
        ("en", "(stated by the source)", "(stated, per a search summary)"),
        ("es", "(lo dice la fuente)", "(lo dice la fuente, según un resumen de búsqueda)"),
    ],
)
def test_stated_by_the_source_needs_an_opened_link(
    tmp_path: Path, lang: str, label: str, other: str
) -> None:
    data = raw()
    evidence(data, "E16")["checked"] = "opened"
    text = render_markdown(load_dossier(write(tmp_path, data)), "en" if lang == "en" else "es")
    row_2024 = rows(text)[2]
    assert label in row_2024
    assert other not in row_2024
    assert other in rows(text)[4]


def test_positions_are_named_in_the_output_language() -> None:
    d = load_dossier(FIXTURE)
    assert "**Gobierno de Chile:**" in render_markdown(d, "es")
    assert "**Chilean government:**" in render_markdown(d, "en")


def test_local_positions_come_first_whatever_the_file_order(tmp_path: Path) -> None:
    data = raw()
    data["positions"].reverse()
    text = render_markdown(load_dossier(write(tmp_path, data)), "en")
    assert text.index("Greenpeace Chile") < text.index("Anglo American:")
    assert text.index("Chilean government") < text.index("Anglo American:")


@pytest.mark.parametrize("lang", LANGS)
def test_output_with_an_empty_chain(tmp_path: Path, lang: str) -> None:
    data = raw()
    for event_id in list(data["chain"]):
        reject(data, event_id)
    cited = {i for e in data["events"] for i in e["evidence"]}
    cited |= {i for p in data["positions"] for i in p["evidence"]}
    data["evidence"] = [e for e in data["evidence"] if e["id"] in cited]
    every_gap(data)
    d: Dossier = load_dossier(write(tmp_path, data))
    text = render_markdown(d, "en" if lang == "en" else "es")
    assert str(LABELS[lang]["none"]) in text
    assert str(LABELS[lang]["end"]) in text
    assert not rows(text)


# command line


@pytest.mark.parametrize("lang", LANGS)
def test_main_prints(capsys: pytest.CaptureFixture[str], lang: str) -> None:
    assert main([str(FIXTURE), "--lang", lang]) == 0
    out, err = capsys.readouterr()
    assert str(LABELS[lang]["end"]) in out
    assert err == ""


@pytest.mark.parametrize(
    "content",
    [None, b"{not json", b"[]", b"\xff\xfe", b'{"id": "x"}', b"[" * 100_000],
    ids=["missing", "bad json", "not an object", "not utf-8", "missing fields", "too deep"],
)
def test_main_on_an_invalid_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: bytes | None
) -> None:
    path = tmp_path / "bad.json"
    if content is not None:
        path.write_bytes(content)
    assert main([str(path)]) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert len(err.splitlines()) == 1
    assert "Traceback" not in err


CONCEPT: Data = {
    "id": "Q1234",
    "name": {"en": "n", "es": "n"},
    "why": {"en": "w", "es": "w"},
    "evidence": ["E1"],
}


@pytest.mark.parametrize(
    "change, message",
    [
        ({"id": "copper"}, r"concepts\.0\.id"),
        ({"id": "Q298"}, "too broad"),
        ({"evidence": ["nope"]}, "unknown evidence id"),
        ({"evidence": []}, r"concepts\.0"),
    ],
)
def test_a_bad_concept_is_refused(tmp_path: Path, change: Data, message: str) -> None:
    data = raw()
    data["concepts"] = [CONCEPT | change]
    with pytest.raises(ValueError, match=message):
        load_dossier(write(tmp_path, data))


def test_a_good_concept_loads_and_counts_as_using_its_evidence(tmp_path: Path) -> None:
    data = raw()
    data["evidence"].append(
        {"id": "C1", "url": "https://example.org/c", "publisher": "P", "checked": "opened"}
    )
    data["concepts"] = [CONCEPT | {"evidence": ["C1"]}]
    assert load_dossier(write(tmp_path, data)).concepts[0].id == "Q1234"


def test_a_repeated_concept_is_refused(tmp_path: Path) -> None:
    data = raw()
    data["concepts"] = [CONCEPT, CONCEPT]
    with pytest.raises(ValueError, match="duplicate concept id"):
        load_dossier(write(tmp_path, data))


def test_a_gap_joins_neighbours_of_the_timeline(tmp_path: Path) -> None:
    data = raw()
    first, _, third = data["chain"][:3]
    line = {"en": "nothing gathered", "es": "nada reunido"}
    shipped = data["gaps"]
    # the last antecedent and the first current fact are neighbours too
    last = {"after": data["chain"][-1], "before": data["now"][0], "line": line}
    data["gaps"] = [*shipped, last]
    assert len(load_dossier(write(tmp_path, data)).gaps) == len(shipped) + 1
    data["gaps"] = [*shipped, {"after": first, "before": third, "line": line}]
    with pytest.raises(ValueError, match="not neighbours"):
        load_dossier(write(tmp_path, data))
    data["gaps"] = [*shipped, last, last]
    with pytest.raises(ValueError, match="repeated"):
        load_dossier(write(tmp_path, data))


def test_a_cause_must_be_stated_by_a_source(tmp_path: Path) -> None:
    data = raw()
    found = next(r for r in data["relations"] if r["kind"] == "cause")
    found["basis"] = "inferred"
    with pytest.raises(ValueError, match="a cause must be stated"):
        load_dossier(write(tmp_path, data))


@pytest.mark.parametrize(
    ("lang", "left"),
    [
        ("es", PENDING.es),
        ("en", PENDING.en),
        ("es", "(por redactar)."),
        ("es", "Por  redactar"),
        ("en", "To be written"),
    ],
)
@pytest.mark.parametrize("where", ["events", "relations"])
def test_a_line_still_to_be_written_is_never_published(
    tmp_path: Path, where: str, lang: str, left: str
) -> None:
    data = raw()
    for item in data["evidence"]:
        item["checked"] = "reviewed"
    data["licence"] = "CC BY-SA 4.0"
    assert publishable(load_dossier(write(tmp_path, data)))
    data[where][-1]["line"][lang] = left
    assert not publishable(load_dossier(write(tmp_path, data)))
    # a preview export marks it as a draft, which `npm run build` refuses
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / f"{data['id']}.json").write_text(json.dumps(data), encoding="utf-8")
    export(tmp_path / "src", tmp_path / "out", drafts=True)
    index = json.loads((tmp_path / "out" / "index.json").read_text("utf-8"))
    page = json.loads((tmp_path / "out" / f"{data['id']}.json").read_text("utf-8"))
    assert index[0]["draft"] is True and page["draft"] is True


def test_publishable_only_when_every_link_is_reviewed(tmp_path: Path) -> None:
    data = raw()
    assert not publishable(load_dossier(write(tmp_path, data)))
    for item in data["evidence"]:
        item["checked"] = "opened"
    opened = load_dossier(write(tmp_path, data))
    assert not is_draft(opened) and not publishable(opened)
    for item in data["evidence"]:
        item["checked"] = "reviewed"
        item["title"] = "A headline"
    unlicensed = load_dossier(write(tmp_path, data))
    assert reviewed_links(unlicensed) and not publishable(unlicensed)  # no licence chosen
    data["licence"] = "CC BY-SA 4.0"
    reviewed = load_dossier(write(tmp_path, data))
    assert publishable(reviewed) and not is_draft(reviewed)
    assert "según un resumen" not in render_markdown(reviewed, "es")


def test_a_long_empty_stretch_must_be_declared_as_a_gap(tmp_path: Path) -> None:
    data = raw()
    data["gaps"] = []
    with pytest.raises(ValueError, match="needs a gap"):
        load_dossier(write(tmp_path, data))


@pytest.mark.parametrize(
    "path, limit",
    [("title", 80), ("concept name", 60), ("concept other", 60)],
)
def test_what_the_graph_draws_is_short(tmp_path: Path, path: str, limit: int) -> None:
    data = raw()
    long = {"en": "x" * (limit + 1), "es": "x"}
    if path == "title":
        data["title"] = long
    else:
        data["concepts"] = [CONCEPT | {path.split()[1]: long}]
    with pytest.raises(ValueError, match=f"at most {limit}"):
        load_dossier(write(tmp_path, data))


@pytest.mark.parametrize("lang", LANGS)
def test_the_review_text_shows_concepts_and_gaps(tmp_path: Path, lang: str) -> None:
    data = raw()
    data["concepts"] = [CONCEPT | {"why": {"en": "why it joins", "es": "por qué une"}}]
    data["gaps"][0]["line"] = {"en": "an empty stretch", "es": "un tramo vacío"}
    out = render_markdown(load_dossier(write(tmp_path, data)), lang)  # type: ignore[arg-type]
    assert ("why it joins" if lang == "en" else "por qué une") in out
    assert ("an empty stretch" if lang == "en" else "un tramo vacío") in out


def test_an_unopened_link_is_accepted_and_is_not_publishable(tmp_path: Path) -> None:
    data = raw()
    for item in data["evidence"]:
        item["checked"] = "unopened"
    data["licence"] = "CC BY-SA 4.0"
    d = load_dossier(write(tmp_path, data))
    assert is_draft(d)
    assert not reviewed_links(d)
    assert not publishable(d)
    for lang, notice in (("en", "Draft"), ("es", "Borrador")):
        text = render_markdown(d, lang)
        assert notice in text
        # nothing was read from a search summary: the text must not say so
        assert "summar" not in text.split("\n## ")[0] and "resúmenes" not in text.split("\n## ")[0]


def test_a_statement_from_an_unopened_link_does_not_claim_a_search_summary(tmp_path: Path) -> None:
    data = raw()
    for item in data["evidence"]:
        item["checked"] = "unopened"
    text = render_markdown(load_dossier(write(tmp_path, data)), "en")
    assert "stated, by a source not yet opened" in text
    assert "search summary" not in text
