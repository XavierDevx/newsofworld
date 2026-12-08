# NOW Fase 1 (núcleo) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un NOW funcionando de punta a punta: ingesta de RSS, historias agrupadas, tendencia, resumen con citas verificadas, digest finito, API y front básico.

**Architecture:** Monorepo con `backend/` (Python, FastAPI, worker de ingesta separado de la API, Postgres con pgvector) y `frontend/` (React + Vite + TS, PWA). El registro de fuentes es YAML versionado en `sources/`. El LLM va detrás de un adaptador intercambiable y solo se invoca en el worker.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2 + Alembic, httpx, feedparser, trafilatura, sentence-transformers (`paraphrase-multilingual-MiniLM-L12-v2`, local), pgvector, pytest, ruff, mypy; React, Vite, TypeScript, Playwright, axe-core, Lighthouse.

**Spec:** `docs/superpowers/specs/2026-12-07-now-design.md`. Este plan cubre solo la Fase 1 (sección 7). "Cómo llegamos aquí", el grafo y la línea de tiempo (6.2a, Fase 2) tendrán su propio plan, bloqueado por un set etiquetado a mano de cadenas de antecedentes. Multimedia (Fase 3) y personalización con ML (Fase 4) también quedan fuera.

**Modelos (CLAUDE.md):** Sonnet orquesta y ejecuta; Haiku escribe y corre las pruebas.

## Global Constraints

- El repo no contiene texto de artículos de terceros: solo metadatos, extractos cortos (máx. 300 caracteres), resúmenes con cita y enlaces. El modo lector extrae a demanda y **no almacena**.
- Licencias: código PolyForm Noncommercial 1.0.0; docs y registro de fuentes CC BY-NC-SA 4.0. Dependencias con licencia compatible (puerta en CI).
- Keys de IA solo en el backend, por variable de entorno. Nada de lo que lee el usuario se envía a un LLM.
- Toda afirmación del resumen cita un `article_id` existente de la historia; sin sustento se muestra "sin fuente".
- Sin puntaje único izquierda-derecha de fuentes. Sin scroll infinito.
- Una historia cuenta fuentes **independientes**: lo republicado de un mismo cable cuenta como una.
- Ingesta idempotente por URL canónica, probada con concurrencia.
- Costo cero: Gemini free tier o DeepSeek, Open-Meteo sin key, Neon y Fly.io/Render en plan gratuito.
- Documentación en español; código, identificadores y commits en inglés.

## Review Focus

1. Feed con XML mal formado, codificación rara o ítems sin fecha: no debe romper el ciclo; sin fecha se usa `fetched_at`. (Task 4)
2. Fuente lenta, con 429 o caída: no bloquea a las demás; se aplica backoff y se registra. (Task 4)
3. El LLM cita un id inexistente o inventa una afirmación: el verificador la marca "sin fuente" y no se publica como sustentada. (Task 7)
4. Modo lector pedido para una fuente `link_only` o bloqueada por robots.txt: se rechaza y no se guarda nada. (Task 8)
5. Día sin historias, o artículos en japonés o árabe: el digest muestra su final claro y los embeddings no fallan. (Tasks 5 y 8)

---

### Task 1: Esqueleto del repo y puertas de CI

**Files:**
- Create: `backend/pyproject.toml`, `backend/now/__init__.py`, `backend/tests/test_smoke.py`, `docker-compose.yml` (Postgres con pgvector), `.github/workflows/ci.yml`, `.gitignore`, `.gitleaks.toml`
- Modify: `README.md` (agregar sección "Desarrollo local")

**Interfaces:**
- Produces: comando único `make check` (ruff, mypy, pytest, pip-audit, licencias) que usan todas las tareas; Postgres local en `postgresql://now:now@localhost:5432/now`.

