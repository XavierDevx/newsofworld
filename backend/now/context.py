"""Context dossiers (Task 44): what happened, how we got here, and the evidence for each line.

A dossier is one small JSON file written in our own words. This module loads it, refuses one whose
references or dates do not hold together, and prints it as Markdown. It uses no database, no
network and no LLM, and the format has no field for article text.

    python -m now.context FILE --lang es
"""

import argparse
import calendar
import datetime as dt
import ipaddress
import itertools
import json
import re
import sys
import unicodedata
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from now.urls import canonicalize_url

Lang = Literal["en", "es"]
Status = Literal["official_act", "reported", "alleged"]
Kind = Literal["cause", "precedent", "reaction", "escalation"]
Basis = Literal["inferred", "stated"]

_DATE = re.compile(r"([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2}))?)?")
# characters that would break a table, a link or the emphasis of the Markdown output
_MARKUP = set("<>[]|\\`*_")
_URL_FORBIDDEN = set("<>[](){}|\\")
_NUMBER = re.compile(r"[0-9]+|0x[0-9a-f]*")
_UNPRINTABLE = {"Cc", "Cf", "Zl", "Zp"}
# Wikidata items too broad to join two events: they would connect almost everything.
# Chile, United States, Cuba, Venezuela, Russia, China, Iran
# a longer stretch with nothing gathered has to be said, never drawn as a continuous line
GAP_DAYS = 90
# what the graph draws in a box of fixed size
TITLE_MAX, BOX_MAX = 80, 60
BROAD_CONCEPTS = frozenset({"Q298", "Q30", "Q241", "Q717", "Q159", "Q148", "Q794"})


def _clean(value: str) -> str:
    if any(c in _MARKUP or unicodedata.category(c) in _UNPRINTABLE for c in value):
        raise ValueError("control characters and <>[]|\\`*_ are not allowed")
    # only the evidence links: an address written in a line would become a link of its own
    if "://" in value or "www." in value.lower():
        raise ValueError("text holds no web address")
    return value


def _https(url: str) -> str:
    # checked on the raw string: urlsplit silently drops tabs and newlines
    if any(
        c in _URL_FORBIDDEN or c.isspace() or unicodedata.category(c) in _UNPRINTABLE for c in url
    ):
        raise ValueError("a link has no spaces, brackets, backslashes or control characters")
    parts = urlsplit(url)
    _ = parts.port  # raises ValueError on a port that is not a number
    if parts.scheme != "https" or not parts.hostname or "@" in parts.netloc:
        raise ValueError("a link is https, with a host and no user info")
    if _is_bare_address(parts.hostname):
        raise ValueError("a link names a host, not an address or dots")
    return url


def _is_bare_address(host: str) -> bool:
    labels = host.strip(".").split(".")
    # a numeric last label also covers short and whole-number forms of IPv4
    if not labels[-1] or _NUMBER.fullmatch(labels[-1]):
        return True
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def period(value: str) -> tuple[dt.date, dt.date]:
    """First and last day covered by `YYYY`, `YYYY-MM` or `YYYY-MM-DD`."""
    match = _DATE.fullmatch(value)
    if not match:
        raise ValueError("a date is YYYY, YYYY-MM or YYYY-MM-DD")
    year, month, day = (int(part) if part else None for part in match.groups())
    assert year is not None
    if month is None:
        return dt.date(year, 1, 1), dt.date(year, 12, 31)
    first = dt.date(year, month, 1 if day is None else day)
    if day is None:
        return first, dt.date(year, month, calendar.monthrange(year, month)[1])
    return first, first


def _date(value: str) -> str:
    period(value)
    return value


# stripped first, so a blank string is empty and padding does not count towards the limit
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1), AfterValidator(_clean)
]
Line = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=240),
    AfterValidator(_clean),
]


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Text(_Record):
    """Our own words, in both languages."""

    en: Line
    es: Line


# stands where a draft has no line of its own: a person writes it before the dossier is published
PENDING = Text(en="(To be written)", es="(Por redactar)")


