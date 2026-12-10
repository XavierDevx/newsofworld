"""Findings R1-R12 (and the open parts of F4, F9, F10, F14, F15) of the re-review in
docs/reviews/phase1-risk-review.md."""

import time
from collections.abc import Iterator

import httpx
import pytest
from sqlalchemy import Engine

from now import ingest, reader
from now.ingest import fetch_feed
from now.reader import ReaderFailed, fetch_reader
from tests.helpers import make_source
from tests.test_worker_e2e import FakeProvider as E2EProvider
from tests.test_worker_e2e import (  # noqa: F401 - autouse embedder fixture must apply here too
    Web,
    concept_embedder,
    settings_for,
    three_sources,
)


class Drip(httpx.SyncByteStream):
    """A server that sends one byte every `gap` seconds (at most `limit` bytes)."""

    def __init__(self, gap: float = 0.02, limit: int = 400) -> None:
        self.gap, self.limit = gap, limit

    def __iter__(self) -> Iterator[bytes]:
        for _ in range(self.limit):
            time.sleep(self.gap)
            yield b"x"


def drip_client(**headers: str) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, headers=headers, stream=Drip())

    return httpx.Client(transport=httpx.MockTransport(handler))


# ------------------------------------------------------------------ R1: total deadline


def test_feed_deadline_fires_against_a_dripping_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ingest, "FEED_DEADLINE_S", 0.3)
    start = time.monotonic()
    res = fetch_feed(make_source(), drip_client(), None)
    assert res.status == "error" and "timeout" in (res.error or "")
    assert time.monotonic() - start < 2.0  # the drip alone would last 8 s


def test_reader_deadline_fires_against_a_dripping_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reader, "DEADLINE_S", 0.3)
    src = make_source(access_policy="reader_transient")
    start = time.monotonic()
    with pytest.raises(ReaderFailed, match="timeout"):
        fetch_reader("https://a.example/page", src, drip_client())
    assert time.monotonic() - start < 2.0


# ------------------------------------------------------------------ R2, R3: limiter


def test_window_memory_is_bounded_and_lookups_create_nothing() -> None:
    from now.api import _Window

    w = _Window(5, 60.0)
    assert not w.blocked("never-seen", 0.0) and len(w._hits) == 0
    for i in range(_Window.MAX_KEYS + 5_000):
        w.add(f"k{i}", 0.0)
    assert len(w._hits) == _Window.MAX_KEYS
    # expired keys disappear on lookup
    assert not w.blocked("k20000", 1_000.0) and "k20000" not in w._hits


def test_rate_key_groups_ipv6_by_64_and_normalizes() -> None:
    from now.api import _rate_key

    assert _rate_key("2001:db8:1:2::1") == _rate_key("2001:db8:1:2:ffff::9")
    assert _rate_key("2001:db8:1:2::1") != _rate_key("2001:db8:1:3::1")
    assert _rate_key("::ffff:203.0.113.5") == "203.0.113.5"
    assert _rate_key("not an ip" * 50) == "invalid"


def test_attackers_behind_a_trusted_proxy_cannot_lock_out_the_admin(engine: Engine) -> None:
    from fastapi.testclient import TestClient

    from now.api import create_app

    app = create_app(engine, [], admin_token="s3cret", trusted_proxy_hops=1)
    client = TestClient(app)
    body = b"<opml><body></body></opml>"
    bad = {"authorization": "Bearer nope", "x-forwarded-for": "9.9.9.9, 1.1.1.1"}
    for _ in range(12):
        client.post("/sources/opml", content=body, headers=bad)
    assert client.post("/sources/opml", content=body, headers=bad).status_code == 429
    # the same forged prefix with a different real client address is another bucket
    good = {"authorization": "Bearer s3cret", "x-forwarded-for": "9.9.9.9, 2.2.2.2"}
    assert client.post("/sources/opml", content=body, headers=good).status_code == 200