- [ ] **Step 1: Test de humo** `test_smoke.py::test_package_imports` con `import now; assert now.__name__ == "now"`.
- [ ] **Step 2:** `git init`, crear `pyproject.toml` y `Makefile` con `check`; correr `make check`, esperado PASS.
- [ ] **Step 3:** CI en GitHub Actions con las mismas puertas más gitleaks y Postgres como servicio.
- [ ] **Step 4: Commit** `chore: scaffold backend and CI gates`.

### Task 2: Contratos: esquema de BD y registro de fuentes

**Files:**
- Create: `backend/now/models.py`, `backend/now/db.py`, `backend/alembic/versions/0001_initial.py`, `backend/now/registry.py`, `sources/sources.yaml` (15 fuentes iniciales), `sources/SCHEMA.md`
- Test: `backend/tests/test_registry.py`, `backend/tests/test_migrations.py`

**Interfaces:**
- Produces: `db.get_engine(url: str) -> Engine`; tablas `sources(id, feed_url, access_policy, ...)`, `raw_items(id, source_id, guid, payload, fetched_at)`, `articles(id, source_id, canonical_url UNIQUE, title, published_at, lang, extract, agency, syndication_key, embedding vector(384), story_id)`, `stories(id, first_published_at, primary_article_id)`, `story_summaries(story_id, content_hash, summary_json, created_at)`. `registry.SourceEntry` (pydantic: `id, name, country, language, type, ownership, editorial_line, quality, provenance, access_policy, feed_url`) y `registry.load_registry(path: Path) -> list[SourceEntry]`. `access_policy` es `Literal["link_only","reader_transient","reader_licensed"]`; `type` es `Literal["agency","state","public","private","partisan","tabloid","independent","specialized"]`.

- [ ] **Step 1: Tests.** `test_registry_rejects_missing_provenance` (entrada sin `provenance` → `ValidationError`); `test_registry_rejects_unknown_access_policy`; `test_sources_yaml_loads` (el YAML real carga ≥ 15 entradas con `id` únicos); `test_migration_upgrade_downgrade` (upgrade head y downgrade base sin error).
- [ ] **Step 2:** Correr; esperado FAIL.
- [ ] **Step 3:** Implementar modelos, migración y `load_registry`. Las 15 fuentes mezclan agencias o medios públicos, medios independientes y blogs especializados; `reader_licensed` queda **prohibido** en el YAML hasta verificar cada licencia (el validador lo rechaza si falta el campo `license_url`).
- [ ] **Step 4:** Correr; esperado PASS. **Step 5: Commit** `feat: schema and source registry contracts`.

### Task 3: Canonicalización de URL

**Files:**
- Create: `backend/now/urls.py`
- Test: `backend/tests/test_urls.py`

**Interfaces:**
- Produces: `canonicalize_url(url: str) -> str`.

- [ ] **Step 1: Tests** (`pytest.mark.parametrize`): `https://x.com/a/?utm_source=t&fbclid=1` → `https://x.com/a`; `https://x.com/amp/a` y `https://x.com/a/amp` y `https://amp.x.com/a` → `https://x.com/a`; `HTTP://X.com/a#frag` → `https://x.com/a`; se conservan parámetros que no son de tracking (`?id=7`) y se ordenan.
- [ ] **Step 2:** Correr; esperado FAIL. **Step 3:** Implementar con `urllib.parse`; lista de parámetros de tracking como constante. **Step 4:** PASS. **Step 5: Commit** `feat: canonical url`.

### Task 4: Ingesta idempotente y resiliente

**Files:**
- Create: `backend/now/ingest.py`
- Test: `backend/tests/test_ingest.py`, `backend/tests/fixtures/feeds/` (RSS válido, XML roto, sin fechas)

**Interfaces:**
- Consumes: `canonicalize_url`, `SourceEntry`, `get_engine`.
- Produces: `fetch_feed(source: SourceEntry, client: httpx.Client, state: FetchState | None) -> FetchResult` (con ETag y If-Modified-Since; `FetchResult.status in {"ok","not_modified","error"}`); `store_items(session: Session, source: SourceEntry, items: list[FeedItem]) -> int` (devuelve filas nuevas).