class Evidence(_Record):
    id: Name
    url: Annotated[str, AfterValidator(_https)]
    publisher: Name
    title: Name | None = None
    # "unopened": a link collected by code. "search_summary": not opened either, and what it says
    # comes from a summary. "opened": whoever wrote the dossier read it. "reviewed": a person did too
    checked: Literal["unopened", "search_summary", "opened", "reviewed"]


Cited = Annotated[list[Name], Field(min_length=1, max_length=3)]


class Event(_Record):
    id: Name
    date: Annotated[str, AfterValidator(_date)]
    line: Text
    status: Status
    actors: list[Name]
    places: list[Name]
    evidence: Cited


class Relation(_Record):
    """From an earlier event to a later one."""

    source: Name
    target: Name
    kind: Kind
    basis: Basis
    line: Text
    evidence: list[Name] = Field(default_factory=list)


class Position(_Record):
    actor: Text
    local: bool
    line: Text
    evidence: Cited


class Rejected(_Record):
    event: Name
    reason: Text


class Concept(_Record):
    """Something that can join this event to others, named by its Wikidata item."""

    id: Annotated[str, StringConstraints(pattern=r"^Q[1-9][0-9]*$")]
    name: Text
    why: Text
    evidence: Cited
    other: Text | None = None  # the event it leads to, when that one has no dossier


class Gap(_Record):
    """A stretch of the timeline with nothing gathered, between two neighbours."""

    after: Name
    before: Name
    line: Text


