# NOW: News of World

Lee primero `docs/superpowers/specs/2026-12-07-now-design.md`. Es el diseño aprobado.

## Estado

Diseño aprobado. **Tareas 1 a 9 del plan de la Fase 1 hechas (revisión de riesgo en docs/revisiones/fase1-riesgo.md, todos los hallazgos F1-F18 y N1-N5 corregidos, pendientes de verificación por un revisor distinto)** (rama `fase-1-nucleo`). Retoma desde la Tarea 10 leyendo `docs/HANDOFF.md` y `docs/revisiones/ledger-fase1.md`. Estrategia decidida en `.claude/skills/elegir-estrategia-desarrollo/references/casos.md`.

## Idea central

Una noticia es una colección de eventos anteriores. Cada historia muestra de 3 a 5 antecedentes reales y enlazados ("Cómo llegamos aquí"), con tope y "fin del camino". No hay scroll infinito.

## Invariantes (no negociables)

- El repo **no contiene texto de artículos de terceros**. Solo metadatos, resúmenes con cita y enlaces. El modo lector es a demanda y transitorio.
- Cada afirmación de contexto generada por IA enlaza a un artículo real. Sin sustento: "sin fuente", o menos nodos. Nunca inventar un antecedente.
- Los antecedentes se eligen entre candidatos recuperados; el LLM no puede añadir nada que no esté entre ellos.
- Sin puntaje único izquierda-derecha de las fuentes: perfil editorial descriptivo con procedencia.
- Una historia cuenta fuentes **independientes**: lo republicado de un mismo cable cuenta como una.
- Las keys de IA viven solo en el backend. Lo que el usuario lee nunca se envía a un LLM. El proveedor de IA (Gemini o DeepSeek) es intercambiable tras un adaptador.
- La ingesta es idempotente y se prueba también con concurrencia (dos procesos sobre la misma URL).
- Licencia del código: PolyForm Noncommercial 1.0.0. Documentación y registro de fuentes: CC BY-NC-SA 4.0.

## Modo de trabajo

- Tarea pequeña y acotada: directo, con pruebas; la decisión va en el commit.
- **Tarea grande** = toca el esquema de BD, la API pública, el registro de fuentes o la política legal, o más de un módulo. Para esas, primero un documento en `docs/tareas/` con la spec textual del usuario.
- Todo cambio en ingesta, datos o política de fuentes pasa por una revisión de riesgo hecha por alguien distinto de quien lo escribió.
- Para la interfaz: `DESIGN.md` antes de escribir componentes; skills de diseño en `docs/SETUP-SKILLS.md`.
- No armes planes ni propongas soluciones que no se hayan pedido: pregunta si hacen falta.
- **Antes de empezar una tarea nueva, corrige todos los hallazgos abiertos de las revisiones** (críticos, importantes y menores). No se dejan para después (instrucción de Javier, 2026-12-09). Lo que no se pueda cerrar del todo queda como límite aceptado, escrito en el informe y en el ledger.

## Modelos (economía de tokens)

Esquema habitual de Javier: Opus orquesta, Sonnet ejecuta, Haiku hace pruebas. **En NOW el modelo principal es Sonnet** (orquesta y ejecuta), porque es un proyecto de portafolio y no un producto, y se prioriza gastar pocos tokens. Haiku se mantiene para pruebas. Excepción: la **revisión final de toda la rama la hace Opus** (Javier lo pidió). Fuera de eso, no escales a Opus salvo que lo pida. Ejecución elegida: nativa (una sola sesión implementa todas las tareas del plan).

## Idioma

Documentación y conversación en español.
