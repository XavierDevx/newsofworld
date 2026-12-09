"""SSRF guard: a host is fetchable only if every address it resolves to is globally routable.

The system resolver does the parsing, so legacy numeric forms (2130706433, 0x7f.1, 127.1,
0177.0.0.1, 0) are judged by the address they really mean. Residual risk: DNS rebinding
(the name can resolve differently when the connection is made); see the risk ledger."""

import ipaddress
import socket
import time
import zlib
from collections.abc import Iterable, Iterator
from urllib.parse import urlsplit

# Prefixes that embed or tunnel an IPv4 address: judged as non-public outright (NAT64, SIIT,
# 6to4, Teredo), because the embedded address could be private.
_TUNNELS = tuple(
    ipaddress.ip_network(n)
    for n in ("64:ff9b::/96", "64:ff9b:1::/48", "::ffff:0:0:0/96", "2002::/16", "2001::/32")
)
# Not routable in practice but not flagged by ipaddress: IPv4-compatible (::/96), site-local,
# multicast and the 6to4 relay anycast block.
_UNROUTABLE = tuple(
    ipaddress.ip_network(n) for n in ("::/96", "fec0::/10", "ff00::/8", "192.88.99.0/24")
)


class BlockedAddress(Exception):
    """The target is not a public http(s) address. Messages never echo the URL."""


def getaddrinfo(host: str) -> list[tuple[int, int, int, str, tuple[str, int]]]:
    """Patchable seam over the system resolver."""
    return socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)  # type: ignore[return-value]


def is_public_host(host: str) -> bool:
    host = host.strip().strip("[]")
    if not host:
        return False
    try:
        infos = getaddrinfo(host)
    except (OSError, UnicodeError):
        return False
    if not infos:
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(str(info[4][0]).split("%")[0])
        except ValueError:
            return False
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        banned = _TUNNELS + _UNROUTABLE
        if not ip.is_global or any(ip in net for net in banned if net.version == ip.version):
            return False
    return True


def assert_public_url(url: str) -> None:
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError as exc:
        raise BlockedAddress("invalid url") from exc
    if parts.scheme not in ("http", "https") or not is_public_host(host):
        raise BlockedAddress("non-public address")


class BodyTooLarge(Exception):
    """The (decoded) body exceeded the byte cap."""


class BodyTimeout(Exception):
    """The body was not complete before the deadline."""


class BodyUndecodable(Exception):
    """Unsupported or corrupt Content-Encoding."""


ACCEPT_ENCODING = "gzip, deflate"


def _zlib_header(head: bytes) -> bool:
    """RFC 1950: CM = 8 and the first two bytes, read as a number, are a multiple of 31."""
    return len(head) >= 2 and (head[0] & 0x0F) == 8 and ((head[0] << 8) | head[1]) % 31 == 0


def _decoder_for(enc: str, head: bytes) -> "zlib._Decompress | None":
    if enc in ("", "identity"):
        return None
    if enc in ("gzip", "x-gzip"):
        return zlib.decompressobj(zlib.MAX_WBITS | 16)
    if enc == "deflate":  # servers send both the zlib-wrapped and the raw form
        return zlib.decompressobj(zlib.MAX_WBITS if _zlib_header(head) else -zlib.MAX_WBITS)
    raise BodyUndecodable("unsupported content-encoding")


def _regroup_head(raw_chunks: Iterable[bytes], need: int, deadline_at: float) -> Iterator[bytes]:
    """Merge the first chunks until `need` bytes are available (or the body ends), so the
    deflate flavour is decided on real bytes even if the server sent them one at a time.
    The deadline is checked on every chunk, empty ones included."""
    buffered = b""
    it = iter(raw_chunks)
    for chunk in it:
        if time.monotonic() > deadline_at:
            raise BodyTimeout
        buffered += chunk
        if len(buffered) >= need:
            break
    if buffered:
        yield buffered
    yield from it


MAX_GZIP_MEMBERS = 100  # a feed is one member; many empty members would only burn CPU
_GZIP_MAGIC = b"\x1f\x8b"


def read_body(
    raw_chunks: Iterable[bytes], encoding: str, max_bytes: int, deadline_at: float
) -> bytes:
    """Read a response body under a byte cap (applied to the DECODED size) and a deadline.

    Takes the raw network chunks (httpx ``iter_raw()`` with no chunk size, which yields at
    every network read) so the deadline is checked on every read instead of every 64 KiB,
    and decodes gzip/deflate itself with a bounded output so a compression bomb is cut
    before it expands. The deadline is evaluated between reads: a server that sends nothing
    is bounded by the per-read timeout, so the worst overshoot is one read timeout.

    A compressed body that ends before its stream does is rejected (truncated). gzip members
    are concatenated, also when a member ends exactly at a chunk boundary: the next bytes
    decide whether another member follows. When a stream ends and nothing continues it,
    reading stops, so trailing junk is never buffered. The `deflate` flavour (zlib-wrapped or
    raw) is chosen from the first two bytes; there is no retry path."""
    enc = encoding.strip().lower()
    if enc not in ("", "identity", "gzip", "x-gzip", "deflate"):
        raise BodyUndecodable("unsupported content-encoding")
    multi = enc in ("gzip", "x-gzip")
    out: list[bytes] = []
    total = 0
    decoder: zlib._Decompress | None = None
    chosen = False
    got_input = False
    stream_done = False
    between = False  # a gzip member just ended: the next two bytes decide if another starts
    lead = b""
    members = 1
    for raw in _regroup_head(raw_chunks, 2 if enc == "deflate" else 1, deadline_at):
        pending = raw
        while pending:
            if time.monotonic() > deadline_at:
                raise BodyTimeout
            got_input = True
            if between:
                pending, lead = lead + pending, b""
                if len(pending) < 2 and pending == _GZIP_MAGIC[: len(pending)]:
                    lead, pending = pending, b""  # possibly half a magic number: wait
                    break
                if pending[:2] != _GZIP_MAGIC:
                    pending, stream_done = b"", True
                    break
                members += 1
                if members > MAX_GZIP_MEMBERS:
                    raise BodyUndecodable("too many gzip members")
                decoder, between = _decoder_for(enc, pending), False
            if not chosen:
                decoder, chosen = _decoder_for(enc, pending), True
            if decoder is None:
                data, pending = pending, b""
            else:
                try:
                    data = decoder.decompress(pending, max(1, max_bytes - total + 1))
                except zlib.error as exc:
                    raise BodyUndecodable("corrupt body") from exc
                if decoder.eof:
                    if multi:
                        pending, between = decoder.unused_data, True
                    else:
                        pending, stream_done = b"", True
                else:
                    pending = decoder.unconsumed_tail
            total += len(data)
            if total > max_bytes:
                raise BodyTooLarge
            if data:
                out.append(data)
        if stream_done:
            break
        if time.monotonic() > deadline_at:
            raise BodyTimeout
    if decoder is not None and got_input and not decoder.eof:
        raise BodyUndecodable("truncated body")
    return b"".join(out)