class Dossier(_Record):
    id: Name
    title: Text
    as_of: dt.date
    evidence: list[Evidence]
    events: list[Event]
    now: Annotated[list[Name], Field(min_length=1, max_length=4)]
    chain: Annotated[list[Name], Field(max_length=5)]
    relations: list[Relation]
    positions: list[Position]
    unconfirmed: list[Text]
    rejected: list[Rejected]
    licence: Name | None = None  # chosen before publishing
    concepts: Annotated[list[Concept], Field(max_length=8)] = Field(default_factory=list)
    gaps: list[Gap] = Field(default_factory=list)

    @field_validator("as_of", mode="before")
    @classmethod
    def _full_date(cls, value: object) -> object:
        # pydantic alone would also take a timestamp number
        if isinstance(value, str) and len(value) == 10:
            return period(value)[0]
        if type(value) is dt.date:
            return value
        raise ValueError("as_of is a date, YYYY-MM-DD")

    @model_validator(mode="after")
    def _holds_together(self) -> "Dossier":
        self._check_references()
        self._check_lists()
        self._check_dates()
        self._check_relations()
        self._check_paths()
        self._check_concepts_and_gaps()
        if len(self.chain) < 3 and not self.unconfirmed:
            raise ValueError("a chain of fewer than 3 needs an unconfirmed entry stating the gap")
        self._check_long_stretches()
        return self

    def _check_long_stretches(self) -> None:
        spans = {e.id: period(e.date) for e in self.events}
        said = {(g.after, g.before) for g in self.gaps}
        for after, before in itertools.pairwise([*self.chain, *self.now]):
            empty = (spans[before][0] - spans[after][1]).days
            if empty > GAP_DAYS and (after, before) not in said:
                raise ValueError(f"{after!r} -> {before!r}: {empty} days apart, needs a gap")

    def _check_references(self) -> None:
        events = _unique("event", (e.id for e in self.events))
        known = _unique("evidence", (e.id for e in self.evidence))
        listed = [*self.now, *self.chain, *(r.event for r in self.rejected)]
        ends = [end for r in self.relations for end in (r.source, r.target)]
        for ref in [*listed, *ends]:
            if ref not in events:
                raise ValueError(f"unknown event id {ref!r}")
        citing = [
            *((f"event {e.id!r}", e.evidence) for e in self.events),
            *((f"relation {r.source!r} -> {r.target!r}", r.evidence) for r in self.relations),
            *((f"position of {p.actor.en!r}", p.evidence) for p in self.positions),
            *((f"concept {c.id!r}", c.evidence) for c in self.concepts),
        ]
        used: set[str] = set()
        for owner, refs in citing:
            if len(set(refs)) < len(refs):
                raise ValueError(f"{owner}: evidence cited twice")
            for ref in refs:
                if ref not in known:
                    raise ValueError(f"{owner}: unknown evidence id {ref!r}")
                used.add(ref)
        links: dict[str, str] = {}
        for evidence in self.evidence:
            if evidence.id not in used:
                raise ValueError(f"unused evidence {evidence.id!r}")
            first = links.setdefault(canonicalize_url(evidence.url), evidence.id)
            if first != evidence.id:
                raise ValueError(f"evidence {evidence.id!r} repeats the link of {first!r}")
        for r in self.relations:
            if r.basis == "stated" and not r.evidence:
                raise ValueError(f"relation {r.source!r} -> {r.target!r} is stated: cite it")

    def _check_lists(self) -> None:
        listed = [*self.now, *self.chain, *(r.event for r in self.rejected)]
        for event in self.events:
            if listed.count(event.id) != 1:
                raise ValueError(f"event {event.id!r} must be in one of now, chain or rejected")

    def _check_dates(self) -> None:
        spans = {e.id: period(e.date) for e in self.events}
        for name, ids in (("now", self.now), ("chain", self.chain)):
            for before, after in itertools.pairwise(ids):
                if spans[after][0] < spans[before][0]:
                    raise ValueError(f"{name} is not in date order at {after!r}")
        earliest = spans[self.now[0]][0]
        for event_id in self.chain:
            if spans[event_id][1] >= earliest:
                raise ValueError(f"chain event {event_id!r} does not end before what happened")
        for event_id, (start, _) in spans.items():
            if start > self.as_of:
                raise ValueError(f"event {event_id!r} starts after as_of")

    def _check_relations(self) -> None:
        start = {e.id: period(e.date)[0] for e in self.events}
        shown = {*self.now, *self.chain}
        pairs: set[tuple[str, str]] = set()
        for r in self.relations:
            name = f"relation {r.source!r} -> {r.target!r}"
            if r.source not in shown or r.target not in shown:
                raise ValueError(f"{name} joins a rejected event")
            if start[r.source] >= start[r.target]:
                raise ValueError(f"{name} does not go forward in time")
            if (r.source, r.target) in pairs:
                raise ValueError(f"{name} is repeated")
            pairs.add((r.source, r.target))
            if r.kind == "cause" and r.basis != "stated":
                raise ValueError(f"{name}: a cause must be stated by a source")

    def _check_concepts_and_gaps(self) -> None:
        _unique("concept", (c.id for c in self.concepts))
        for c in self.concepts:
            if c.id in BROAD_CONCEPTS:
                raise ValueError(f"concept {c.id!r} is too broad to join events")
        boxes = [(f"concept {c.id!r}", t) for c in self.concepts for t in (c.name, c.other)]
        for owner, text, limit in [
            ("title", self.title, TITLE_MAX),
            *((owner, text, BOX_MAX) for owner, text in boxes if text),
        ]:
            if max(len(text.en), len(text.es)) > limit:
                raise ValueError(f"{owner}: at most {limit} characters")
        if len({(g.after, g.before) for g in self.gaps}) < len(self.gaps):
            raise ValueError("a gap is repeated")
        neighbours = set(itertools.pairwise([*self.chain, *self.now]))
        for gap in self.gaps:
            if (gap.after, gap.before) not in neighbours:
                raise ValueError(f"gap {gap.after!r} -> {gap.before!r}: not neighbours")

    def _check_paths(self) -> None:
        leads = set(self.now)
        # relations only go forward, so walking the chain from its latest event is enough
        for event_id in reversed(self.chain):
            if not any(r.source == event_id and r.target in leads for r in self.relations):
                raise ValueError(f"chain event {event_id!r} does not lead to what happened")
            leads.add(event_id)


def _unique(kind: str, ids: Iterable[str]) -> set[str]:
    seen: set[str] = set()
    for item in ids:
        if item in seen:
            raise ValueError(f"duplicate {kind} id {item!r}")
        seen.add(item)
    return seen