def test_forwarded_for_is_ignored_without_a_trusted_proxy(engine: Engine) -> None:
    from fastapi.testclient import TestClient

    from now.api import create_app

    client = TestClient(create_app(engine, [], admin_token="s3cret"))
    body = b"<opml><body></body></opml>"
    for i in range(10):
        client.post(
            "/sources/opml",
            content=body,
            headers={"authorization": "Bearer nope", "x-forwarded-for": f"7.7.7.{i}"},
        )
    rotated = {"authorization": "Bearer nope", "x-forwarded-for": "7.7.7.200"}
    assert client.post("/sources/opml", content=body, headers=rotated).status_code == 429


# ------------------------------------------------------------------ R4: no URLs with tokens in logs


def test_http_loggers_do_not_print_request_urls(caplog: pytest.LogCaptureFixture) -> None:
    import logging

    from now.config import quiet_http_loggers

    logging.getLogger("httpx").setLevel(logging.NOTSET)  # as basicConfig(INFO) would leave it
    quiet_http_loggers()
    src = make_source(feed_url="https://priv.example/feed?token=SECRET123")
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    with caplog.at_level(logging.INFO):
        fetch_feed(src, client, None)
    assert "SECRET123" not in caplog.text


# ------------------------------------------------------------------ R5: bounded counting cost


def _rows(n: int, text_of: "object") -> "list":
    from datetime import UTC, datetime, timedelta

    from now.trend import ArticleRow

    t0 = datetime(2026, 12, 8, tzinfo=UTC)
    return [
        ArticleRow(i, f"s{i}", f"Title {i}", text_of(i), t0 + timedelta(seconds=i), None, None)  # type: ignore[operator]
        for i in range(n)
    ]


def test_counting_stays_fast_for_huge_stories() -> None:
    from now.trend import MAX_ARTICLES, independent_source_count

    start = time.perf_counter()
    distinct = independent_source_count(
        _rows(2000, lambda i: f"alpha{i} beta{i} gamma{i} delta{i} epsilon{i} zeta{i} eta{i} x")
    )
    same = independent_source_count(
        _rows(2000, lambda i: "the very same wire text copied by every single outlet today ok")
    )
    assert time.perf_counter() - start < 2.0
    assert distinct == MAX_ARTICLES  # 2000 distinct outlets: only the earliest N are compared
    assert same == 1  # copies of one text collapse into one origin


# ------------------------------------------------------------------ R6, R7


def test_enrich_story_requires_the_trusted_sources_argument() -> None:
    from now.enrich import enrich_story

    with pytest.raises(TypeError):
        enrich_story(None, None, 1)  # type: ignore[call-arg, arg-type]


def test_reader_refuses_an_https_to_http_downgrade_on_the_same_host() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.scheme == "https":
            return httpx.Response(301, headers={"location": "http://a.example/page"})
        return httpx.Response(200, text="<html><body><p>plain</p></body></html>")

    src = make_source(access_policy="reader_transient")
    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(reader.ReaderRefused, match="downgrade"):
        fetch_reader("https://a.example/page", src, client)


# ------------------------------------------------------------------ R8, R9


