"""Normalization: language, agency attribution and syndication fingerprint."""

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime

from langdetect import DetectorFactory, LangDetectException, detect
from sqlalchemy import select
from sqlalchemy.orm import Session

from now.ingest import EXTRACT_MAX, FeedItem, _extract
from now.models import Article
from now.registry import SourceEntry
from now.urls import canonicalize_url

DetectorFactory.seed = 0

AGENCIES = (
    "Reuters",
    "AFP",
    "AP",
    "EFE",
    "ANSA",
    "Xinhua",
    "Bloomberg",
    "DPA",
    "Kyodo",
    "TASS",
    "Anadolu",
)
_NAMES = "|".join(AGENCIES + tuple(a.upper() for a in AGENCIES))  # names are case-sensitive
CREDIT_WINDOW = 100  # a "según AFP" / "by AP" credit only counts at the head of the text
# Datelines open the text: "LONDON (Reuters) - ...", "MADRID (EFE).- ...", "Berlín, 8 dic (dpa) - ...",
# "NEW YORK (AP) _ ...", "MOSCOW, December 8 /TASS/. ...", or a bare "(Reuters) - ...". The place is
# ALL CAPS or "City, <date>", so a sentence such as "Advanced Placement (AP) - exam" or an acronym
# ending a headline is not a credit. Agency names are case-insensitive here only ("dpa").
_PLACE = (
    r"(?:[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ .'’-]{1,40}"
    r"|[A-Za-zÁÉÍÓÚÑáéíóúñ .'’-]{1,30},\s*(?:\d{1,2}\s+\w{3,10}|\w{3,10}\s+\d{1,2}))"
)
_DATELINE_NAMES = _NAMES + "|AA"  # AA (Anadolu) is only safe inside a full dateline
_DATELINE = re.compile(
    rf"^\s*(?:{_PLACE},?\s*)?\((?P<a>(?i:{_DATELINE_NAMES}))\)(?:\.?\s*[-–—_]|\s*:)"
    rf"|^\s*(?:{_PLACE}\s*)?/(?P<b>(?i:{_DATELINE_NAMES}))/\s*[.:\-–—_]"
)
_CREDIT = re.compile(
    rf"(?i:según|segun|via|by|source:|con información de)\s+(?P<a>{_NAMES})(?![A-Za-z])"
)


@dataclass
class ArticleDraft:
    title: str
    canonical_url: str
    published_at: datetime
    lang: str | None
    extract: str
    agency: str | None
    syndication_key: str


def detect_agency(text: str) -> str | None:
    """Agency named in a dateline "(Reuters)" anywhere, or in a credit at the head of the text.
    A mid-text mention ("... según AFP" far into a report) is not attribution."""
    m = _DATELINE.search(text) or _CREDIT.search(text[:CREDIT_WINDOW])
    if m:
        groups = m.groupdict()
        found = groups.get("a") or groups.get("b") or ""
        if found.lower() == "aa":
            return "Anadolu"
        return next((a for a in AGENCIES if a.lower() == found.lower()), found)
    return None


def agency_of(title: str, extract: str) -> str | None:
    return detect_agency(extract) or detect_agency(title)


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def syndication_key(title: str, extract: str) -> str:
    body = _norm(extract)
    basis = body[:200] if len(body) >= 40 else _norm(title)
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def _lang(text: str, fallback: str | None) -> str | None:
    try:
        return detect(text) if text.strip() else fallback
    except LangDetectException:
        return fallback


def normalize_item(item: FeedItem, source: SourceEntry) -> ArticleDraft:
    extract = _extract(item.summary)
    return ArticleDraft(
        title=item.title,
        canonical_url=canonicalize_url(item.url),
        published_at=item.published_at or datetime.now(UTC),
        lang=_lang(f"{item.title}. {extract}", source.language),
        extract=extract[:EXTRACT_MAX],
        agency=agency_of(item.title, extract),
        syndication_key=syndication_key(item.title, extract),
    )


def normalize_pending(session: Session, sources: dict[str, SourceEntry]) -> int:
    """Fill lang, agency and syndication_key on articles not yet normalized."""
    rows = session.scalars(select(Article).where(Article.syndication_key.is_(None))).all()
    for art in rows:
        src = sources.get(art.source_id)
        art.lang = _lang(f"{art.title}. {art.extract}", src.language if src else None)
        art.agency = agency_of(art.title, art.extract)
        art.syndication_key = syndication_key(art.title, art.extract)
    session.commit()
    return len(rows)
