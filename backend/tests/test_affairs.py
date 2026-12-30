"""Which groups of news qualify for a timeline draft. No network, no database."""

from datetime import UTC, datetime, timedelta

import numpy as np

from now.affairs import qualifying, readable
from now.cluster import HashingEmbedder, group_vectors
from now.models import EMBEDDING_DIM
from now.newsfeed import Item
from now.registry import SourceEntry

NOW = datetime(2026, 12, 30, 12, tzinfo=UTC)
HEADLINE = "Estados Unidos ataca el puerto de La Habana esta madrugada"
# each outlet words it its own way: the same words would be a republished copy, counted once
WORDINGS = {
    "a": HEADLINE,
    "a2": "Washington abre fuego contra la bahía habanera",
    "b": "Cuba denuncia bombardeo estadounidense en su capital",
    "c": "La Casa Blanca confirma una operación militar sobre la isla",
    "d": "Explosiones sacuden La Habana tras incursión de fuerzas norteamericanas",
    "e": "Trump ordena golpear instalaciones portuarias cubanas",
}
QUAKE = {
    "a": "Terremoto de gran magnitud sacude el norte de Japón",
    "b": "Un fuerte sismo deja daños en Hokkaido según Japón",
    "c": "Japón activa alerta de tsunami después del temblor",
}


class ByTopic:
    """Puts everything about Japan together and everything else together: what is tested here is
    which groups qualify, not how close two headlines are."""

    def encode(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), EMBEDDING_DIM), dtype=np.float32)
        for n, text in enumerate(texts):
            out[n, 1 if "Japón" in text else 0] = 1.0
        return out


def source(source_id: str, **over: object) -> SourceEntry:
    fields: dict[str, object] = {
        "id": source_id,
        "name": source_id,
        "feed_url": f"https://{source_id}.example/rss",
        "country": "US",
        "language": "es",
        "type": "private",
        "access_policy": "link_only",
        "category": "mundo",
        "news_use": "title",
        "editorial_line": "test",
        "quality": "high",
        "ownership": "test",
        "provenance": "test",
    }
    return SourceEntry(**(fields | over))  # type: ignore[arg-type]


def item(source_id: str, *, category: str = "mundo", title: str = "", n: int = 0) -> Item:
    return Item(
        url=f"https://{source_id}.example/{n}",
        title=title or WORDINGS[source_id],
        source=source_id,
        language="es",
        category=category,  # type: ignore[arg-type]
        published=NOW - timedelta(hours=1, minutes=n),
        extract="",
    )


REGISTRY = [source(s) for s in ("a", "b", "c", "d", "e")] + [source("a2", outlet="a")]


def groups(items: list[Item]) -> list[tuple[str, int]]:
    return [(g.category, g.outlets) for g in qualifying(items, REGISTRY, ByTopic())]


def test_three_outlets_qualify_and_two_only_in_chile() -> None:
    assert groups([item(s, n=n) for n, s in enumerate("abc")]) == [("mundo", 3)]
    assert groups([item(s, n=n) for n, s in enumerate("ab")]) == []
    assert groups([item(s, category="chile", n=n) for n, s in enumerate("ab")]) == [("chile", 2)]


def test_sections_of_one_outlet_and_wire_copies_count_once() -> None:
    two_feeds = [item("a", n=1), item("a2", n=2), item("b", n=3)]
    assert groups(two_feeds) == []
    wire = [
        item(s, title=f"WASHINGTON (Reuters) - {WORDINGS[s]}", n=n) for n, s in enumerate("abc")
    ]
    assert groups(wire) == []


def test_sport_is_left_out() -> None:
    assert groups([item(s, category="deporte", n=n) for n, s in enumerate("abcde")]) == []


def test_a_group_knows_its_earliest_day_and_the_most_covered_comes_first() -> None:
    items = [item(s, title=QUAKE[s], n=n) for n, s in enumerate("abc")]
    items += [item(s, n=n + 10) for n, s in enumerate("abcd")]
    items.append(item("e", n=60 * 24))  # a day earlier
    found = qualifying(items, REGISTRY, ByTopic())
    assert [g.outlets for g in found] == [5, 3]
    assert found[0].date == (NOW - timedelta(days=1, hours=1)).date()


def test_a_repeated_address_is_one_item() -> None:
    assert groups([item("a"), item("a"), item("b", n=1)]) == []


def test_feeds_that_may_not_be_read_are_left_out() -> None:
    registry = [source("a"), source("z", news_use="none")]
    usable = readable(registry)
    assert [(e.id, e.news_use) for e in usable] == [("a", "extract")]
    assert [e.news_use for e in registry] == ["title", "none"]  # the registry given is unchanged


def test_group_vectors_numbers_each_row_and_keeps_the_order_given() -> None:
    embedder = HashingEmbedder()
    texts = [HEADLINE, "Sismo en Japón", HEADLINE]
    times = [NOW, NOW - timedelta(hours=1), NOW - timedelta(hours=2)]
    found = group_vectors(times, embedder.encode(texts))
    assert found[0] == found[2] != found[1]
    apart = group_vectors([NOW, NOW - timedelta(days=9)], embedder.encode([HEADLINE, HEADLINE]))
    assert apart[0] != apart[1]


def test_a_feed_whose_terms_bar_ai_use_is_not_read() -> None:
    from now.affairs import readable
    from now.newsfeed import REGISTRY
    from now.registry import load_registry

    everything = load_registry(REGISTRY)
    assert any(e.id == "the-diplomat" for e in everything)
    assert not any(e.id == "the-diplomat" for e in readable(everything))