- [ ] **Step 1: Tests.** `test_store_items_is_idempotent` (mismo feed dos veces → 0 nuevas la segunda); `test_concurrent_store_same_url_yields_one_row` (dos hilos con la misma URL canónica → `count == 1`, sin excepción); `test_malformed_xml_returns_error_not_raise`; `test_item_without_date_uses_fetched_at`; `test_429_triggers_backoff_and_does_not_block_other_sources` (cliente simulado con `httpx.MockTransport`; la segunda fuente se procesa); `test_not_modified_skips_parsing`.
- [ ] **Step 2:** Correr; esperado FAIL. **Step 3:** Implementar con `INSERT ... ON CONFLICT (canonical_url) DO NOTHING`; backoff exponencial con tope y límite de tasa por dominio. **Step 4:** PASS. **Step 5: Commit** `feat: idempotent resilient ingestion`.

### Task 5: Normalización, agencia y sindicación

**Files:**
- Create: `backend/now/normalize.py`
- Test: `backend/tests/test_normalize.py`

**Interfaces:**
- Consumes: `FeedItem` (Task 4).
- Produces: `detect_agency(text: str) -> str | None`; `syndication_key(title: str, extract: str) -> str`; `normalize_item(item: FeedItem, source: SourceEntry) -> ArticleDraft` (`ArticleDraft`: `title, canonical_url, published_at, lang, extract, agency, syndication_key`).

- [ ] **Step 1: Tests.** `detect_agency("(Reuters) - Texto")` → `"Reuters"`; `"según AFP"` → `"AFP"`; `"texto sin agencia"` → `None`; `test_syndication_key_equal_for_same_cable_with_different_headline_casing_and_whitespace`; `test_extract_is_truncated_to_300_chars`; `test_japanese_and_arabic_titles_normalize_without_error`.
- [ ] **Step 2–4:** FAIL, implementar (idioma con `langdetect` o el del feed), PASS. **Step 5: Commit** `feat: normalization and agency detection`.

### Task 6: Embeddings y agrupación en historias (EDD)

**Precondición:** `eval/clustering_labeled.csv` (columnas `article_id,story_label`) con al menos 60 artículos reales etiquetados a mano por Javier. El primer paso genera el CSV candidato; **la etiqueta la pone Javier, no el agente**.

**Files:**
- Create: `backend/now/cluster.py`, `backend/scripts/export_candidates.py`, `eval/README.md`
- Test: `backend/tests/test_cluster.py`, `backend/tests/test_cluster_eval.py`

**Interfaces:**
- Consumes: tablas `articles`, `stories`.
- Produces: `embed(texts: list[str]) -> np.ndarray` (forma `(n, 384)`, normalizada); `assign_story(session: Session, article_id: int, threshold: float = 0.78, window_hours: int = 72) -> int` (devuelve `story_id`; crea la historia si ninguna supera el umbral); `pairwise_f1(pred: dict[int,int], gold: dict[int,int]) -> float`.

- [ ] **Step 1:** Exportar 100 artículos candidatos de un ciclo real de ingesta a CSV y pedir a Javier que etiquete. Detenerse hasta tenerlo.
- [ ] **Step 2: Tests.** `test_embed_shape_and_unit_norm` (incluye texto japonés y árabe); `test_same_event_two_languages_same_story` (par EN/ES de un fixture); `test_unrelated_articles_new_story`; `test_story_primary_is_earliest_article`; `test_cluster_eval_pairwise_f1_at_least_0_80` (marcado `eval`, usa el CSV; umbral inicial 0.80, se ajusta con Javier tras ver el primer resultado).
- [ ] **Step 3–4:** FAIL, implementar centroide por historia y asignación al más cercano dentro de la ventana; ajustar `threshold` con el CSV, PASS. **Step 5: Commit** `feat: multilingual embeddings and incremental clustering`.

### Task 7: Tendencia y resumen con citas verificadas