def _where(data: object, loc: tuple[int | str, ...]) -> str:
    """`events.3.date` plus the id of the record it points into."""
    path = ".".join(str(part) for part in loc)
    name = ""
    for part in loc:
        if isinstance(data, dict):
            data = data.get(part)
        elif isinstance(data, list) and isinstance(part, int) and part < len(data):
            data = data[part]
        else:
            break
        if isinstance(part, int) and isinstance(data, dict):
            if "source" in data:
                name = f"{data.get('source')} -> {data.get('target')}"
            else:
                actor = data.get("actor")
                if isinstance(actor, dict):
                    actor = actor.get("en")
                name = str(data.get("id") or actor or data.get("event") or "")
    return f"{path} ({name})" if name else path


def load_dossier(path: Path) -> Dossier:
    """Raises OSError if the file cannot be read and ValueError, on one line, if it is invalid."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return Dossier.model_validate(data)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = _where(data, first["loc"])
        message = first["msg"].removeprefix("Value error, ")
        if where:
            message = f"{where}: {message}"
        raise ValueError(_one_line(message)) from None
    except RecursionError:
        raise ValueError("the JSON is nested too deeply") from None


def _one_line(message: str) -> str:
    return "".join(c if c.isprintable() else "?" for c in message)


_NOT_OPENED = frozenset({"unopened", "search_summary"})


def is_draft(d: Dossier) -> bool:
    """True while any link has not been opened."""
    return any(e.checked in _NOT_OPENED for e in d.evidence)


def reviewed_links(d: Dossier) -> bool:
    """A person has opened every link."""
    return all(e.checked == "reviewed" for e in d.evidence)


def unwritten(d: Dossier) -> bool:
    """A line a draft left for a person to write is still there, in either language."""
    lines = [e.line for e in d.events] + [r.line for r in d.relations]
    left = {_bare(PENDING.en), _bare(PENDING.es)}  # an edited placeholder is still one
    return any(_bare(text) in left for line in lines for text in (line.en, line.es))


def _bare(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def publishable(d: Dossier) -> bool:
    return reviewed_links(d) and d.licence is not None and not unwritten(d)


_WORDS: dict[Lang, dict[str, str]] = {
    "en": {
        "as_of": "As of",
        "draft": "Draft: some links have not been opened yet.",
        "now": "What happened",
        "chain": "How we got here",
        "date": "Date",
        "event": "Event",
        "followed": "What followed",
        "sources": "Sources",
        "end": "End of the road",
        "none": "No supported antecedent was found.",
        "positions": "Positions",
        "unconfirmed": "Unconfirmed",
        "uncited": "No linked source supports these notes.",
        "concepts": "What it connects to",
        "gaps": "Gaps",
        "official_act": "official act",
        "reported": "reported",
        "alleged": "alleged",
        "cause": "cause",
        "precedent": "precedent",
        "reaction": "reaction",
        "escalation": "escalation",
        "inferred": "inferred",
        "stated": "stated by the source",
        "stated_summary": "stated, per a search summary",
        "stated_unopened": "stated, by a source not yet opened",
    },
    "es": {
        "as_of": "Actualizado al",
        "draft": "Borrador: hay enlaces que aún no se han abierto.",
        "now": "Qué pasó",
        "chain": "Cómo llegamos aquí",
        "date": "Fecha",
        "event": "Hecho",
        "followed": "Lo que siguió",
        "sources": "Fuentes",
        "end": "Fin del camino",
        "none": "No se encontró ningún antecedente respaldado.",
        "positions": "Posturas",
        "unconfirmed": "Sin confirmar",
        "uncited": "Ningún enlace respalda estas notas.",
        "concepts": "Con qué se conecta",
        "gaps": "Huecos",
        "official_act": "acto oficial",
        "reported": "reportado",
        "alleged": "denunciado, sin probar",
        "cause": "causa",
        "precedent": "precedente",
        "reaction": "reacción",
        "escalation": "escalada",
        "inferred": "inferido",
        "stated": "lo dice la fuente",
        "stated_summary": "lo dice la fuente, según un resumen de búsqueda",
        "stated_unopened": "lo dice una fuente aún sin abrir",
    },
}


def render_markdown(d: Dossier, lang: Lang) -> str:
    words = _WORDS[lang]
    events = {e.id: e for e in d.events}
    evidence = {e.id: e for e in d.evidence}
    # chain events are numbered and current ones lettered, so a relation can point at its target
    mark = {event_id: str(n) for n, event_id in enumerate(d.chain, 1)}
    mark |= {event_id: "ABCD"[n] for n, event_id in enumerate(d.now)}

    def say(text: Text) -> str:
        return text.en if lang == "en" else text.es

    def links(ids: list[str]) -> str:
        return ", ".join(f"[{evidence[i].publisher}]({evidence[i].url})" for i in ids)

    def followed(event_id: str) -> list[str]:
        out = []
        for r in d.relations:
            if r.source != event_id:
                continue
            basis: str = r.basis
            # "stated by the source" is only claimed once someone has opened a source that says it
            if basis == "stated" and all(evidence[i].checked in _NOT_OPENED for i in r.evidence):
                summed = any(evidence[i].checked == "search_summary" for i in r.evidence)
                basis = "stated_summary" if summed else "stated_unopened"
            text = f"→ {mark[r.target]}: {words[r.kind]} ({words[basis]}): {say(r.line)}"
            out.append(f"{text} {links(r.evidence)}" if r.evidence else text)
        return out

    out = [f"# {say(d.title)}", "", f"{words['as_of']} {d.as_of.isoformat()}", ""]
    if is_draft(d):
        out += [f"> {words['draft']}", ""]

    out += [f"## {words['now']}", ""]
    for event_id in d.now:
        e = events[event_id]
        out.append(
            f"- **{mark[event_id]}.** {e.date} ({words[e.status]}): {say(e.line)} "
            f"{links(e.evidence)}"
        )
        out += [f"  {text}" for text in followed(event_id)]

    out += ["", f"## {words['chain']}", ""]
    if d.chain:
        heads = [words[key] for key in ("date", "event", "followed", "sources")]
        out += [f"| # | {' | '.join(heads)} |", "|---|---|---|---|---|"]
        for event_id in d.chain:
            e = events[event_id]
            out.append(
                f"| {mark[event_id]} | {e.date} | {say(e.line)} ({words[e.status]}) "
                f"| {'; '.join(followed(event_id))} | {links(e.evidence)} |"
            )
    else:
        out.append(words["none"])
    out += ["", words["end"]]

    if d.gaps:
        out += ["", f"## {words['gaps']}", ""]
        out += [
            f"- {events[g.after].date} → {events[g.before].date}: {say(g.line)}" for g in d.gaps
        ]

    if d.concepts:
        out += ["", f"## {words['concepts']}", ""]
        for c in d.concepts:
            leads = f" → {say(c.other)}" if c.other else ""
            out.append(f"- **{say(c.name)}** ({c.id}): {say(c.why)}{leads} {links(c.evidence)}")

    if d.positions:
        out += ["", f"## {words['positions']}", ""]
        for p in sorted(d.positions, key=lambda p: not p.local):
            out.append(f"- **{say(p.actor)}:** {say(p.line)} {links(p.evidence)}")
    if d.unconfirmed:
        out += ["", f"## {words['unconfirmed']}", "", words["uncited"], ""]
        out += [f"- {say(text)}" for text in d.unconfirmed]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m now.context", description="Print a context dossier."
    )
    parser.add_argument("file", type=Path)
    parser.add_argument("--lang", choices=["en", "es"], default="en")
    args = parser.parse_args(argv)
    try:
        dossier = load_dossier(args.file)
    except (OSError, ValueError) as exc:
        print(_one_line(f"error: {args.file}: {exc}"), file=sys.stderr)
        return 2
    print(render_markdown(dossier, args.lang), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
