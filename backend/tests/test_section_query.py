"""The Task 33 step 3 query (docs/tasks/task-33-section-query.sql) against the real schema."""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from now.models import Article, Source, Story

SQL = Path(__file__).resolve().parents[2] / "docs" / "tasks" / "task-33-section-query.sql"


def statements() -> list[str]:
    body = "\n".join(
        line for line in SQL.read_text(encoding="utf-8").splitlines() if not line.startswith("--")
    )
    return [s.strip() for s in body.split(";") if s.strip()]


def test_it_only_reads_and_never_names_article_text() -> None:
    begin, sections, feeds, commit = statements()
    assert (begin, commit) == ("BEGIN TRANSACTION READ ONLY", "COMMIT")
    for query in (sections, feeds):
        assert not re.search(
            r"\b(title|extract|canonical_url|summary_json|embedding)\b|\*\s+FROM", query
        )


def test_counts_outlets_per_section_and_feed(session: Session) -> None:
    old = datetime.now(UTC) - timedelta(days=5)
    for sid, outlet, country in [
        ("a", None, "CL"),
        ("a-sport", "a", "CL"),
        ("b", None, "GB"),
        ("c", None, "GB"),
    ]:
        session.add(
            Source(
                id=sid,
                name=sid,
                feed_url=f"https://{sid}.example/f",
                outlet=outlet,
                country=country,
            )
        )
    session.flush()

    def story(topic: str | None, chile: bool, sources: list[str], at: datetime = old) -> None:
        st = Story(topic=topic, chile=chile, first_published_at=at)
        session.add(st)
        session.flush()
        for n, sid in enumerate(sources):
            session.add(
                Article(
                    source_id=sid,
                    canonical_url=f"https://{sid}.example/{st.id}/{n}",
                    title="t",
                    published_at=at,
                    story_id=st.id,
                )
            )

    story("business", False, ["a", "b", "c"])
    story("sport", False, ["a", "a-sport"])  # two feeds of one outlet: not multi
    story(None, True, ["a", "a", "b"])
    story("tech", False, ["b", "c"], datetime.now(UTC))  # too new: left out
    session.commit()

    _, sections, feeds, _ = statements()

    def rows(query: str) -> dict[str, dict[str, Any]]:
        out = session.execute(text(query)).mappings().all()
        return {str(next(iter(r.values()))): dict(r) for r in out}

    by_section = rows(sections)
    assert {
        k: (v["stories"], v["stories_multi"], v["stories_3plus"], v["articles"])
        for k, v in by_section.items()
    } == {
        "(none)": (1, 1, 0, 3),
        "business": (1, 1, 1, 3),
        "chile": (1, 1, 0, 3),
        "sport": (1, 0, 0, 2),
        "world": (2, 2, 1, 6),
    }
    by_feed = rows(feeds)
    assert {
        k: (v["articles"], v["stories_multi"], float(v["pct_multi"]), float(v["pct_3plus"]))
        for k, v in by_feed.items()
    } == {
        "a": (4, 2, 75.0, 25.0),
        "a-sport": (1, 0, 0.0, 0.0),
        "b": (2, 2, 100.0, 50.0),
        "c": (1, 1, 100.0, 100.0),
    }
