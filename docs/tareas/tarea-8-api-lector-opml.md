# Tarea 8: API, modo lector y OPML

Tarea grande según `CLAUDE.md` (API pública, política de acceso a fuentes, más de un módulo). Este documento fija la spec antes de escribir código.

## Spec textual del usuario

> "Sí, seguimos con la Tarea 8" (Javier, 2026-12-08), sobre la Tarea 8 del plan `docs/superpowers/plans/2026-12-08-now-fase1-nucleo.md`, que se toma como la spec literal:

- `GET /stories?section=` y `GET /digest` (finito: lista más `{"end": true}`), `GET /stories/{id}`, `GET /sources`, `POST /sources/opml`, `GET /read?url=`.
- `reader.fetch_reader(url, source, client) -> ReaderResult`, que lanza `ReaderRefused` si `access_policy == "link_only"` o robots.txt lo prohíbe.
- `opml.parse_opml(xml: bytes) -> list[OpmlFeed]`.
- Pruebas nombradas en el plan (Step 1), con TDD.

## Invariantes que esta tarea no puede romper

- El modo lector no guarda nada: ninguna tabla contiene el cuerpo extraído.
- Una fuente `link_only` o bloqueada por robots.txt se rechaza (HTTP 403) sin pedir la página.
- Sin puntaje izquierda-derecha: el perfil editorial es descriptivo y con procedencia.
- El digest es finito y termina con marcador explícito.

## Decisiones que la spec no resuelve

Quedan registradas como `Ruling:` en el ledger (`docs/revisiones/ledger-fase1.md`).
