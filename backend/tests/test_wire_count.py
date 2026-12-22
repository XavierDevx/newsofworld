"""Task 36: `wire_outlet_count`, the outlets that used a wire."""

from datetime import UTC, datetime, timedelta

import pytest

from now.trend import ArticleRow, wire_outlet_count

AT = datetime(2026, 12, 8, tzinfo=UTC)
WIRE = "The government announced on Tuesday a new plan to protect the northern coast from floods"
OWN = "Our reporter walked the streets of the harbour and spoke with fishermen who lost boats"


def arts(*rows: tuple[str, str, str | None]) -> list[ArticleRow]:
    """(feed id, text, agency credit); "x/y" is the section y of the outlet x."""
    return [
        ArticleRow(
            i, source, f"t{i}", text, AT + timedelta(minutes=i), agency, None, source.split("/")[0]
        )
        for i, (source, text, agency) in enumerate(rows)
    ]


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        # the three cases of the audit
        ([("a", WIRE, "AFP"), ("b", WIRE, "AFP")], 2),
        ([("a", OWN, None), ("b", WIRE, "AFP"), ("c", WIRE, "AFP")], 2),
        ([("a", WIRE, None), ("b", WIRE, None)], 0),
        # a copy without the credit is still the wire
        ([("a", WIRE, "AFP"), ("b", WIRE, None)], 2),
        # one outlet, also through two of its feeds
        ([("a", WIRE, "AFP"), ("a/science", WIRE, "AFP"), ("b", OWN, None)], 1),
        # the agency's own feed did not take it from anyone
        ([("xinhua-english", WIRE, "Xinhua")], 0),
        ([("xinhua-english", WIRE, "Xinhua"), ("b", WIRE, "Xinhua")], 1),
        ([], 0),
    ],
)
def test_outlets_that_used_a_wire(rows: list[tuple[str, str, str | None]], expected: int) -> None:
    assert wire_outlet_count(arts(*rows)) == expected
