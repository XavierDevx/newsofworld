"""Section topic of a story (Task 13): the nearest short description to the story's centroid.

No LLM and no registry input: the multilingual embedder that clusters the articles also places a
few descriptions (English and Spanish) in the same space. A story takes a topic only when a topic
description beats every "everything else" description and a minimum score. The descriptions and the
minimum are untuned guesses: the tests prove the mechanism, not the accuracy (see the task document).
"""

from datetime import UTC, datetime, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from now.cluster import embed
from now.models import Story

TOPICS = ("business", "tech", "health", "screen")
WINDOW_HOURS = 72
MIN_SCORE = 0.25

# class -> descriptions. The classes without a topic keep politics, war or sport out of the four.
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
    ),
    "conflict": (
        "War, conflict and international diplomacy: armies, attacks and ceasefires",
        "Guerra, conflictos y diplomacia internacional: ejércitos, ataques y altos al fuego",
    ),
    "crime": ("Crime, courts and police", "Crimen, tribunales y policía"),
    "sport": (
        "Sports: football, tennis, matches and championships",
        "Deportes: fútbol, tenis, partidos y campeonatos",
    ),
    "weather": (
        "Weather, climate, natural disasters and accidents",
        "Clima, desastres naturales y accidentes",
    ),
    "society": (
        "Society, education, religion and culture",
        "Sociedad, educación, religión y cultura",
    ),
}


def classify(centroids: np.ndarray) -> list[tuple[str | None, float]]:
    """For each unit-length centroid: (topic or None, the best class score). Pure given the
    embedder: the descriptions are embedded on every call (about 25 short texts)."""
    if len(centroids) == 0:
        return []
    names = list(_DESCRIPTIONS)
    texts = [d for n in names for d in _DESCRIPTIONS[n]]
    owner = [i for i, n in enumerate(names) for _ in _DESCRIPTIONS[n]]
    sims = np.asarray(centroids, dtype=np.float32) @ np.asarray(embed(texts), dtype=np.float32).T
    out: list[tuple[str | None, float]] = []
    for row in sims:
        per_class = np.full(len(names), -1.0, dtype=np.float32)
        for col, cls in enumerate(owner):
            per_class[cls] = max(per_class[cls], row[col])
        best = int(per_class.argmax())
        score = float(per_class[best])
        topic = names[best] if names[best] in TOPICS and score >= MIN_SCORE else None
        out.append((topic, score))
    return out


def classify_recent(session: Session, hours: int = WINDOW_HOURS) -> int:
    """Set topic and topic_score on the stories of the last `hours` hours (idempotent: a story's
    centroid moves as articles join, so every cycle recomputes). Returns how many were looked at."""
    cutoff = datetime.now(UTC) - timedelta(hours=hours)
    stories = session.scalars(
        select(Story).where(Story.last_published_at >= cutoff, Story.centroid.is_not(None))
    ).all()
    if not stories:
        return 0
    results = classify(np.stack([np.asarray(s.centroid, dtype=np.float32) for s in stories]))
    for story, (topic, score) in zip(stories, results, strict=True):
        story.topic, story.topic_score = topic, round(score, 4)
    session.commit()
    return len(stories)
