"""Timeline drafts for a person to review (design 2026-12-30).

`build` turns what the model chose into a dossier of the existing format, `sheet` into the page
Javier reads. Code owns every date and link; the model gave ids and lines. No headline, feed
extract or Wikipedia sentence is written anywhere."""

import datetime as dt
import itertools
import re
import unicodedata
from urllib.parse import urlsplit

from pydantic import ValidationError

from now.affairs import Group
from now.context import GAP_DAYS, Dossier, Evidence, period, render_markdown
from now.drafting import Candidate, Selection
from now.registry import SourceEntry, outlet_of

LICENCE = "CC BY-SA 4.0"  # lines written from Wikipedia may derive from its text
NOW_LINKS = 3
NOW_ID = "now"
_GAP = {
    "en": "Nothing gathered for this stretch.",
    "es": "No se reunió nada de este periodo.",
}
_SHORT = {
    "en": "Fewer than three earlier facts were found with a source.",
    "es": "Se encontraron menos de tres hechos anteriores con fuente.",
}


def _evidence(number: int, url: str, publisher: str) -> Evidence | None:
    """None when the dossier format refuses the link or the name."""
    try:
        return Evidence(id=f"E{number}", url=url, publisher=publisher, checked="unopened")
    except ValidationError:
        return None


def _publisher(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


def usable(url: str) -> bool:
    return _evidence(1, url, _publisher(url) or "x") is not None


def before(date: str, group: Group) -> bool:
    """The whole period the date covers ends before the current event."""
    return period(date)[1] < group.date


def _slug(title: str) -> str:
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    return "-".join(re.findall(r"[a-z0-9]+", plain.lower()))[:60] or "affair"


def build(
    group: Group,
    selection: Selection,
    candidates: list[Candidate],
    today: dt.date,
    registry: list[SourceEntry],
    article: str,
) -> Dossier:
    """The draft dossier. Raises ValueError when what was chosen cannot make a valid one."""
    by_id = {c.id: c for c in candidates}
    cited: dict[str, Evidence] = {}

    def cite(url: str, publisher: str) -> str | None:
        if url not in cited:
            made = _evidence(len(cited) + 1, url, publisher)
            if made is None:
                return None
            cited[url] = made
        return cited[url].id

    events = []
    for picked in sorted(selection.chosen, key=lambda p: (period(p.date)[0], p.id)):
        c = by_id[picked.id]
        if not before(c.date, group):
            raise ValueError(f"{c.id}: not before the current event")
        ref = next((u for u in c.refs if usable(u)), None)
        page = cite(c.page_url, "Wikipedia")
        if ref is None or page is None:
            raise ValueError(f"{c.id}: no link that can be cited")
        second = cite(ref, _publisher(ref))
        events.append(
            {
                "id": c.id,
                "date": c.date,
                "line": picked.line,
                "status": "reported",
                "actors": [],
                "places": [],
                "evidence": list(dict.fromkeys([page, second])),
            }
        )

    outlets = {e.id: (outlet_of(e), e.name) for e in registry}
    links: dict[str, str] = {}  # outlet -> evidence id
    for item in group.items:
        outlet, name = outlets[item.source]
        if outlet not in links and len(links) < NOW_LINKS:
            found = cite(item.url, name)
            if found is not None:
                links[outlet] = found
    if not links:
        raise ValueError("no link of the current event can be cited")

    chain = [str(e["id"]) for e in events]
    relations = [
        {
            "source": p.id,
            "target": NOW_ID,
            "kind": "precedent",
            "basis": "inferred",
            "line": p.relation,
        }
        for p in selection.chosen
    ]
    events.append(
        {
            "id": NOW_ID,
            "date": group.date.isoformat(),
            "line": selection.now,
            "status": "reported",
            "actors": [],
            "places": [],
            "evidence": list(links.values()),
        }
    )
    dates = {str(e["id"]): str(e["date"]) for e in events}
    gaps = [
        {"after": a, "before": b, "line": _GAP}
        for a, b in itertools.pairwise([*chain, NOW_ID])
        if (period(dates[b])[0] - period(dates[a])[1]).days > GAP_DAYS
    ]
    return Dossier.model_validate(
        {
            "id": f"{_slug(article)}-{group.date.year}",
            "title": selection.title,
            "as_of": today,
            "evidence": list(cited.values()),
            "events": events,
            "now": [NOW_ID],
            "chain": chain,
            "relations": relations,
            "positions": [],
            "unconfirmed": [_SHORT] if len(chain) < 3 else [],
            "rejected": [],
            "licence": LICENCE,
            "gaps": gaps,
        }
    )


def sheet(
    dossier: Dossier,
    group: Group,
    selection: Selection,
    candidates: list[Candidate],
    left_out: int,
    portal_read: bool,
) -> str:
    """The page to review: the dossier as text, then every candidate with its links."""
    chosen = {p.id: p.line.es for p in selection.chosen}
    cited = {e.url for e in dossier.evidence}
    out = [render_markdown(dossier, "es").rstrip(), "", "---", "", "## Revisión", ""]
    out += ["La fecha de una entrada del portal puede ser un día posterior al hecho."]
    if not portal_read:
        out += ["", "**El portal no se pudo leer: solo hay candidatos del artículo.**"]
    for heading, mine in (
        ("Elegidos", [c for c in candidates if c.id in chosen]),
        ("Descartados", [c for c in candidates if c.id not in chosen]),
    ):
        out += ["", f"### {heading}", ""]
        for c in sorted(mine, key=lambda c: c.date):
            origin = "portal" if c.source == "portal" else "artículo"
            line = chosen.get(c.id) or selection.others.get(c.id) or "(sin línea)"
            links = [f"[Wikipedia]({c.page_url})"]
            links += [f"[{_publisher(u)}]({u})" for u in c.refs if usable(u)]
            out.append(f"- {c.date} ({origin}): {line} — {', '.join(links)}")
    if left_out:
        out += ["", f"Quedaron fuera por el tope {left_out} candidatos."]
    rest = [i.url for i in group.items if i.url not in cited and usable(i.url)]
    if rest:
        out += ["", "### Otros enlaces del grupo", ""]
        out += [f"- [{_publisher(u)}]({u})" for u in rest]
    return "\n".join(out) + "\n"
