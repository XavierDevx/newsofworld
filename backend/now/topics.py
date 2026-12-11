"""Section topic of a story (Task 13): the nearest short description to the story's centroid.

No LLM and no registry input: the multilingual embedder that clusters the articles also places a
few descriptions (English and Spanish) in the same space. A story takes a topic only when a topic
description beats every "everything else" description and a minimum score. A second, separate
contest decides whether a story is about Chile: Chile descriptions against international ones, no
absolute threshold. The descriptions and the minimum are untuned guesses: the tests prove the
mechanism, not the accuracy (see the task document).
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast

import numpy as np
from sqlalchemy import Table, bindparam, select, update
from sqlalchemy.orm import Session

from now.cluster import embed
from now.models import Story

TOPICS = ("business", "tech", "health", "screen", "sport")
WINDOW_HOURS = 24 * 7  # the window of /stories: a story that can be listed can be filtered
MIN_SCORE = 0.25

# class -> descriptions. Every class has four, so no class wins just by having more chances. The
# classes without a topic keep politics, war, crime, weather or lifestyle out of the topics.
# Science has its own class (so health and science descriptions do not split each other's votes) but
# is shown in the Health section, "Health & Science" (Task 22): see _SECTION_OF.
_DESCRIPTIONS: dict[str, tuple[str, ...]] = {
    "business": (
        "Business and economy: companies, markets, stocks, inflation, interest rates, trade and jobs",
        "Negocios y economía: empresas, mercados, bolsa, inflación, tasas de interés, comercio y empleo",
        "Company earnings, mergers, layoffs and corporate results",
        "Resultados de empresas, fusiones, despidos y finanzas",
    ),
    "tech": (
        "Technology: software, artificial intelligence, smartphones, computers, internet and cybersecurity",
        "Tecnología: software, inteligencia artificial, celulares, computadores, internet y ciberseguridad",
        "Tech companies, apps, chips and startups",
        "Empresas tecnológicas, aplicaciones, chips y startups",
    ),
    "health": (
        "Health and medicine: diseases, hospitals, vaccines, drugs, public health and nutrition",
        "Salud y medicina: enfermedades, hospitales, vacunas, medicamentos, salud pública y nutrición",
        "Medical research, clinical trials, epidemics and mental health",
        "Investigación médica, ensayos clínicos, epidemias y salud mental",
    ),
    "screen": (
        "Film and television: movies, series, streaming, actors, directors, box office and awards",
        "Cine y televisión: películas, series, streaming, actores, directores, taquilla y premios",
        "Hollywood, festivals, new releases and TV shows",
        "Estrenos, festivales y programas de televisión",
    ),
    "politics": (
        "Politics and government: elections, parliament, presidents and laws",
        "Política y gobierno: elecciones, parlamento, presidentes y leyes",
        "Government budgets, taxes, tariffs and public policy decisions",
        "Presupuesto público, impuestos, aranceles y decisiones de política pública",
    ),
    "conflict": (
        "War, conflict and international diplomacy: armies, attacks and ceasefires",
        "Guerra, conflictos y diplomacia internacional: ejércitos, ataques y altos al fuego",
        "Military operations, terrorism, sanctions and peace negotiations",
        "Operaciones militares, terrorismo, sanciones y negociaciones de paz",
    ),
    "crime": (
        "Crime, courts and police",
        "Crimen, tribunales y policía",
        "Murders, arrests, trials and sentences",
        "Asesinatos, detenciones, juicios y condenas",
    ),
    "sport": (
        "Sports: football, tennis, matches and championships",
        "Deportes: fútbol, tenis, partidos y campeonatos",
        "Olympic games, leagues, transfers and athletes",
        "Juegos olímpicos, ligas, fichajes y deportistas",
    ),
    "weather": (
        "Weather, climate, natural disasters and accidents",
        "Clima, desastres naturales y accidentes",
        "Earthquakes, floods, wildfires and storms",
        "Terremotos, inundaciones, incendios forestales y tormentas",
    ),
    "society": (
        "Society, education, religion and culture",
        "Sociedad, educación, religión y cultura",
        "Schools, universities, family, migration and social protests",
        "Escuelas, universidades, familia, migración y protestas sociales",
    ),
    "science": (
        "Science and environment: research, space, biodiversity, energy and climate change",
        "Ciencia y medio ambiente: investigación, espacio, biodiversidad, energía y cambio climático",
        "Scientists discover a new species, planet or technique",
        "Científicos descubren una nueva especie, planeta o técnica",
    ),
    "lifestyle": (
        "Lifestyle: travel, food, fashion, celebrities and personal opinion columns",
        "Estilo de vida: viajes, gastronomía, moda, famosos y columnas de opinión",
        "Tourism, restaurants, recipes and gossip",
        "Turismo, restaurantes, recetas y farándula",
    ),
}

# A class whose stories are listed under another section. Only the stories the clustering touches in a
# cycle are re-classified (Task 29), so giving science its own section later reaches the stored stories
# only as articles join them, unless `classify_recent(session)` is run once without `only`.
_SECTION_OF = {"science": "health"}

# The second contest (Chile or not). Used only with the share of Chilean outlets in the API: a
# Chilean outlet that covers a foreign story must not put it in the Chile section.
_CHILE = (
    "News from Chile: Santiago, Valparaíso, the Chilean government, Congress, regions and cities of Chile",
    "Noticias de Chile: Santiago, Valparaíso, el gobierno chileno, el Congreso, las regiones y comunas del país",
    "Chilean politics, carabineros, courts and public services in Chile",
    "Política chilena, carabineros, tribunales y servicios públicos en Chile",
)
_ABROAD = (
    "International news about other countries: foreign governments, world affairs and global events",
    "Noticias internacionales sobre otros países: gobiernos extranjeros, asuntos mundiales y eventos globales",
    "Events in the United States, Europe, the Middle East, Asia and Africa",
    "Hechos en Estados Unidos, Europa, Medio Oriente, Asia y África",
)


@dataclass(frozen=True)
class Result:
    topic: str | None  # one of TOPICS (the section it is listed under), or None
    score: float  # the best class score (the winning class, topic or not)
    chile: bool  # the story reads as Chilean news rather than as news from abroad


def classify(centroids: np.ndarray) -> list[Result]:
    """For each unit-length centroid, its topic and whether it reads as Chilean. Pure given the
    embedder: the descriptions are embedded on every call (about 60 short texts)."""
    if len(centroids) == 0:
        return []
    names = list(_DESCRIPTIONS)
    texts = [d for n in names for d in _DESCRIPTIONS[n]]
    owner = [i for i, n in enumerate(names) for _ in _DESCRIPTIONS[n]]
    vecs = np.asarray(embed([*texts, *_CHILE, *_ABROAD]), dtype=np.float32)
    n_topic, n_chile = len(texts), len(_CHILE)
    sims = np.asarray(centroids, dtype=np.float32) @ vecs.T
    out: list[Result] = []
    for row in sims:
        per_class = np.full(len(names), -1.0, dtype=np.float32)
        for col, cls in enumerate(owner):
            per_class[cls] = max(per_class[cls], row[col])
        best = int(per_class.argmax())
        score = float(per_class[best])
        section = _SECTION_OF.get(names[best], names[best])
        topic = section if section in TOPICS and score >= MIN_SCORE else None
        chile = bool(row[n_topic : n_topic + n_chile].max() > row[n_topic + n_chile :].max())
        out.append(Result(topic, score, chile))
    return out


def _write(session: Session, ids: list[int], centroids: list[np.ndarray]) -> int:
    """Classify the centroids and store the result of each story. A Core update by primary key:
    a story deleted meanwhile (the purge script does not take the cycle lock) is skipped, where
    the ORM would raise and fail the whole stage."""
    if not ids:
        return 0
    results = classify(np.stack(centroids))
    table = cast(Table, Story.__table__)
    session.execute(
        update(table)
        .where(table.c.id == bindparam("b_id"))
        .values(
            topic=bindparam("b_topic"), topic_score=bindparam("b_score"), chile=bindparam("b_chile")
        ),
        [
            {"b_id": i, "b_topic": r.topic, "b_score": round(r.score, 4), "b_chile": r.chile}
            for i, r in zip(ids, results, strict=True)
        ],
    )
    session.commit()
    return len(ids)


def classify_recent(
    session: Session, hours: int = WINDOW_HOURS, only: dict[int, np.ndarray] | None = None
) -> int:
    """Set topic, topic_score and chile on stories (idempotent). Returns how many were looked at.

    Without `only`: every story of the last `hours` hours, because a story's centroid moves as
    articles join. That reads the 384-float centroid of every story of the week (tens of
    thousands) on every cycle, which was most of the data the worker took from Neon (Task 29).
    With `only` (id -> centroid, the stories the clustering wrote this cycle) the centroids are
    already in memory: those are classified first, then the stories of the window that were never
    classified (`topic_score` is NULL: a missed stage, a crash) are read and classified. The
    order matters: the stories of `only` are new, so they would otherwise be read again."""
    cutoff = datetime.now(UTC) - timedelta(hours=hours)
    done = 0
    if only is not None:
        done += _write(
            session, list(only), [np.asarray(c, dtype=np.float32) for c in only.values()]
        )
    query = select(Story.id, Story.centroid).where(
        Story.last_published_at >= cutoff, Story.centroid.is_not(None)
    )
    if only is not None:
        query = query.where(Story.topic_score.is_(None))
    rows = session.execute(query).all()
    return done + _write(
        session, [r.id for r in rows], [np.asarray(r.centroid, dtype=np.float32) for r in rows]
    )
