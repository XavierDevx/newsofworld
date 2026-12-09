from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from now.ingest import FeedItem, store_items
from now.models import Article
from now.normalize import detect_agency, normalize_pending, syndication_key
from tests.helpers import make_source


@pytest.mark.parametrize(
    ("text", "agency"),
    [
        ("LONDON (Reuters) - Prices rose.", "Reuters"),
        ("Fuerte sismo en la costa, según AFP", "AFP"),
        ("WASHINGTON (AP) — The senate voted.", "AP"),
        ("MADRID, 9 (EUROPA PRESS).- El Gobierno aprobó el decreto.", "Europa Press"),
        ("Brasília (Agência Brasil) - O governo anunciou", "Agência Brasil"),
        ("LISBOA, 9 (LUSA) - O Governo aprovou", "Lusa"),
        ("LA HABANA (Prensa Latina) - La isla recibió", "Prensa Latina"),
        ("El presidente dijo, según Europa Press, que votará", "Europa Press"),
        ("La Lusa es una playa de Galicia", None),  # a name in running text is not a credit
        ("Prensa Latina fue fundada en 1959 en La Habana", None),
        ("texto sin agencia", None),
        ("The apple harvest was strong", None),
        ("Map of capital cities", None),
    ],
)
def test_detect_agency(text: str, agency: str | None) -> None:
    assert detect_agency(text) == agency


def test_syndication_key_equal_for_same_cable_with_different_headline_casing_and_whitespace() -> (
    None
):
    extract = "A strong earthquake struck the coast on Tuesday, officials said, with no immediate reports."
    a = syndication_key("Quake hits coast", extract)
    b = syndication_key("QUAKE  HITS   COAST!", "  " + extract + "  ")
    assert a == b
    assert (
        syndication_key("Other story", "Completely different text about markets and stocks today.")
        != a
    )


def test_extract_is_truncated_to_300_chars_through_the_pipeline(session: Session) -> None:
    item = FeedItem("g", "https://a.example/x", "T", None, "<p>" + "word " * 200 + "</p>")
    store_items(session, make_source(), [item])
    art = session.scalars(select(Article)).one()
    assert len(art.extract) == 300
    assert "<" not in art.extract


@pytest.mark.parametrize(
    ("title", "lang"),
    [
        ("東京で強い地震が発生しました", "ja"),
        ("زلزال قوي يضرب الساحل اليوم", "ar"),
        ("Strong earthquake hits the coast today", "en"),
    ],
)
def test_non_latin_titles_normalize_without_error(session: Session, title: str, lang: str) -> None:
    src = make_source()
    store_items(session, src, [FeedItem("g", "https://a.example/y?utm_source=x", title, None, "")])
    normalize_pending(session, {src.id: src})
    art = session.scalars(select(Article)).one()
    assert art.lang == lang
    assert art.canonical_url == "https://a.example/y"
    assert art.published_at.tzinfo is not None


def test_normalize_pending_fills_fields(session: Session) -> None:
    src = make_source()
    store_items(
        session,
        src,
        [
            FeedItem(
                "g",
                "https://a.example/q",
                "Quake",
                datetime(2026, 12, 8, tzinfo=UTC),
                "LONDON (Reuters) - A strong earthquake struck the coast on Tuesday, officials said.",
            )
        ],
    )
    assert normalize_pending(session, {src.id: src}) == 1
    art = session.scalars(select(Article)).one()
    assert art.agency == "Reuters"
    assert art.lang == "en"
    assert art.syndication_key is not None and len(art.syndication_key) == 64
    assert normalize_pending(session, {src.id: src}) == 0