@pytest.mark.parametrize(
    "address", ["ff02::1", "fec0::1", "::127.0.0.1", "::10.0.0.1", "::7f00:1", "192.88.99.1"]
)
def test_netguard_rejects_unroutable_ranges(address: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from now import netguard

    family = 10 if ":" in address else 2
    monkeypatch.setattr(netguard, "getaddrinfo", lambda host: [(family, 1, 6, "", (address, 0))])
    assert netguard.is_public_host("h.example") is False


def test_netguard_still_accepts_a_global_address(monkeypatch: pytest.MonkeyPatch) -> None:
    from now import netguard

    monkeypatch.setattr(netguard, "getaddrinfo", lambda host: [(2, 1, 6, "", ("93.184.216.34", 0))])
    assert netguard.is_public_host("h.example") is True


@pytest.mark.parametrize(
    "text",
    [
        "Apple (AP) says the phone is fast",
        "Advanced Placement (AP) exam results rise",
        "The (EFE) model was discontinued",
    ],
)
def test_agency_acronyms_inside_a_sentence_are_not_credits(text: str) -> None:
    from now.normalize import detect_agency

    assert detect_agency(text) is None


@pytest.mark.parametrize(
    "text,agency",
    [
        ("LONDON (Reuters) - Floods hit the south", "Reuters"),
        ("MADRID (EFE) – Lluvias en el sur", "EFE"),
        ("(AP) — Storm lashes coast", "AP"),
    ],
)
def test_real_datelines_are_still_detected(text: str, agency: str) -> None:
    from now.normalize import detect_agency

    assert detect_agency(text) == agency


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://amp.co.uk/a", "https://amp.co.uk/a"),
        ("https://amp.com.au/a", "https://amp.com.au/a"),
        ("https://amp.example.co.uk/a", "https://example.co.uk/a"),
        ("https://amp.example.com/a", "https://example.com/a"),
        ("https://amp.org/a", "https://amp.org/a"),
    ],
)
def test_amp_subdomain_stripping_keeps_public_suffixes(url: str, expected: str) -> None:
    from now.urls import canonicalize_url

    assert canonicalize_url(url) == expected


# ------------------------------------------------------------------ R10, R11, R12


def test_new_stories_is_reported_even_if_clustering_fails_late(
    tmp_path: "object", engine: "object", session: "object", monkeypatch: pytest.MonkeyPatch
) -> None:
    from now import worker
    from now.worker import run_cycle
    from tests.helpers import freeze_app_clock

    freeze_app_clock(
        monkeypatch
    )  # the feed fixtures are dated 2026-12-08; items older than a week are dropped
    real = worker.assign_pending

    def create_then_fail(*a: object, **k: object) -> int:
        real(*a, **k)  # type: ignore[arg-type]
        raise RuntimeError("late failure")

    monkeypatch.setattr(worker, "assign_pending", create_then_fail)
    report = run_cycle(settings_for(tmp_path, three_sources()), Web().client(), E2EProvider())  # type: ignore[arg-type]
    assert "stage cluster: RuntimeError" in report.errors
    assert report.new_stories == 1


def test_robots_cache_is_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reader, "ROBOTS_MAX_ORIGINS", 50)
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    cache = reader.RobotsCache()
    for i in range(500):
        assert cache.allows(f"https://h{i}.example/page", client) is True
    assert len(cache._entries) == 50


def test_claim_text_has_no_html() -> None:
    from now.llm import _claim_text

    out = _claim_text("Quake <img src=x onerror=alert(1)> hits <b>coast</b> a < b > c")
    assert "<" not in out and ">" not in out
    assert "onerror" not in out and "Quake" in out and "coast" in out


# ------------------------------------------------------------------ second re-review (NUEVO-1..7)


@pytest.mark.parametrize(
    "body",
    [b"<rss/>", b"<html>hello</html>", b"hello world", b"\x1f\x8b\x08\x00broken"],
)
def test_deflate_label_on_a_non_deflate_body_ends_instead_of_looping(body: bytes) -> None:
    from now.netguard import BodyUndecodable, read_body

    start = time.monotonic()
    with pytest.raises(BodyUndecodable):
        read_body([body], "deflate", 1_000_000, time.monotonic() + 5)
    assert time.monotonic() - start < 1.0


