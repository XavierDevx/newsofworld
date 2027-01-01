"""Timeline drafts for a person to review (design 2026-12-30).

    python -m now.drafts OUT --published ../context/dossiers [--dry-run]

It reads the feeds, keeps the affairs several outlets cover, finds what Wikipedia and its current
events portal date and cite about each, and lets a model pick the milestones. What it prints goes
to a log: counts, ids and article addresses, never a headline or a model's words.

`build` turns what the model chose into a dossier of the existing format, `sheet` into the page
Javier reads. Code owns every date and link; the model gave ids and lines. No headline, feed
extract or Wikipedia sentence is written anywhere."""

import argparse
import datetime as dt
import itertools
import json
import os
import re
import sys
import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

import httpx
from pydantic import ValidationError

from now import wiki
from now.affairs import Group, qualifying, readable
from now.cluster import Embedder, get_embedder
from now.context import GAP_DAYS, Dossier, Evidence, period, render_markdown, unwritten
from now.drafting import About, Candidate, Selection, about, select
from now.ingest import DomainLimiter
from now.llm import LLMProvider, provider_from_env
from now.newsfeed import REGISTRY, fetch_all
from now.registry import SourceEntry, load_registry, outlet_of
from now.urls import canonicalize_url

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


def _evidence(number: int, url: str, publisher: str, title: str | None = None) -> Evidence | None:
    """None when the dossier format refuses the link or the name."""
    for name in (title, None):
        try:
            return Evidence(
                id=f"E{number}", url=url, publisher=publisher, title=name, checked="unopened"
            )
        except ValidationError:
            continue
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

    def cite(url: str, publisher: str, title: str | None = None) -> str | None:
        # two spellings of one address are one link to the dossier format
        key = canonicalize_url(url) if usable(url) else url
        if key not in cited:
            made = _evidence(len(cited) + 1, url, publisher, title)
            if made is None:
                return None
            cited[key] = made
        return cited[key].id

    events = []
    for picked in sorted(selection.chosen, key=lambda p: (period(p.date)[0], p.id)):
        c = by_id[picked.id]
        if not before(c.date, group):
            raise ValueError(f"{c.id}: not before the current event")
        ref = next((u for u in c.refs if usable(u)), None)
        # the article's name is how a published dossier is recognised later
        page = cite(c.page_url, "Wikipedia", c.page_title or None)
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
    if unwritten(dossier):
        out += [
            "",
            "**Hay líneas por redactar: escríbelas con tus palabras en el JSON (en y es).**",
        ]
        out += ["Mientras quede una, el expediente no se publica."]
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
            assumed = ", año supuesto" if c.year_assumed else ""
            links = [f"[Wikipedia]({c.page_url})"]
            links += [f"[{_publisher(u)}]({u})" for u in c.refs if usable(u)]
            out.append(f"- {c.date} ({origin}{assumed}): {line} — {', '.join(links)}")
    if left_out:
        out += ["", f"Quedaron fuera por el tope {left_out} candidatos."]
    rest = [i.url for i in group.items if i.url not in cited and usable(i.url)]
    if rest:
        out += ["", "### Otros enlaces del grupo", ""]
        out += [f"- [{_publisher(u)}]({u})" for u in rest]
    return "\n".join(out) + "\n"


# ---- the run ----------------------------------------------------------------

LANGS = ("es", "en")
MAX_WAITING = 4
MAX_PER_WEEK = 2
MAX_GROUPS = 10  # affairs not known yet that are looked at in a run
MAX_LOOKED = 30  # groups looked at in all: each one costs a question to the model
MODEL_MAX_TOKENS = 8192  # the providers' defaults may be half of this
MAX_CANDIDATES = 150
MIN_CHOSEN = 2
PORTAL_DAYS = 365
API_PACE_S = 1.0
PORTAL_PACE_S = 6.0  # one request every 6 s; a shared address was refused at that pace once
MODEL_TIMEOUT_S = 180.0  # up to 150 candidates, a line for each: a long answer
_WIKI_PAGE = re.compile(r"https://(es|en)\.wikipedia\.org/wiki/([^#?]+)")


def _key(lang: str, title: str) -> str:
    return f"{lang}:{title}"


def _read_state(out: Path) -> list[dict[str, Any]]:
    path = out / "state.json"
    if not path.exists():
        return []
    found: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    return found


