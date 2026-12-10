from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from now.ingest import FeedItem, store_items
from now.models import Article
from now.normalize import detect_agency, normalize_pending, syndication_key
from tests.helpers import make_source


def RECENT() -> datetime:  # items older than a week are not stored: dated relative to now
    return datetime.now(UTC) - timedelta(hours=1)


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
        # T13-4: Spanish and Portuguese credits and datelines
        ("Según Efe, el presidente viajará", "EFE"),
        ("Por EFE", "EFE"),
        ("Por Agência Brasil", "Agência Brasil"),
        ("Fonte: Lusa", "Lusa"),
        ("Fonte: EFE", "EFE"),
        ("Agencia EFE", "EFE"),
        ("Edição: Agência Brasil", "Agência Brasil"),
        ("Con datos de EFE", "EFE"),
        ("Con información de la agencia EFE", "EFE"),
        ("Segundo a Lusa, o governo", "Lusa"),
        ("Segundo a Agência Brasil, o governo", "Agência Brasil"),
        ("Com informações da Lusa", "Lusa"),
        ("By Reuters Staff", "Reuters"),
        ("NUEVA YORK (Associated Press) - El juez", "AP"),
        ("PARÍS (Agence France-Presse) - Le président", "AFP"),
        ("LA HABANA (PL).- La isla", "Prensa Latina"),
        ("Buenos Aires (Reuters) - El dólar", "Reuters"),
        ("Ciudad de México (EFE).- El gobierno", "EFE"),
        ("Río de Janeiro (Reuters) - O governo", "Reuters"),
        ("MADRID, 9 Dic. (EUROPA PRESS) El Gobierno aprobó", "Europa Press"),
        ("Lisboa, 09 dez (Lusa)  O Governo aprovou", "Lusa"),
        ("La Paz (Bolivia), 9 (EFE).- El gobierno", "EFE"),
        # not credits
        ("Por Lusa Hernández", None),
        ("EFEctivo en el mercado", None),
        ("Advanced Placement (AP) - exam results", None),  # a multi-word place needs a safe name
        ("Premier League (PL) - tabla de posiciones", None),
        ("Noticias de Santiago (Chile) - hoy", None),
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
                RECENT(),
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


def test_an_agencys_own_feed_counts_as_that_agency(session: Session) -> None:
    """Europa Press's feed has no dateline in its summary; its own items and the republishers
    that carry "(EUROPA PRESS)" are one origin, not two (T13-3)."""
    from now.normalize import OWN_AGENCY

    own = make_source(id="europa-press")
    other = make_source(id="otro", feed_url="https://b.example/rss.xml")
    store_items(
        session,
        own,
        [
            FeedItem(
                "a",
                "https://a.example/1",
                "Titular sin crédito",
                RECENT(),
                "El Gobierno aprobó hoy el decreto que regula las ayudas al alquiler en todo el país.",
            )
        ],
    )
    store_items(
        session,
        other,
        [
            FeedItem(
                "b",
                "https://b.example/1",
                "Otro titular",
                RECENT(),
                "MADRID (EUROPA PRESS).- El Gobierno aprobó hoy el decreto que regula las ayudas al alquiler.",
            )
        ],
    )
    normalize_pending(session, {own.id: own, other.id: other})
    got = {a.source_id: a.agency for a in session.scalars(select(Article)).all()}
    assert got == {"europa-press": "Europa Press", "otro": "Europa Press"}
    assert OWN_AGENCY["europa-press"] == "Europa Press"


def test_own_agency_ids_match_the_registry() -> None:
    """Every agency entry of the registry is mapped, and the map names only registry entries."""
    from pathlib import Path

    from now.normalize import AGENCIES, OWN_AGENCY
    from now.registry import load_registry

    entries = {
        e.id: e
        for e in load_registry(Path(__file__).resolve().parents[2] / "sources" / "sources.yaml")
    }
    assert set(OWN_AGENCY) <= set(entries)
    assert {i for i, e in entries.items() if e.type == "agency"} <= set(OWN_AGENCY)
    assert set(OWN_AGENCY.values()) <= set(AGENCIES)