def test_deflate_accepts_zlib_and_raw_deflate_and_gzip_members_concatenate() -> None:
    import gzip
    import zlib

    from now.netguard import read_body

    data = b"<rss>" + b"x" * 5000 + b"</rss>"
    far = time.monotonic() + 5
    assert read_body([zlib.compress(data)], "deflate", 10_000, far) == data
    raw = zlib.compressobj(wbits=-zlib.MAX_WBITS)
    raw_body = raw.compress(data) + raw.flush()
    assert read_body([raw_body], "deflate", 10_000, far) == data
    two = gzip.compress(b"first ") + gzip.compress(b"second")
    assert read_body([two[:7], two[7:]], "gzip", 10_000, far) == b"first second"
    assert read_body([b"abc", b"def"], "", 10_000, far) == b"abcdef"
    assert read_body([], "gzip", 10_000, far) == b""  # empty body (e.g. 304) is fine


def test_truncated_compressed_body_is_rejected() -> None:
    import gzip

    from now.netguard import BodyUndecodable, read_body

    whole = gzip.compress(b"y" * 5000)
    with pytest.raises(BodyUndecodable, match="truncated"):
        read_body([whole[: len(whole) // 2]], "gzip", 10_000, time.monotonic() + 5)


@pytest.mark.parametrize(
    "text,agency",
    [
        ("MADRID (EFE).- Lluvias en el sur", "EFE"),
        ("WASHINGTON (AP) _ Storm lashes coast", "AP"),
        ("MOSCOW /TASS/. Talks resume", "TASS"),
        ("BERLIN (dpa) - Floods in the south", "DPA"),
        ("ANKARA (AA) - Quake aftermath", "Anadolu"),
    ],
)
def test_other_real_dateline_formats_are_detected(text: str, agency: str) -> None:
    from now.normalize import detect_agency

    assert detect_agency(text) == agency


def test_late_independent_sources_are_not_hidden_by_one_prolific_outlet() -> None:
    from datetime import UTC, datetime, timedelta

    from now.trend import ArticleRow, independent_source_count

    t0 = datetime(2026, 12, 8, tzinfo=UTC)
    rows = [
        ArticleRow(
            i,
            "big",
            f"t{i}",
            f"unique{i} words{i} for{i} this{i} article{i} body{i} x",
            t0 + timedelta(seconds=i),
            None,
            None,
        )
        for i in range(300)
    ] + [
        ArticleRow(
            1000 + k,
            f"late{k}",
            f"late{k}",
            f"late{k} other{k} text{k} with{k} novel{k} words{k} y",
            t0 + timedelta(hours=1, seconds=k),
            None,
            None,
        )
        for k in range(5)
    ]
    assert independent_source_count(rows) == 6


def test_claim_text_drops_markdown_links_but_keeps_comparisons() -> None:
    from now.llm import _claim_text

    assert "javascript" not in _claim_text("see [details](javascript:alert(1)) here")
    assert "details" in _claim_text("see [details](javascript:alert(1)) here")
    assert "b and c" in _claim_text("a < b and c > d")


def test_fetch_feed_survives_a_server_that_mislabels_deflate() -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(
                200, content=b"<rss/>", headers={"content-encoding": "deflate"}
            )
        )
    )
    start = time.monotonic()
    res = fetch_feed(make_source(), client, None)
    assert res.status == "error" and "decoded" in (res.error or "")
    assert time.monotonic() - start < 2.0


# ------------------------------------------------------------------ third verification round


def test_raw_deflate_survives_a_server_that_sends_one_byte_at_a_time() -> None:
    import zlib

    from now.netguard import read_body

    data = b"<rss>" + b"z" * 3000 + b"</rss>"
    c = zlib.compressobj(wbits=-zlib.MAX_WBITS)
    raw = c.compress(data) + c.flush()
    far = time.monotonic() + 5
    assert read_body([raw[:1], raw[1:]], "deflate", 10_000, far) == data
    assert read_body([bytes([b]) for b in raw], "deflate", 10_000, far) == data
    z = zlib.compress(data)
    assert read_body([bytes([b]) for b in z], "deflate", 10_000, far) == data


def test_reading_stops_at_the_end_of_the_stream_instead_of_buffering_trailing_bytes() -> None:
    import gzip

    from now.netguard import read_body

    body = gzip.compress(b"hello")
    consumed = 0

    def chunks() -> "Iterator[bytes]":
        nonlocal consumed
        yield body
        for _ in range(1000):
            consumed += 1
            yield b"\0" * 1_000_000

    start = time.monotonic()
    assert read_body(chunks(), "gzip", 10_000, start + 5) == b"hello"
    assert consumed <= 1 and time.monotonic() - start < 1.0  # one chunk is peeked for a next member


@pytest.mark.parametrize(
    "text",
    [
        "Advanced Placement (AP) - exam results",
        "Advanced Placement (AP): what to know",
        "The Automobile Association (AA) - Britain's largest",
        "Alcoholics Anonymous (AA): weekly meeting",
        "Retailer says (AP)",
        "Revenue rose (TASS)",
        "see TCP/AP/-x",
    ],
)
def test_acronyms_that_look_like_datelines_but_are_not(text: str) -> None:
    from now.normalize import detect_agency

    assert detect_agency(text) is None


def test_claim_text_is_fast_on_hostile_markup() -> None:
    from now.llm import _claim_text

    start = time.perf_counter()
    for hostile in ("<!--" * 50_000, "[" * 50_000, "[a" * 50_000, "[a](" * 50_000, "<" * 50_000):
        _claim_text(hostile)
    assert time.perf_counter() - start < 0.5


def test_similarity_search_matches_comparing_every_pair() -> None:
    """The prefix-filter index must give exactly the groups of the naive all-pairs version."""
    import random
    from datetime import UTC, datetime, timedelta

    from now import trend
    from now.trend import ArticleRow, _same_text, _shingles

    def naive(rows: "list[ArticleRow]") -> int:
        parent = list(range(len(rows)))

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        sh = [_shingles(a) for a in rows]
        for i, a in enumerate(rows):
            for j in range(i + 1, len(rows)):
                b = rows[j]
                if (a.syndication_key and a.syndication_key == b.syndication_key) or _same_text(
                    sh[i], sh[j]
                ):
                    parent[find(j)] = find(i)
        groups: dict[int, list[ArticleRow]] = {}
        for i, a in enumerate(rows):
            groups.setdefault(find(i), []).append(a)
        origins: set[str] = set()
        for g in groups.values():
            ag = {a.agency for a in g if a.agency}
            if ag:
                origins |= {f"agency:{x}" for x in ag}
            elif len({a.source_id for a in g}) > 1:
                origins.add(f"syn:{min(a.id for a in g)}")
            else:
                origins.add(f"src:{g[0].source_id}")
        return len(origins)

    rng = random.Random(7)
    vocab = [f"w{i}" for i in range(40)]
    t0 = datetime(2026, 12, 8, tzinfo=UTC)
    for trial in range(60):
        n = rng.randint(5, 120)
        wires = [[rng.choice(vocab) for _ in range(rng.randint(8, 30))] for _ in range(6)]
        rows = []
        for i in range(n):
            words = list(rng.choice(wires))
            for _ in range(rng.randint(0, 6)):  # edit the wire a little
                words[rng.randrange(len(words))] = rng.choice(vocab)
            rows.append(
                ArticleRow(
                    i,
                    f"s{rng.randint(0, 8)}",
                    f"title {i}",
                    " ".join(words),
                    t0 + timedelta(seconds=i),
                    rng.choice([None, None, "AFP", "Reuters"]),
                    rng.choice([None, None, None, f"k{rng.randint(0, 3)}"]),
                )
            )
        assert trend.independent_source_count(rows) == naive(rows), trial


# ---- fourth verification round (W1-W4) ----


def _members(*bodies: bytes) -> list[bytes]:
    import gzip

    return [gzip.compress(b) for b in bodies]


def test_gzip_members_split_at_chunk_boundaries_are_all_read() -> None:
    from now.netguard import read_body

    deadline = time.monotonic() + 5
    two = _members(b"AAAA", b"BBBB")
    assert read_body(iter(two), "gzip", 1000, deadline) == b"AAAABBBB"
    joined = b"".join(two)
    assert read_body(iter([joined]), "gzip", 1000, deadline) == b"AAAABBBB"
    for cut in range(1, len(joined)):  # every possible split of the two-member body
        assert read_body(iter([joined[:cut], joined[cut:]]), "gzip", 1000, deadline) == b"AAAABBBB"
    byte_by_byte = [joined[i : i + 1] for i in range(len(joined))]
    assert read_body(iter(byte_by_byte), "gzip", 1000, deadline) == b"AAAABBBB"


def test_gzip_trailing_junk_after_last_member_is_ignored() -> None:
    from now.netguard import read_body

    deadline = time.monotonic() + 5
    one = _members(b"AAAA")[0]
    assert read_body(iter([one, b"junk" * 10]), "gzip", 1000, deadline) == b"AAAA"
    assert read_body(iter([one + b"\x1f"]), "gzip", 1000, deadline) == b"AAAA"
    assert read_body(iter([one, b"\x1f", b"zz"]), "gzip", 1000, deadline) == b"AAAA"


def test_truncated_second_gzip_member_is_rejected() -> None:
    from now.netguard import BodyUndecodable, read_body

    first, second = _members(b"AAAA", b"B" * 500)
    with pytest.raises(BodyUndecodable):
        read_body(iter([first, second[:-5]]), "gzip", 10_000, time.monotonic() + 5)


def test_many_empty_gzip_members_are_refused() -> None:
    from now.netguard import BodyUndecodable, read_body

    empties = _members(b"")[0] * 500
    with pytest.raises(BodyUndecodable, match="members"):
        read_body(iter([empties]), "gzip", 1000, time.monotonic() + 5)


def test_only_empty_chunks_hit_the_deadline() -> None:
    from now.netguard import BodyTimeout, read_body

    def empties():  # type: ignore[no-untyped-def]
        while True:
            yield b""

    for enc in ("gzip", "deflate", ""):
        with pytest.raises(BodyTimeout):
            read_body(empties(), enc, 1000, time.monotonic() + 0.3)


@pytest.mark.parametrize(
    "text,agency",
    [
        ("Washington (AFP) - El presidente dijo", "AFP"),
        ("París (AFP) - El gobierno", "AFP"),
        ("Berlin (dpa) - Die Regierung", "DPA"),
        ("Berlín (dpa) - El gobierno", "DPA"),
        ("Berlin/Washington (dpa) - Die", "DPA"),
        ("PARÍS, 8 dic 2026 (AFP) - El", "AFP"),
        ("PARIS, Dec 8, 2026 (AFP) - The", "AFP"),
        ("Madrid, 8 de diciembre (EFE).- El", "EFE"),
        ("Bogotá, 8 dic. (EFE).- El", "EFE"),
        ("MADRID, lunes 8 dic (EFE).- El", "EFE"),
        ("MADRID, 8 (EFE).- El", "EFE"),
        ("Nueva York, EE.UU., 8 dic (EFE).- El", "EFE"),
        ("São Paulo, 8 dic (EFE).- El", "EFE"),
        ("SÃO PAULO (AP) — El", "AP"),
        ("ZÜRICH, Dec 8 (Reuters) - The", "Reuters"),
        ("WASHINGTON/NEW YORK, Dec 8 (Reuters) - The", "Reuters"),
        ("NEW YORK/LONDON (Reuters) - The", "Reuters"),
        ("Dec 8 (Reuters) - The", "Reuters"),
        ("BANGKOK, Thailand (AP) — The", "AP"),
        ("MOSCOW, December 8. /TASS/. Russian", "TASS"),
        ("MOSCOW, December 8 /TASS/. Russian", "TASS"),
        ("Ankara, Türkiye (AA) - Turkish", "Anadolu"),
        ("MADRID (EFE) .- El", "EFE"),
        ("ST. LOUIS (AP) — The", "AP"),
    ],
)
def test_real_datelines_of_the_fourth_round_are_detected(text: str, agency: str) -> None:
    from now.normalize import detect_agency

    assert detect_agency(text) == agency


@pytest.mark.parametrize(
    "text",
    [
        "Advanced Placement (AP) - exam dates",
        "Alcoholics Anonymous (AA): weekly meeting",
        "The Automobile Association (AA) - Britain",
        "Revenue rose (TASS)",
        "Cuenta (AA)",
        "Sources say that Reuters (AP) - maybe",
    ],
)
def test_mixed_case_multiword_phrases_are_still_not_datelines(text: str) -> None:
    from now.normalize import detect_agency

    assert detect_agency(text) is None


@pytest.mark.parametrize("filler", [" ", "A ", "A.", "A,", "(", "(AP", "/", "A/", "é", "\n"])
def test_dateline_has_no_redos(filler: str) -> None:
    from now.normalize import detect_agency

    for prefix in ("WASHINGTON", "City, 12", "Dec 8", ""):
        start = time.perf_counter()
        detect_agency(prefix + filler * 100_000)
        assert time.perf_counter() - start < 1.0


@pytest.mark.parametrize(
    "text",
    [
        '[x](javascript:alert(1) "t")',
        "[x](javascript:alert((1)))",
        "[" + "a" * 201 + "](javascript:alert(1))",
        "[x](" + "a" * 501 + ")",
        "[x [y]](javascript:alert(1))",
        "[x](data:text/html;base64,AAAA)",
    ],
)
def test_claim_text_never_keeps_a_markdown_link_or_script_scheme(text: str) -> None:
    from now.llm import _claim_text

    out = _claim_text(text).lower()
    assert "](" not in out and "javascript:" not in out and "data:" not in out


@pytest.mark.parametrize(
    "text",
    [
        "[x]data:(jav&#x61;script:alert(1))",
        "[x]data:(javascript:alert(1))",
        "[x]javascript:(//evil.example/p)",
        "[x]data:(ftp://evil.example/p)",
        "[x]data:(file:///etc/passwd)",
        "[x]vbscript:(&#106;avascript&#58;alert(1))",
        "[x]  (//evil.example)",
        "jjavascript:avascript:alert(1)",
    ],
)
def test_claim_text_scheme_removal_cannot_rebuild_a_link(text: str) -> None:
    import re

    from now.llm import _claim_text

    out = _claim_text(text)
    assert not re.search(r"\]\s*\(", out)
    assert not re.search(r"(?i)(javascript|vbscript|data)\s*:", out)


# ---- final review (Opus) ----


def test_retry_after_accepts_seconds_and_http_dates() -> None:
    from datetime import UTC, datetime

    from now.ingest import _parse_retry_after

    now = datetime(2026, 12, 9, 12, 0, 0, tzinfo=UTC)
    assert _parse_retry_after("120", now) == 120
    assert _parse_retry_after("Wed, 09 Dec 2026 12:05:00 GMT", now) == 300
    assert _parse_retry_after("Wed, 09 Dec 2026 11:00:00 GMT", now) == 0
    for bad in ("", None, "-5", "nan", "inf", "tomorrow", "Wed, 99 Foo 2026"):
        assert _parse_retry_after(bad, now) is None


def test_feed_fetch_refuses_an_https_to_http_redirect() -> None:
    import httpx

    from now.ingest import fetch_feed
    from tests.helpers import make_source

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.scheme == "https":
            return httpx.Response(302, headers={"location": "http://a.example/rss.xml"})
        raise AssertionError("the downgraded request must never be sent")

    res = fetch_feed(make_source(), httpx.Client(transport=httpx.MockTransport(handler)), None)
    assert res.status == "error"


def test_reader_refuses_a_host_outside_the_sources_reader_hosts() -> None:
    import httpx

    from now.reader import ReaderRefused, fetch_reader
    from tests.helpers import make_source

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request may leave for a foreign host")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    src = make_source(access_policy="reader_transient", reader_hosts=["allowed.example"])
    for url in (
        "https://other-publisher.example/story",
        "https://allowed.example.evil.example/story",
        "https://notallowed.example/story",
    ):
        with pytest.raises(ReaderRefused, match="reader_hosts"):
            fetch_reader(url, src, client)


def test_registry_reader_policies_need_reader_hosts() -> None:
    from pydantic import ValidationError

    from now.registry import SourceEntry
    from tests.test_registry import entry

    with pytest.raises(ValidationError, match="reader_hosts"):
        SourceEntry(**entry(access_policy="reader_transient"))
    with pytest.raises(ValidationError):
        SourceEntry(**entry(access_policy="reader_transient", reader_hosts=["https://x.example/"]))
    SourceEntry(**entry(access_policy="reader_transient", reader_hosts=["news.example.org"]))


def test_read_endpoint_refuses_when_all_slots_are_busy(engine, session) -> None:  # type: ignore[no-untyped-def]
    import threading
    from concurrent.futures import ThreadPoolExecutor

    import httpx
    from fastapi.testclient import TestClient

    from now.api import create_app
    from tests.helpers import make_source
    from tests.test_reader import PAGE, URL, seed_article

    seed_article(session)
    inside, release = threading.Event(), threading.Event()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        inside.set()
        assert release.wait(10)
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})

    app = create_app(
        engine,
        [make_source(access_policy="reader_transient")],
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        read_concurrency=1,
    )
    api = TestClient(app)
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(api.get, "/read", params={"url": URL})
        assert inside.wait(10)
        busy = api.get("/read", params={"url": URL})
        assert busy.status_code == 503 and busy.headers["retry-after"] == "5"
        release.set()
        assert first.result(timeout=10).status_code == 200
    assert api.get("/read", params={"url": URL}).status_code == 200  # the slot was released