**Files:**
- Create: `backend/now/trend.py`, `backend/now/llm.py`, `backend/now/enrich.py`
- Test: `backend/tests/test_trend.py`, `backend/tests/test_llm.py`

**Interfaces:**
- Consumes: `articles`, `stories`.
- Produces: `independent_source_count(articles: list[ArticleRow]) -> int` (colapsa por `syndication_key` y por `agency`); `trend_score(story: StoryStats, now: datetime) -> float`; `LLMProvider` (Protocol: `generate(prompt: str) -> str`) con `GeminiProvider` y `DeepSeekProvider`; `StorySummary` (`claims: list[Claim]`, `Claim(text: str, article_ids: list[int])`); `summarize_story(provider: LLMProvider, articles: list[ArticleRow]) -> StorySummary`; `verify_citations(summary: StorySummary, valid_ids: set[int]) -> list[Claim]` (devuelve las afirmaciones sin sustento); `enrich_story(session, provider, story_id) -> None` (cache por `content_hash`, no llama al LLM si el hash no cambió).

- [ ] **Step 1: Tests.** `test_twenty_outlets_same_wire_count_as_one_source`; `test_trend_score_grows_with_independent_sources_and_decays_with_age`; `test_verify_citations_flags_nonexistent_article_id`; `test_enrich_story_uses_cache_when_hash_unchanged` (proveedor falso cuenta llamadas: 1, no 2); `test_unsupported_claim_is_rendered_as_sin_fuente`; `test_provider_is_swappable_via_config` (mismo test con ambos adaptadores usando respuestas simuladas, sin red).
- [ ] **Step 2–4:** FAIL, implementar; el prompt incluye solo títulos y extractos y pide JSON con `article_ids` por afirmación; PASS. **Step 5: Commit** `feat: trend score and cited summaries`.

### Task 8: API, modo lector y OPML

**Files:**
- Create: `backend/now/api.py`, `backend/now/reader.py`, `backend/now/opml.py`
- Test: `backend/tests/test_api.py`, `backend/tests/test_reader.py`, `backend/tests/test_opml.py`

**Interfaces:**
- Consumes: todo lo anterior.
- Produces: `GET /stories?section=` y `GET /digest` (finito: lista más `{"end": true}`), `GET /stories/{id}`, `GET /sources`, `POST /sources/opml`, `GET /read?url=`; `reader.fetch_reader(url: str, source: SourceEntry, client: httpx.Client) -> ReaderResult` que lanza `ReaderRefused` si `access_policy == "link_only"` o robots.txt lo prohíbe; `opml.parse_opml(xml: bytes) -> list[OpmlFeed]`.

- [ ] **Step 1: Tests.** `test_digest_empty_day_returns_end_marker`; `test_digest_has_at_most_20_stories_and_end_marker`; `test_read_refused_for_link_only_source` (HTTP 403, nada insertado en la BD); `test_read_refused_when_robots_disallow`; `test_read_does_not_persist_text` (tras la llamada, ninguna tabla contiene el cuerpo); `test_opml_import_creates_sources_and_skips_duplicates`; `test_story_detail_includes_source_profile_and_primary_article`.
- [ ] **Step 2–4:** FAIL, implementar con `trafilatura` para extraer; PASS. **Step 5: Commit** `feat: api, reader mode and opml import`.

### Task 9: Worker, ciclo completo y prueba de extremo a extremo de datos

**Files:**
- Create: `backend/now/worker.py`, `backend/now/config.py`
- Test: `backend/tests/test_worker_e2e.py`

**Interfaces:**
- Produces: `run_cycle(settings: Settings, client: httpx.Client, provider: LLMProvider) -> CycleReport` (`CycleReport`: `fetched, new_articles, new_stories, enriched, errors`); `python -m now.worker` ejecuta un ciclo.