def _write(path: Path, text: str) -> None:
    """Whole or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_text(text, encoding="utf-8")
    os.replace(partial, path)


def _published(folder: Path) -> tuple[set[str], list[str]]:
    """The articles the published dossiers cite, and their titles."""
    found: set[str] = set()
    titles: list[str] = []
    for path in sorted(folder.glob("*.json")):
        dossier = json.loads(path.read_text(encoding="utf-8"))
        title = dossier.get("title", {}).get("es")
        if title:
            titles.append(str(title))
        for evidence in dossier.get("evidence", []):
            url = str(evidence.get("url", ""))
            match = _WIKI_PAGE.match(url)
            if match:
                found.add(_key(match[1], unquote(match[2]).replace("_", " ")))
            # a dossier that was a draft links a revision: its evidence names the article
            elif evidence.get("publisher") == "Wikipedia" and evidence.get("title"):
                found.add(_key(url.removeprefix("https://")[:2], str(evidence["title"])))
    return found, titles


def _ordered(groups: list[Group]) -> list[Group]:
    """Chile's groups have fewer outlets and would never be reached: they take the second place
    and every third one after it."""
    chile = [g for g in groups if g.category == "chile"]
    rest = [g for g in groups if g.category != "chile"]
    found: list[Group] = []
    while chile or rest:
        mine = chile if chile and (len(found) % 3 == 1 or not rest) else rest
        found.append(mine.pop(0))
    return found


SHOWN_HEADLINES = 5


def headlines(group: Group) -> list[str]:
    """What a group is about, for the log of a dry run only: that log is in the private repository.
    A title is a feed's text, so it is put on one line and never starts it."""
    lines = []
    for item in group.items[:SHOWN_HEADLINES]:
        title = "".join(c for c in " ".join(item.title.split()) if c.isprintable())
        lines.append(f"  - {item.source}: {title}")
    if len(group.items) > SHOWN_HEADLINES:
        lines.append(f"  - and {len(group.items) - SHOWN_HEADLINES} more")
    return lines


class _Portal:
    """The portal, read at most once a run and only when an affair needs it."""

    def __init__(self, client: httpx.Client, today: dt.date) -> None:
        self.client, self.today = client, today
        self.entries: list[wiki.Entry] | None = None
        self.read = True
        self.throttled = False

    def all(self) -> list[wiki.Entry]:
        if self.entries is None:
            first, last = self.today - dt.timedelta(PORTAL_DAYS), self.today - dt.timedelta(1)
            try:
                self.entries = wiki.portal(self.client, DomainLimiter(PORTAL_PACE_S), first, last)
            except wiki.Refused as exc:  # not retried: the run goes on with the articles
                print(f"portal not read: {exc}")
                self.throttled = exc.throttled
                self.entries, self.read = [], False
        return self.entries


@dataclass
class _Found:
    candidates: list[Candidate]
    left_out: int


def _about(
    client: httpx.Client,
    limiter: DomainLimiter,
    provider: LLMProvider,
    group: Group,
    covered: list[str],
) -> About:
    pages: list[wiki.Page] = []
    for lang in LANGS:
        titles = [i.title for i in group.items if i.language == lang]
        words = wiki.terms(titles or [i.title for i in group.items])
        pages += wiki.search(client, limiter, lang, words)
    if not pages:
        return About([], [])
    return about(provider, [i.title for i in group.items], pages, covered)


def _candidates(
    client: httpx.Client, limiter: DomainLimiter, portal: _Portal, group: Group, found: About
) -> _Found:
    """The articles' facts first, then the portal's, newest first, up to the cap."""
    rows: list[Candidate] = []
    for page in found.pages:
        article = wiki.read(client, limiter, page)
        if article:
            rows += [
                Candidate(
                    "", s.date, s.text, s.refs, article.url, "article", s.year_assumed, page.title
                )
                for s in article.sentences
            ]

    def keep(some: list[Candidate]) -> list[Candidate]:
        good = [c for c in some if before(c.date, group) and any(usable(u) for u in c.refs)]
        return sorted(good, key=lambda c: (period(c.date)[0], c.text), reverse=True)

    articles = keep(rows)
    named: list[Candidate] = []
    if found.names:
        floor = group.date - dt.timedelta(PORTAL_DAYS)
        dated = [period(c.date)[0] for c in articles if len(c.date) == 10]
        first = max(min(dated), floor) if dated else floor
        named = keep(
            [
                Candidate(
                    "",
                    e.date,
                    f"{e.topic}: {e.text}" if e.topic else e.text,
                    e.refs,
                    e.page_url,
                    "portal",
                )
                for e in wiki.naming(portal.all(), found.names)
                if dt.date.fromisoformat(e.date) >= first
            ]
        )
    both = articles + named
    kept = [replace(c, id=f"c{n}") for n, c in enumerate(both[:MAX_CANDIDATES], 1)]
    return _Found(kept, max(len(both) - MAX_CANDIDATES, 0))


