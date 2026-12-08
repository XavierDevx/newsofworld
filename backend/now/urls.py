"""URL canonicalization: strip AMP markers, tracking parameters and fragments."""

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


def _strip_amp_path(path: str) -> str:
    segments = [s for s in path.split("/")]
    cleaned = [s for i, s in enumerate(segments) if not (s == "amp" and i > 0)]
    path = "/".join(cleaned)
    return path or "/"


def canonicalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    host = host.removeprefix("amp.")
    path = _strip_amp_path(parts.path)
    if len(path) > 1:
        path = path.rstrip("/")
    query = sorted(
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in TRACKING_PARAMS and not k.lower().startswith(TRACKING_PREFIXES)
    )
    return urlunsplit(("https", host, path, urlencode(query), ""))
