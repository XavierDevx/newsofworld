"""SSRF guard: a host is fetchable only if every address it resolves to is globally routable.

The system resolver does the parsing, so legacy numeric forms (2130706433, 0x7f.1, 127.1,
0177.0.0.1, 0) are judged by the address they really mean. Residual risk: DNS rebinding
(the name can resolve differently when the connection is made); see the risk ledger."""

import ipaddress
import socket
import time
import zlib
from collections.abc import Callable, Iterable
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


def _decoder_factory(encoding: str) -> "Callable[[], zlib._Decompress] | None":
    enc = encoding.strip().lower()
    if enc in ("", "identity"):
        return None
    if enc in ("gzip", "x-gzip"):
        return lambda: zlib.decompressobj(zlib.MAX_WBITS | 16)
    if enc == "deflate":
        return lambda: zlib.decompressobj(zlib.MAX_WBITS)
    raise BodyUndecodable("unsupported content-encoding")


def read_body(
    raw_chunks: Iterable[bytes], encoding: str, max_bytes: int, deadline_at: float
) -> bytes:
    """Read a response body under a byte cap (applied to the DECODED size) and a deadline.

    Takes the raw network chunks (httpx ``iter_raw()`` with no chunk size, which yields at
    every network read) so the deadline is checked on every read instead of every 64 KiB,
    and decodes gzip/deflate itself with a bounded output so a compression bomb is cut
    before it expands. The deadline is evaluated between reads: a server that sends nothing
    is bounded by the per-read timeout, so the worst overshoot is one read timeout.

    A compressed body that ends before its stream does is rejected (truncated); gzip members
    are concatenated; bytes after the end of the stream are ignored unless they start another
    gzip member. `deflate` bodies without the zlib wrapper (raw deflate, sent by some servers)
    get exactly one retry at the very start of the body; any other failure is final."""
    enc = encoding.strip().lower()
    make = _decoder_factory(enc)
    decoder = make() if make else None
    out: list[bytes] = []
    total = 0
    started = False  # a decoder call already succeeded
    retried_raw = False
    got_input = False
    for raw in raw_chunks:
        pending = raw
        while pending:
            if time.monotonic() > deadline_at:
                raise BodyTimeout
            got_input = True
            if decoder is None:
                data, pending = pending, b""
            else:
                try:
                    data = decoder.decompress(pending, max(1, max_bytes - total + 1))
                except zlib.error as exc:
                    if enc == "deflate" and not started and not retried_raw:
                        retried_raw = True
                        decoder = zlib.decompressobj(-zlib.MAX_WBITS)
                        continue
                    raise BodyUndecodable("corrupt body") from exc
                started = True
                if decoder.eof:
                    rest = decoder.unused_data
                    pending = (
                        rest if (make and enc != "deflate" and rest[:2] == b"\x1f\x8b") else b""
                    )
                    if pending:
                        decoder = make()  # type: ignore[misc]
                else:
                    pending = decoder.unconsumed_tail
            total += len(data)
            if total > max_bytes:
                raise BodyTooLarge
            if data:
                out.append(data)
        if time.monotonic() > deadline_at:
            raise BodyTimeout
    if decoder is not None and got_input and not decoder.eof:
        raise BodyUndecodable("truncated body")
    return b"".join(out)