# ---- verification of the final-review fixes ----


@pytest.mark.parametrize(
    "bad",
    [
        "co",
        ".",
        "a.",
        "exa mple.org",
        "Example.org",
        "https://x.example",
        "x.example:80",
        "-a.example",
        "a..example",
    ],
)
def test_reader_hosts_must_be_plain_host_names(bad: str) -> None:
    from pydantic import ValidationError

    from now.registry import SourceEntry
    from tests.test_registry import entry

    with pytest.raises(ValidationError):
        SourceEntry(**entry(access_policy="reader_transient", reader_hosts=[bad]))


def test_an_empty_answer_removes_a_summary_built_from_other_articles(session) -> None:  # type: ignore[no-untyped-def]
    from now.enrich import enrich_story
    from now.models import StorySummary as StorySummaryRow
    from tests.test_llm import GOOD, _Tagged, make_story

    sid = make_story(session)
    trusted = {"src-a", "src-b", "src-c"}
    enrich_story(session, _Tagged(GOOD, "gemini:m1"), sid, trusted)
    assert session.get(StorySummaryRow, sid) is not None
    empty = _Tagged('{"claims": []}', "gemini:m2")  # new model, empty answer
    assert enrich_story(session, empty, sid, trusted) is False
    session.expire_all()
    assert session.get(StorySummaryRow, sid) is None  # not served as if it were current


def test_window_consume_is_atomic_under_threads() -> None:
    from concurrent.futures import ThreadPoolExecutor

    from now.api import _Window

    win = _Window(30, 60.0)
    with ThreadPoolExecutor(16) as pool:
        granted = sum(pool.map(lambda _: win.consume("k", 100.0), range(200)))
    assert granted == 30


def test_worker_main_reports_a_short_admin_token_without_a_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from now import worker

    monkeypatch.setenv("NOW_LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    monkeypatch.setenv("NOW_ADMIN_TOKEN", "short")
    assert worker.main() == 2
    assert "at least" in capsys.readouterr().err
