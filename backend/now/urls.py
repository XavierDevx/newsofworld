"""URL canonicalization: strip AMP markers, tracking parameters and fragments."""

import hashlib
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "dclid",
    "msclkid",
    "mc_cid",
    "mc_eid",
    "igshid",
    "ref",
    "ocid",
}
TRACKING_PREFIXES = ("utm_",)


_SLD = {"co", "com", "org", "net", "gov", "edu", "ac", "or", "ne", "go", "gob", "nom"}


def _looks_like_public_suffix(host: str) -> bool:
    """`co.uk`, `com.au`, `gob.cl`...: a second-level label under a two-letter country code.
    A heuristic instead of the public suffix list (which would add a dependency): it stops
    `amp.co.uk` from becoming `co.uk`; an unknown suffix is simply left with its `amp.`."""
    labels = host.split(".")
    return len(labels) == 2 and labels[0] in _SLD and len(labels[1]) == 2


def _strip_amp_path(path: str) -> str:
    segments = [s for s in path.split("/")]
    cleaned = [s for i, s in enumerate(segments) if not (s == "amp" and i > 0)]
    path = "/".join(cleaned)
    return path or "/"


def canonicalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise ValueError("not an http(s) URL with a host")
    host = parts.hostname.lower()
    rest = host[4:]
    if host.startswith("amp.") and "." in rest and not _looks_like_public_suffix(rest):
        host = rest  # amp.example.com yes; amp.org and amp.co.uk no
    path = _strip_amp_path(parts.path)
    if len(path) > 1:
        path = path.rstrip("/")
    query = sorted(
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in TRACKING_PARAMS and not k.lower().startswith(TRACKING_PREFIXES)
    )
    return urlunsplit(("https", host, path, urlencode(query), ""))


def url_hash(canonical_url: str) -> bytes:
    """16 bytes that identify a canonical URL in the tombstone table (Task 27). Not a secret:
    only a compact key, short enough to keep for weeks without costing the storage it saves."""
    return hashlib.sha256(canonical_url.encode()).digest()[:16]
