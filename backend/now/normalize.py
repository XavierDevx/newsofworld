"""Normalization: language, agency attribution and syndication fingerprint."""

import hashlib
import re
import unicodedata

from langdetect import DetectorFactory, LangDetectException, detect
from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from now.models import Article
from now.registry import SourceEntry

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
    "Europa Press",  # Spain
    "Prensa Latina",  # Cuba
    "Lusa",  # Portugal
    "Agência Brasil",  # Brazil
)
_NAMES = "|".join(AGENCIES + tuple(a.upper() for a in AGENCIES))  # names are case-sensitive
# Spelled-out forms and abbreviations that are not in AGENCIES because they are only safe in a
# dateline ("(PL)", "(AA)") or are long enough not to be ambiguous.
_ALIASES = {
    "aa": "Anadolu",
    "pl": "Prensa Latina",
    "associated press": "AP",
    "agence france-presse": "AFP",
    "agence france presse": "AFP",
}
_LONG_FORMS = "Associated Press|Agence France-Presse|Agence France Presse"
# An agency's own registry entry is one origin with the republishers that carry its dateline.
# Without this a wire counts twice: "src:europa-press" and "agency:Europa Press" (T13-3).
OWN_AGENCY = {
    "ansa-english": "ANSA",
    "xinhua-english": "Xinhua",
    "europa-press": "Europa Press",
    "agencia-brasil": "Agência Brasil",
    "prensa-latina": "Prensa Latina",
}
CREDIT_WINDOW = 100  # a "según AFP" / "by AP" credit only counts at the head of the text
# Datelines open the text: "LONDON (Reuters) - ...", "MADRID (EFE).- ...", "Berlín, 8 dic (dpa) - ...",
# "NEW YORK (AP) _ ...", "MOSCOW, December 8. /TASS/. ...", "Washington (AFP) - ..." or a bare
# "(Reuters) - ...". The place is ALL CAPS, a capitalised word, or "City[, Country], <date>", so a
# sentence such as "Advanced Placement (AP) - exam" or an acronym ending a headline is not a credit:
# a mixed-case place of several words ("Buenos Aires (Reuters) -") is accepted only for agency
# names that are not also common acronyms (not AP, AA, PL). Agency names are case-insensitive here
# only ("dpa"). Every part is bounded and the match is anchored.
_UP = "A-ZÀ-ÖØ-Þ"
_LET = "A-Za-zÀ-ÖØ-öø-ÿ"
_WORD = rf"[{_UP}][{_LET}'’-]{{1,30}}"
_COUNTRY = rf"[{_UP}][{_LET}.'’ -]{{1,30}}"
_DAYNUM = r"\d{1,2}"
_DATE = (
    rf"(?:(?:[{_LET}]{{3,10}}\.?\s+)?{_DAYNUM}(?:\s+(?:de\s+)?[{_LET}]{{3,10}}\.?)?(?:,?\s+(?:de\s+)?\d{{4}})?"
    rf"|[{_LET}]{{3,10}}\.?\s+{_DAYNUM}(?:,?\s+\d{{4}})?)"
)
_MONTH_DATE = rf"(?i:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|ene|abr|ago|dic)[{_LET}]{{0,8}}\.?\s+{_DAYNUM}"
# "City, <date>", "City, Country, <date>" and "City (Country), <date>"
_CITY_DATE = (
    rf"[{_UP}][{_LET} .'’/-]{{1,40}}(?:\s*\([{_UP}][{_LET} .'’-]{{1,30}}\))?"
    rf",\s*(?:{_COUNTRY},\s*)?{_DATE}"
)
_PLACE = (
    rf"(?:{_CITY_DATE}"
    rf"|(?:[{_UP}][{_UP} .'’/-]{{1,40}}|{_WORD}(?:/{_WORD})*)(?:,\s*{_COUNTRY})?"
    rf"|{_MONTH_DATE})"
)
_MULTI_PLACE = rf"{_WORD}(?:\s+(?:(?:de|del|la|las|los|do|da|dos|das|el|of|the)\s+)?{_WORD}){{1,3}}"
_DATELINE_NAMES = _NAMES + "|AA|PL|" + _LONG_FORMS  # AA, PL: only safe inside a full dateline
_SAFE_NAMES = "|".join(a for a in AGENCIES if a != "AP") + "|" + _LONG_FORMS
_DASH = r"(?:[\s.]*[-–—_]|\s*:)"
_DATELINE = re.compile(
    rf"^\s*(?:{_PLACE}[\s,]*)?\((?P<a>(?i:{_DATELINE_NAMES}))\){_DASH}"
    rf"|^\s*(?:{_PLACE}[\s.]*)?/(?P<b>(?i:{_DATELINE_NAMES}))/\s*[.:\-–—_]"
    rf"|^\s*{_MULTI_PLACE}\s*\((?P<c>(?i:{_SAFE_NAMES}))\){_DASH}"
    # "MADRID, 9 Dic. (EUROPA PRESS) El ..." has no dash, but a place with a date is a dateline
    rf"|^\s*{_CITY_DATE}[\s,]*\((?P<d>(?i:{_DATELINE_NAMES}))\)"
)
# Credits: "Según Efe", "Por EFE", "Fonte: Lusa", "Con información de la agencia EFE",
# "Segundo a Agência Brasil", "Edição: Agência Brasil", "By Reuters Staff", "(via AP)".
_KEYS = (
    r"(?:según|segun|segundo|por|fonte|fuente|fuentes|edição|edicao|edición|via|by|source"
    r"|con información d[eo]|con datos d[eo]|com informações d[aeo]|com dados d[aeo]"
    r"|información d[eo]|informações d[aeo]|agencia|agência)"
)
_UPPER_NAMES = "|".join(a.upper() for a in AGENCIES)
_ART = r"(?i:(?:a|la|el|da|de|the)\s+)?(?i:(?:agencia|agência|agency)\s+)?"
_NOT_A_PERSON = rf"(?!\s+(?!Staff|Reporting|News|Newsroom|Wire)[{_UP}][{_LET}])"
_CREDIT = re.compile(
    rf"(?i:\b{_KEYS})\s*:?\s+{_ART}"
    # ALL-CAPS names as before ...
    rf"(?:(?P<a>{_UPPER_NAMES})(?![A-Za-z])"
    # ... and any case ("Efe") unless it is the first name of a person ("Por Lusa Hernández")
    rf"|(?P<c>(?i:{_SAFE_NAMES}))(?![{_LET}]){_NOT_A_PERSON})"
)


def detect_agency(text: str) -> str | None:
    """Agency named in a dateline "(Reuters)" anywhere, or in a credit at the head of the text.
    A mid-text mention ("... según AFP" far into a report) is not attribution."""
    m = _DATELINE.search(text) or _CREDIT.search(text[:CREDIT_WINDOW])
    if m:
        found = next(v for v in m.groupdict().values() if v)
        if found.lower() in _ALIASES:
            return _ALIASES[found.lower()]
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


def normalize_pending(session: Session, sources: dict[str, SourceEntry]) -> int:
    """Fill lang, agency and syndication_key on articles not yet normalized."""
    rows = session.scalars(
        select(Article).options(defer(Article.embedding)).where(Article.syndication_key.is_(None))
    ).all()
    for art in rows:
        src = sources.get(art.source_id)
        art.lang = _lang(f"{art.title}. {art.extract}", src.language if src else None)
        art.agency = agency_of(art.title, art.extract) or OWN_AGENCY.get(art.source_id)
        art.syndication_key = syndication_key(art.title, art.extract)
    session.commit()
    return len(rows)
