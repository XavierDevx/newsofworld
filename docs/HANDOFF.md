# Traspaso a Claude Code (2026-12-08)

Estado: **Tareas 1 a 7 del plan terminadas** en la rama `fase-1-nucleo` (8 commits sobre `main`). `make check` pasa (53 pruebas, 1 omitida, 1 deseleccionada). Falta desde la **Tarea 8** en adelante.

Plan: `docs/superpowers/plans/2026-12-08-now-fase1-nucleo.md`. Diseño: `docs/superpowers/specs/2026-12-07-now-design.md`. Registro de decisiones (rulings) por tarea: `docs/revisiones/ledger-fase1.md`. Léelo antes de seguir: las firmas reales difieren un poco del plan y están anotadas ahí.

## Cómo retomar

```bash
git checkout fase-1-nucleo
docker compose up -d db                       # Postgres con pgvector (en esta sesión se usó Postgres 16 local)
cd backend && uv venv .venv && uv pip install -e ".[dev,ml]"
make -C .. check
```

Pruebas que aquí no se pudieron correr (el sandbox no llega a Hugging Face): `pytest -m ml` (modelo multilingüe real) y `pytest -m eval` (necesita `eval/clustering_labeled.csv`).

## Modo de trabajo (decidido por Javier)

- Ejecución nativa: Sonnet implementa todo en una sesión; Haiku para pruebas; **la revisión final de toda la rama la hace Opus** (usar `review-package` y pasar el "Review Focus" del plan).
- TDD estricto (prueba que falla, luego código), un commit por tarea, ledger actualizado.
- No armar planes ni soluciones no pedidas: preguntar.

## Pendiente

1. **Tarea 8** API, modo lector y OPML. **Tarea 9** worker y ciclo e2e, más el paso de riesgo por un revisor distinto del autor.
2. **Tarea 6, parte que falta (requiere a Javier):** etiquetar ≥ 60 artículos (`backend/scripts/export_candidates.py`, `eval/README.md`), ajustar el umbral 0.78 y correr `pytest -m ml` y `pytest -m eval` con el modelo real. `SentenceTransformerEmbedder` está escrito pero **nunca se ejecutó**.
3. **Tarea 10** `DESIGN.md`: Javier elige la dirección de arte antes de cualquier componente. Skills de diseño: `docs/SETUP-SKILLS.md`.
4. **Tareas 11 y 12:** front, CI de Playwright/axe/Lighthouse, despliegue (Fly.io o Render + Neon; cuentas las crea Javier).

## No verificado (tratar como riesgo)

- Adaptadores de Gemini y DeepSeek: solo probados con respuestas simuladas; endpoints, modelos por defecto (`gemini-2.0-flash`, `deepseek-chat`) y formatos sin comprobar con llamadas reales.
- 16 fuentes en `sources/sources.yaml`: URLs de feed sin verificar en vivo; todas `link_only`; no hay fuentes chilenas todavía (Javier debe curarlas).
- Puerta de licencias en CI solo falla con AGPL; endurecer con lista de permitidas.

## Primer mensaje sugerido para Claude Code

> Lee `CLAUDE.md`, `docs/HANDOFF.md` y `docs/revisiones/ledger-fase1.md`. Las Tareas 1 a 7 del plan ya están hechas y commiteadas en la rama `fase-1-nucleo`; no las rehagas. Usa superpowers:executing-plans (ejecución nativa) para continuar desde la Tarea 8, con TDD, y deja la revisión final de la rama a Opus. Antes de empezar corre `make check` y dime el resultado.
