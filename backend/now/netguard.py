"""SSRF guard: a host is fetchable only if every address it resolves to is globally routable.

The system resolver does the parsing, so legacy numeric forms (2130706433, 0x7f.1, 127.1,
0177.0.0.1, 0) are judged by the address they really mean. Residual risk: DNS rebinding
(the name can resolve differently when the connection is made); see the risk ledger."""

import ipaddress
import socket
from urllib.parse import urlsplit

# Prefixes that embed or tunnel an IPv4 address: judged as non-public outright (NAT64, SIIT,
# 6to4, Teredo), because the embedded address could be private.
_TUNNELS = tuple(
    ipaddress.ip_network(n)
    for n in ("64:ff9b::/96", "64:ff9b:1::/48", "::ffff:0:0:0/96", "2002::/16", "2001::/32")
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
        if not ip.is_global or any(ip in net for net in _TUNNELS if net.version == ip.version):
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