- [ ] **Step 1: Test.** `test_cycle_from_feed_fixtures_to_enriched_story`: tres fixtures de feeds (dos con el mismo cable, uno en otro idioma) → `new_stories == 1`, `independent_source_count == 2`, resumen con citas válidas, segundo ciclo idéntico → `new_articles == 0`.
- [ ] **Step 2–4:** FAIL, implementar, PASS. **Step 5: Commit** `feat: worker cycle`.
- [ ] **Step 6 (paso de riesgo, otra persona o agente distinto del autor):** revisar Tasks 4 a 9 buscando condiciones de carrera, rutas que guarden texto de terceros y fugas de keys; registrar hallazgos en `docs/revisiones/fase1-riesgo.md`.

### Task 10: Dirección de arte (`DESIGN.md`)

**Files:**
- Create: `DESIGN.md`

- [ ] **Step 1:** Con la skill `frontend-design` (y taste-skill o anti-slop si Javier ya las instaló), proponer 2 direcciones (tipografía, color, densidad de lectura, movimiento, tratamiento de "fin del camino") con ejemplos concretos para las pantallas Hoy y Historia.
- [ ] **Step 2:** Javier elige y aprueba. **Detenerse; no escribir componentes sin `DESIGN.md` aprobado.**

### Task 11: Front básico (PWA)

**Files:**
- Create: `frontend/` (Vite + React + TS), `frontend/src/pages/{Today,Story,Sources,Reader}.tsx`, `frontend/src/api.ts`, `frontend/src/WeatherWidget.tsx`, `frontend/tests/e2e.spec.ts`
- Modify: `.github/workflows/ci.yml` (Playwright, axe, Lighthouse)

**Interfaces:**
- Consumes: endpoints de Task 8 y Open-Meteo (`https://api.open-meteo.com/v1/forecast`, sin key).
- Produces: pantallas Hoy (digest con final claro), Historia (primaria arriba, otras fuentes con perfil editorial, resumen con citas enlazadas, "sin fuente" visible), Fuentes (perfiles, importar OPML), Modo lectura, widget de clima.

- [ ] **Step 1: Tests Playwright.** `today shows end-of-digest marker`; `story page links every claim to a source article`; `reader page shows refusal message for link_only source and offers the original link`; `weather widget falls back to a "sin ubicación" state when geolocation is denied`; axe sin violaciones críticas en las 4 pantallas; Lighthouse accesibilidad ≥ 0.95 y rendimiento ≥ 0.85 (valores iniciales, se ajustan con Javier).
- [ ] **Step 2–4:** FAIL, implementar siguiendo `DESIGN.md`, PASS. **Step 5: Commit** `feat: basic pwa frontend`.

### Task 12: Despliegue y README de arquitectura

**Files:**
- Create: `docs/arquitectura.md`, `fly.toml` (o `render.yaml`), `docs/despliegue.md`
- Modify: `README.md` (estado, diagrama, aviso "source-available", contacto de retiro de fuentes)

- [ ] **Step 1:** Confirmar con Javier Fly.io o Render y crear la base en Neon; **las cuentas y claves las crea él**, no el agente.
- [ ] **Step 2:** Desplegar API y worker programado; verificar `GET /digest` en producción. **Step 3:** Correr gitleaks sobre todo el historial antes de hacer público el repo. **Step 4: Commit** `docs: architecture and deployment`.

---

## Self-review

- **Cobertura del spec (Fase 1):** ingesta (T4), normalización y agencia (T5), historias (T6), tendencia y resumen con citas (T7), digest y API (T8), OPML (T8), modo lector (T8), clima (T11), front básico (T11), despliegue y README (T12), contratos y CI (T1, T2), `DESIGN.md` (T10), licencias y auditoría (T1, T11). Fuera de este plan a propósito: 6.2a, grafo, GDELT, Guardian y NYT, multimedia, ML, analítica de consumo (G14).
- **Tamaño de la lista de fuentes:** el spec pide 60 a 100; este plan arranca con 15 y la ampliación es trabajo de curación de Javier, con verificación de licencias.
- **Tipos consistentes:** `SourceEntry`, `FeedItem`, `ArticleDraft`, `StorySummary` y `verify_citations` se usan con las mismas firmas donde se consumen.
