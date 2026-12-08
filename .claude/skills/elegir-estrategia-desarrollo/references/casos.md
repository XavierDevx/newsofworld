# Casos resueltos

Cada caso nuevo se agrega al final con el mismo formato. Releer antes de decidir otro.

---

## Caso 1: NOW (News of World) · 2026-12-08

**Contexto:** proyecto personal de portafolio, orientado a ingeniería de datos, APIs y backend, desarrollado con IA. Repositorio público con licencia no comercial. Un solo desarrollador. No es producto, pero se mantendrá en el tiempo y puede recibir aportes. Diseño en `docs/superpowers/specs/2026-12-07-now-design.md`.

**Señales generales:** valor entendido en lo conceptual (contexto de noticias) pero incierto en la pieza diferenciadora ("Cómo llegamos aquí"); varias partes de salida probabilística (agrupación, cadena de antecedentes, resúmenes, ranking); verificación hoy inexistente para esas partes; costo de error bajo en producto, pero **alto en lo legal** (texto de terceros, licencias de fuentes); ingesta con riesgo de concurrencia (dos procesos sobre la misma URL).

| Componente o tipo de tarea | Estrategia | Por qué | Precondición | Artefacto mínimo |
|---|---|---|---|---|
| Registro de fuentes y política de acceso | SDD spec-anchored | Datos curados, riesgo legal, otros lo editarán | Esquema validable del YAML | Esquema + validador en CI |
| Ingesta, normalización, deduplicación | SDD spec-anchored + TDD en funciones puras | Comportamiento claro y determinista; la idempotencia es requisito | Reglas de URL canónica y sindicación escritas | Spec corta + pruebas de canonicalización, dedupe **y concurrencia** |
| Esquema de BD y API | SDD spec-anchored; spec-as-source solo para tipos y stubs si el generador es maduro | Contrato público y de larga vida | Esquema versionado | Esquema SQL + contrato de API |
| Agrupación en historias | EDD | Salida probabilística, medible con ejemplos | Set de historias etiquetadas a mano | Set de evaluación + métrica y umbral |
| Cómo llegamos aquí (3 a 5 antecedentes) | EDD, **bloqueado por la precondición** | Pieza diferenciadora y la más incierta; relaciones causales inferidas por IA | No existe set de referencia: construirlo primero. Mientras, revisión humana de cada cadena y regla "sin sustento, menos nodos" | Set etiquetado + criterio de "cadena razonable" + métrica de cobertura sustentada |
| Resumen y contexto con citas (LLM) | EDD con comprobaciones automáticas | Salida probabilística con verificación parcialmente automatizable | Chequeo de que cada afirmación cita un artículo existente | Verificador de citas + tasa de "sin fuente" |
| Ranking: tendencia | SDD spec-first ligero | Fórmula determinista, documentable | Definición de fuente independiente | Fórmula documentada + pruebas |
| Ranking: personalización con ML | EDD con evaluación offline | Pocos datos; es una demostración | Registro de eventos y partición para evaluar | Panel de métricas y la limitación declarada |
| Analítica de consumo | SDD spec-first + TDD en agregaciones | Eventos bien definidos | Esquema de eventos | Esquema de eventos + pruebas de agregación |
| Interfaz | Exploratoria guiada por dirección de arte, luego SDD de tokens de diseño | Se juzga mirándola; la spec útil es el sistema de diseño | `DESIGN.md` antes de escribir componentes | `DESIGN.md` + tokens + puertas de accesibilidad y rendimiento |
| CI, auditoría y licencias | SDD spec-first | Lista de verificación convertible en puertas | Herramientas elegidas | Pipeline con las puertas |
| **Trabajo de fondo** (arreglos, funcionalidades chicas, refactors acotados) | **ODD orgánico, camino corto** | Rápido y barato para tareas acotadas | Criterio escrito de qué es "tarea grande" | Pruebas + decisión en el commit |
| **Tareas grandes** (nueva fase, cambios que cruzan módulos, contratos o datos) | **ODD camino largo / SDD**: documento único con la spec textual | No caben en una sesión y las decisiones deben persistir | Documento en `docs/tareas/` | Spec textual + pruebas |
| **Paso de riesgo** en todo cambio de ingesta, datos o política de fuentes | Revisión separada del autor del código | Un agente que juzga su propio riesgo no es suficiente | Revisor (humano o agente distinto) | Registro de hallazgos por cambio |

**Híbrido resultante:** columna vertebral de SDD ligero (contratos, datos, política legal), núcleo diferenciador con EDD, interfaz exploratoria con dirección de arte, y **ODD orgánico como modo de trabajo diario** con paso de riesgo obligatorio. TDD donde haya funciones puras.

**Qué podría estar mal en esta recomendación:**

- El riesgo mayor es "Cómo llegamos aquí": EDD supone verificación y hoy no existe. Si el set etiquetado no se construye, se vuelve vibe coding con otro nombre.
- El ODD orgánico deja la clasificación y el riesgo en manos del agente. Sin criterio escrito de "tarea grande" y sin revisión separada, esa es la fuente de los errores que nadie ve.
- La evidencia que respalda el ODD orgánico es una demostración de un caso, un modelo y un proyecto; sus cifras de tiempo y costo no son generalizables.
- Un proyecto solitario penaliza el exceso de especificación. Si las specs pesan más que el código, bajar a spec-first ligero en todo salvo contratos y política de fuentes.
- La personalización con ML sobre un solo usuario no demuestra mejora real; sirve como demostración técnica y así debe declararse.

**Primeros tres artefactos (antes de escribir código de producto):** contratos mínimos (esquema de BD, API y registro de fuentes), set de evaluación etiquetado a mano, y `DESIGN.md`.
