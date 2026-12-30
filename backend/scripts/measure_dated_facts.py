"""Spike, not product: do the Wikipedia articles found for big stories hold dated, referenced facts?

Prints counts and a few sentences of Wikipedia (CC BY-SA, each article linked), never publisher text.
"""

import re
import time
from datetime import date
from urllib.parse import quote, urlsplit

import httpx

TODAY = date(2026, 12, 29)
# (affair, language, article, date of the current event: what is older than it is an antecedent)
ARTICLES = [
    ("cuba", "es", "Ataques de Estados Unidos contra Cuba de 2026", date(2026, 12, 28)),
    ("cuba", "en", "2026 United States attack on Cuba", date(2026, 12, 28)),
    ("cuba", "es", "Crisis de Cuba de 2026", date(2026, 12, 28)),
    ("gaza", "es", "Víctimas de la guerra de Gaza", TODAY),
    ("gaza", "en", "Casualties of the Gaza war", TODAY),
    ("serbia", "en", "2026 Serbian presidential election", date(2026, 12, 27)),
    ("ebola", "es", "Epidemia de ébola en África Central de 2026", TODAY),
    ("ebola", "en", "2026 Ebola epidemic", TODAY),
    ("spain", "es", "Elecciones generales de España de 2026", TODAY),
    ("argentina", "es", "Ciudadanía argentina por inversión", TODAY),
    ("mapocho", "es", "Contaminación del río Mapocho de 2026", date(2026, 11, 25)),
    ("supercopa", "en", "2027 Supercopa de Chile", TODAY),
]
ES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
EN = "January February March April May June July August September October November December"
MONTHS = {name.lower(): n % 12 + 1 for n, name in enumerate((ES + " " + EN).split())}
M = "|".join(MONTHS) + "|setiembre"
MONTHS["setiembre"] = 9
DATES = [  # (pattern, group of day, month, year)
    (rf"(\d{{1,2}})(?:\.º|º)? de ({M})(?: (?:de|del) (\d{{4}}))?", 1, 2, 3),
    (rf"(\d{{1,2}}) ({M}),? (\d{{4}})", 1, 2, 3),
    (rf"({M}) (\d{{1,2}}), (\d{{4}})", 2, 1, 3),
    (rf"({M})(?: de| of|,)? (\d{{4}})", None, 1, 2),
    (r"\b(?:en|in|desde|since|durante|during) ((?:19|20)\d\d)\b", None, None, 1),
]
BACKGROUND = re.compile(r"antecedentes|contexto|historia|background|history|prelude", re.IGNORECASE)
MARK = re.compile(r"⟦(\d+)⟧")


def when(sentence: str) -> tuple[int | None, int | None, int | None] | None:
    """The first date of a sentence as (year, month, day); None when it has none."""
    for pattern, day, month, year in DATES:
        found = re.search(pattern, sentence, re.IGNORECASE)
        if found:
            y = int(found[year]) if found[year] else None
            m = MONTHS[found[month].lower()] if month else None
            return y, m, int(found[day]) if day else None
    return None


def older(found: tuple[int | None, int | None, int | None], current: date) -> bool:
    year, month, day = found
    year = year or current.year
    if month is None:
        return year < current.year
    return (year, month, day or 1) < (current.year, current.month, current.day if day else 1)


def facts(wikitext: str) -> list[tuple[str, str, list[str]]]:
    """(section, sentence, reference domains) for every sentence of the article's prose."""
    refs: list[list[str]] = []
    named: dict[str, list[str]] = {}

    def keep(match: re.Match[str]) -> str:
        head, body = match[1] or "", match[2] or ""
        urls = [urlsplit(u).hostname or "" for u in re.findall(r"https?://[^\s|}<\]]+", body)]
        urls = [u.removeprefix("www.") for u in urls if "archive.org" not in u]
        name = re.search(r"name\s*=\s*[\"']?([^\"'/>]+)", head)
        key = name[1].strip() if name else None
        if key and body:
            named[key] = urls
        refs.append(urls or named.get(key or "", []))
        return f"⟦{len(refs) - 1}⟧"

    text = re.sub(r"<!--.*?-->", "", wikitext, flags=re.DOTALL)
    text = re.sub(
        r"<ref([^>/]*(?:/(?!>)[^>/]*)*)(?:/>|>(.*?)</ref>)",
        keep,
        text,
        flags=re.DOTALL | re.IGNORECASE,
    )
    while True:  # templates and tables, innermost first
        text, n = re.subn(r"\{\{[^{}]*\}\}|\{\|(?:(?!\{\|).)*?\|\}", "", text, flags=re.DOTALL)
        if not n:
            break
    text = re.sub(
        r"\[\[(?:Archivo|File|Image|Imagen|Category|Categoría):(?:\[\[[^\]]*\]\]|[^\[\]])*\]\]",
        "",
        text,
    )
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"'{2,}|<[^<>]*>|\[https?://[^\]]*\]", "", text)
    text = re.sub(
        r"([.!?])\s*((?:⟦\d+⟧\s*)+)", r"\2\1 ", text
    )  # a ref after the stop is its sentence's
    out: list[tuple[str, str, list[str]]] = []
    section = ""
    for line in text.split("\n"):
        line = line.strip()
        heading = re.fullmatch(r"(={2,})\s*(.*?)\s*\1", line)
        if heading:
            if len(heading[1]) == 2:
                section = MARK.sub("", heading[2])
            continue
        if not line or line[0] in "|!{}":
            continue
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿\"«“])", line.lstrip("*#:; ")):
            marks = [int(n) for n in MARK.findall(sentence)]
            clean = MARK.sub("", sentence).strip()
            if len(clean) > 30:
                domains = sorted({d for n in marks for d in refs[n] if d})
                out.append((section, clean, domains if marks else []))
    return out


def fetch(client: httpx.Client, lang: str, title: str) -> str | None:
    params: dict[str, str | int] = {
        "action": "parse", "page": title, "prop": "wikitext", "format": "json",
        "formatversion": 2, "redirects": 1,
    }  # fmt: skip
    for wait in (5.0, 30.0, 90.0, 0.0):
        time.sleep(2.0)
        r = client.get(f"https://{lang}.wikipedia.org/w/api.php", params=params, timeout=30.0)
        if r.status_code == 200:
            body = r.json()
            return body["parse"]["wikitext"] if "parse" in body else None
        print(f"  http {r.status_code}, waiting {wait:.0f} s", flush=True)
        time.sleep(wait)
    return None


def main() -> None:
    """The candidate pool for Cuba: every dated, referenced sentence older than the strike."""
    client = httpx.Client(headers={"User-Agent": "NOW-measurement/1.0 (one-off research script)"})
    n = 0
    for _, lang, title, current in [a for a in ARTICLES if a[0] == "cuba"]:
        print(f"=== [{lang}] https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}")
        wikitext = fetch(client, lang, title)
        if wikitext is None:
            print("  not read")
            continue
        for section, text, domains in facts(wikitext):
            found = when(text)
            if found and domains and older(found, current):
                n += 1
                y, m, d = found[0] or current.year, found[1] or 0, found[2] or 0
                print(f"C{n}|{lang}|{y}-{m:02d}-{d:02d}|{section[:30]}|{text[:400]}")


if __name__ == "__main__":
    main()
