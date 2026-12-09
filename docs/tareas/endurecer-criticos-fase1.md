# Corregir los hallazgos críticos de la revisión de riesgo (F1, F2, F3)

Tarea grande según `CLAUDE.md` (ingesta, API pública, política de fuentes). Fuente: `docs/revisiones/fase1-riesgo.md`.

## Spec textual del usuario

> "Corrige los hallazgos críticos primero" (Javier, 2026-12-08), tras la revisión de riesgo independiente.
> "XavierDevx" (Javier), respondiendo cuál es su handle de GitHub; corrige el contacto del `USER_AGENT` de `ingest.py`.

## Alcance

- **F1** Un ítem o cabecera de feed no puede detener el ciclo: URL inválida o demasiado larga, fechas absurdas, `Retry-After` no finito, error inesperado por fuente o por artículo.
- **F2** SSRF: el worker no pide direcciones no públicas, ni directas, ni por redirección, ni en formas numéricas alternativas.
- **F3** `POST /sources/opml` requiere token de administrador (desactivado si no hay token configurado) y tiene tope de feeds por petición.

Fuera de alcance (importantes y menores, F4 a F18): quedan abiertos en el informe.

## Ampliación (2026-12-09)

> "Siempre corrige todo primero antes de encomendarte en una nueva tarea." (Javier)

Alcance ampliado a todos los hallazgos abiertos: F4 a F18 y N1 a N5. Estado y límites aceptados en la sección "Estado de corrección" de `docs/revisiones/fase1-riesgo.md`.
