import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from now.api import create_app
from now.models import Source
from now.opml import parse_opml
from tests.helpers import make_source

TOKEN = "s3cret"
AUTH = {"authorization": f"Bearer {TOKEN}"}
OPML = b"""<?xml version="1.0" encoding="UTF-8"?>
<opml version="2.0"><head><title>Inoreader</title></head><body>
  <outline text="World">
    <outline type="rss" text="Feed One" xmlUrl="https://one.example/rss.xml" htmlUrl="https://one.example"/>
    <outline type="rss" text="Feed Two" xmlUrl="https://two.example/feed"/>
  </outline>
  <outline type="rss" text="Local" xmlUrl="file:///etc/passwd"/>
  <outline type="rss" text="Loopback" xmlUrl="http://localhost:8080/rss"/>
  <outline type="rss" text="No url"/>
</body></opml>"""


def test_parse_opml_flattens_folders_and_keeps_only_public_http_feeds() -> None:
    feeds = parse_opml(OPML)
    assert [(f.title, f.feed_url) for f in feeds] == [
        ("Feed One", "https://one.example/rss.xml"),
        ("Feed Two", "https://two.example/feed"),
    ]
    assert feeds[0].html_url == "https://one.example"


def test_parse_opml_rejects_malformed_and_entity_bombs() -> None:
    with pytest.raises(ValueError):
        parse_opml(b"<opml><body><outline")
    bomb = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><opml><body>&a;</body></opml>'
    with pytest.raises(ValueError):
        parse_opml(bomb)


def test_opml_import_creates_sources_and_skips_duplicates(engine: Engine, session: Session) -> None:
    known = make_source(id="one", feed_url="https://one.example/rss.xml")
    client = TestClient(create_app(engine, [known], admin_token=TOKEN))
    first = client.post("/sources/opml", content=OPML, headers={"content-type": "text/xml", **AUTH})
    assert first.status_code == 200
    # Feed One already exists in the registry, so only Feed Two is new.
    assert first.json() == {"created": 1, "skipped": 1}
    again = client.post("/sources/opml", content=OPML, headers={"content-type": "text/xml", **AUTH})
    assert again.json() == {"created": 0, "skipped": 2}
    session.expire_all()
    rows = session.scalars(select(Source).where(Source.id.like("opml-%"))).all()
    assert [r.feed_url for r in rows] == ["https://two.example/feed"]
    assert rows[0].access_policy == "link_only"


def test_opml_import_rejects_malformed_and_oversized(engine: Engine, session: Session) -> None:
    client = TestClient(create_app(engine, [], admin_token=TOKEN))
    assert client.post("/sources/opml", content=b"<opml", headers=AUTH).status_code == 400
    assert client.post("/sources/opml", content=b"x" * 2_000_000, headers=AUTH).status_code == 413
    assert session.scalar(select(func.count()).select_from(Source)) == 0
