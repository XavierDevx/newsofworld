# NOW: News of World

Un lugar para entender el contexto de las noticias, no solo leerlas. Para cada historia, NOW muestra de 3 a 5 antecedentes que explican cómo se llegó a ella, con fuentes de agencias, medios públicos, medios alternativos y publicaciones especializadas, y con el perfil editorial de cada una a la vista.

**Estado:** diseño aprobado (2026-12-08). Sin código todavía. Falta el plan de implementación.

Proyecto de portafolio, no un producto. Orientado a ingeniería de datos, uso de APIs y backend, desarrollado con IA.

## Qué hay en esta carpeta

| Ruta | Contenido |
|---|---|
| `docs/superpowers/specs/2026-12-07-now-design.md` | Diseño completo (objetivos, arquitectura, fases, decisiones) |
| `docs/SETUP-SKILLS.md` | Cómo instalar las skills de diseño no genérico y revisarlas antes |
| `.claude/skills/elegir-estrategia-desarrollo/` | Skill que decide entre SDD, ODD orgánico, EDD, TDD o exploratoria; incluye el caso NOW |
| `CLAUDE.md` | Contexto e invariantes para Claude Code |
| `LICENSE`, `LICENSE-DOCS.md`, `CONTRIBUTING.md` | Licencia y reglas de aportes |

## Licencia

Código bajo **PolyForm Noncommercial 1.0.0**: se puede usar, estudiar, modificar y compartir para fines no comerciales. **Es source-available, no open source** en el sentido de la OSI. Documentación y registro de fuentes bajo CC BY-NC-SA 4.0 (ver `LICENSE-DOCS.md`). Esto no es asesoría legal.

## Contenido de terceros

Este repositorio no contiene el texto de artículos de terceros. Solo guarda metadatos, resúmenes con cita y enlaces. El modo lector extrae el texto a demanda y no lo almacena. Si eres responsable de una fuente y quieres que la retiremos, abre un issue.

## Desarrollo local

```bash
docker compose up -d db                      # Postgres con pgvector
cd backend && uv venv .venv && uv pip install -e ".[dev]"
make -C .. check                             # ruff, mypy, pytest, pip-audit, licencias
```

Las pruebas usan `DATABASE_URL` (por defecto `postgresql+psycopg://now:now@localhost:5432/now_test`).