def main(
    argv: Sequence[str] | None = None,
    client: httpx.Client | None = None,
    provider: LLMProvider | None = None,
    embedder: Embedder | None = None,
    today: dt.date | None = None,
) -> int:
    parser = argparse.ArgumentParser(description="Leave timeline drafts to be reviewed.")
    parser.add_argument("out", type=Path)
    parser.add_argument("--published", type=Path, required=True)
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    now = dt.datetime.now(dt.UTC)
    today = today or now.date()

    state = _read_state(args.out)
    waiting = len(list((args.out / "drafts").glob("*.json")))
    week_ago = today - dt.timedelta(7)
    recent = sum(dt.date.fromisoformat(e["created"]) > week_ago for e in state)
    room = min(MAX_PER_WEEK - recent, MAX_WAITING - waiting)
    if room <= 0 and not args.dry_run:
        print(f"nothing asked: {waiting} drafts waiting, {recent} made in the last 7 days")
        return 0

    if provider is None:
        try:
            provider = provider_from_env(
                os.environ,
                client=httpx.Client(timeout=MODEL_TIMEOUT_S),
                max_tokens=MODEL_MAX_TOKENS,
            )
        except KeyError as exc:
            print(f"missing {exc.args[0]}", file=sys.stderr)
            return 2
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2

    client = client or httpx.Client()
    registry = readable(load_registry(args.registry))
    items, failed = fetch_all(registry, client, now)
    listed = sum(e.category is not None for e in registry)
    if len(failed) * 2 >= listed:
        print(f"{len(failed)} of {listed} feeds failed: nothing written", file=sys.stderr)
        return 1

    groups = qualifying(items, registry, embedder or get_embedder())
    print(f"{len(items)} items, {len(failed)} feeds failed, {len(groups)} groups qualify")

    limiter = DomainLimiter(API_PACE_S)
    portal = _Portal(client, today)
    cited, titles = _published(args.published)
    known = {a for e in state for a in e["articles"]} | cited
    covered = titles + [e["title"] for e in state if e.get("title")]
    drafted = 0
    skipped: Counter[str] = Counter()
    examined = 0
    for group in _ordered(groups)[:MAX_LOOKED]:
        if (drafted >= room and not args.dry_run) or examined >= MAX_GROUPS:
            break
        if portal.throttled:
            break
        examined += 1
        try:
            found = _about(client, limiter, provider, group, covered)
            keys = [_key(p.lang, p.title) for p in found.pages]
            # the Wikidata item is the same in every language
            keys += [f"wd:{p.item}" for p in found.pages if p.item]
            if args.dry_run:
                print(
                    f"{group.category}, {group.outlets} outlets: {', '.join(keys) or 'no article'}"
                )
                print("\n".join(headlines(group)))
                continue
            if found.covered or known & set(keys):
                skipped["already known"] += 1
                examined -= 1  # a big affair's many groups must not use up the run
                continue
            if not keys:
                skipped["no article"] += 1
                continue
            known |= set(keys)
            material = _candidates(client, limiter, portal, group, found)
            if len(material.candidates) < MIN_CHOSEN:
                skipped["too few facts"] += 1
                continue
            counts: dict[str, int] = {}
            retry: dict[str, Any] = {}
            headlines_ = [i.title for i in group.items]
            chosen = select(provider, headlines_, material.candidates, counts, retry)
            print(  # numbers and article names only: why a draft has few milestones
                f"milestones of {keys[0]}: {counts['chosen']} chosen, "
                f"{counts['date']} dropped for their date, "
                f"{counts['copy']} rejected for copied words or an address, "
                f"{counts['pending']} of them left to write"
            )
            if retry:
                print(
                    f"rewrite of {keys[0]}: {retry['asked']} lines asked, {retry['used']} used, "
                    f"{retry['copied']} copied again, {retry['shape']} badly shaped, "
                    f"{retry['missing']} not answered; {retry['ignored']} answers ignored; "
                    f"failure: {retry['failure']}"
                )
            if len(chosen.chosen) < MIN_CHOSEN:
                skipped["too few milestones"] += 1
                continue
            dossier = build(
                group, chosen, material.candidates, today, registry, found.pages[0].title
            )
            target = args.out / "drafts" / f"{dossier.id}.json"
            if target.exists() or any(e["id"] == dossier.id for e in state):
                skipped["already known"] += 1
                continue
            review = sheet(
                dossier, group, chosen, material.candidates, material.left_out, portal.read
            )
            _write(target.with_suffix(".md"), review)
            _write(target, dossier.model_dump_json(indent=2, exclude_none=True) + "\n")
            covered.append(dossier.title.es)
            state.append(
                {
                    "id": dossier.id,
                    "title": dossier.title.es,
                    "articles": keys,
                    "created": today.isoformat(),
                }
            )
            _write(args.out / "state.json", json.dumps(state, ensure_ascii=False, indent=2) + "\n")
            drafted += 1
            print(f"drafted {dossier.id}: {len(material.candidates)} candidates, {', '.join(keys)}")
        except wiki.Refused as exc:
            skipped["failed (Refused)"] += 1
            if exc.throttled:
                print("Wikipedia asked to slow down: nothing more is asked of it")
                break
        except Exception as exc:  # noqa: BLE001 - one affair must not stop the run
            # the type only: a message can quote a headline or the model's answer
            skipped[f"failed ({type(exc).__name__})"] += 1

    if not args.dry_run:
        print(f"{drafted} drafted" if drafted else "nothing to propose")
    if skipped:
        print("skipped: " + ", ".join(f"{n} {why}" for why, n in sorted(skipped.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
