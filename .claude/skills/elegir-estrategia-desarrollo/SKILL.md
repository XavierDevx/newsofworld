---
name: elegir-estrategia-desarrollo
description: Decide qué estrategia de desarrollo con IA conviene (SDD, ODD orgánico, EDD, TDD, exploratoria o híbrida) para un proyecto, un componente o una tarea. Usar antes de planificar o implementar algo nuevo, cuando haya duda entre especificar primero o dejar que el agente decida el nivel de proceso, o ante preguntas como "qué estrategia uso", "SDD u ODD", "especifico o itero".
---

# Elegir estrategia de desarrollo (SDD · ODD orgánico · EDD · TDD · exploratoria)

Recomienda, **por componente y por tipo de tarea**, la estrategia de menor rigor que elimina la ambigüedad y que se puede verificar. Casi ningún proyecto es de una sola estrategia: lo normal es un híbrido.

## Reglas de comportamiento

- Entrega una **recomendación**, no un plan de implementación. Al final pregunta si el usuario quiere el plan.
- Si las señales se contradicen o faltan datos, dilo. No fuerces un veredicto.
- **La sigla ODD tiene dos usos.** Por defecto, en esta skill ODD significa *Organic Driven Development* (la referencia del usuario). El otro uso, "outcome-driven", se trata aquí como EDD / verificación primero. Si el usuario usa otra definición, fíjala antes de decidir.
- No presentes ningún método como superior en general. En las búsquedas no encontré comparaciones controladas; la evidencia es sobre todo guías y demostraciones de un solo caso. Ver `references/fuentes.md`.
- Antes de decidir un caso nuevo, relee `references/casos.md` para mantener coherencia. Al terminar, agrega el caso nuevo ahí.

## Definiciones de trabajo

- **SDD (spec-driven):** la especificación es la fuente de verdad y el código se deriva de ella. Siempre corre el mismo flujo (spec, plan, tareas, análisis). Tres niveles: *spec-first* (se escribe antes y luego puede quedar atrás), *spec-anchored* (vive con el código, con pruebas o contratos que fuerzan el cumplimiento) y *spec-as-source* (solo se edita la spec y el código se regenera; exige generadores maduros).
- **ODD orgánico (Organic Driven Development):** el **agente decide cuánto proceso necesita cada tarea**. Primero lee el código; solo pregunta decisiones de producto. Clasifica la tarea: si es pequeña, de riesgo acotado y fácil de revisar, la hace directo con pruebas y deja la decisión en el commit; si es grande, crea **un único documento** con la spec del usuario textual (y la guarda en memoria persistente para que sobreviva a sesiones largas). Luego implementa con pruebas. Una capa de revisión de riesgo (RDD) va aparte.
- **EDD / verificación primero (también llamado "outcome-driven"):** se definen el resultado observable, el set de evaluación y los umbrales antes de construir; el agente elige la implementación. Es la opción natural para componentes de salida no determinista (LLM, ML, ranking).
- **TDD:** microciclo rojo-verde-refactor para unidades pequeñas. Complementa a las demás.
- **Exploratoria / vibe:** iteración rápida sin spec, para aprender o desechar.

## Paso 1. Descomponer

Lista los componentes del proyecto (contratos y datos, ingestión, partes con LLM o ML, interfaz, infraestructura, auditoría) y distingue el **trabajo de fondo** (tareas pequeñas del día a día) de las **tareas grandes**. La estrategia se decide por componente y por tamaño de tarea.

## Paso 2. Puntuar señales (bajo / medio / alto, o sí / no)

1. **Incertidumbre de valor:** ¿se sabe qué hay que construir y si sirve?
2. **Claridad del comportamiento:** ¿se puede escribir como criterios observables?
3. **Verificabilidad automática:** ¿hay tests, evals o métricas?
4. **Determinismo:** ¿la misma entrada da siempre la misma salida?
5. **Costo de un error:** seguridad, datos, legal, dinero, reputación.
6. **Vida útil y mantenedores:** desechable, o largo plazo y con terceros.
7. **Costo de iterar:** ¿rehacer es barato, o hay contratos públicos y migraciones?
8. **Tamaño y alcance:** ¿cabe en una sesión? ¿toca varios módulos, contratos o datos? ¿es código heredado?
9. **Persistencia de decisiones:** ¿alguien necesitará el porqué más adelante o si la sesión se corta?
10. **Madurez de la verificación existente:** ¿ya existen el set de evaluación y la infraestructura de pruebas?

## Paso 3. Regla de decisión

| Perfil | Estrategia |
|---|---|
| Valor incierto y desechable, o exploración pura | **Exploratoria** (spike). Al terminar se descarta o se promueve a otra fila |
| Tarea pequeña y acotada (arreglo, función chica), riesgo acotado, cabe en una sesión | **ODD orgánico, camino corto:** directo con pruebas; la decisión queda en el commit |
| Tarea grande, varios módulos, contratos o datos, no cabe en una sesión, o código heredado | **SDD** (spec-anchored si es duradero) o el **camino largo de ODD** con documento único y spec textual |
| Comportamiento claro, determinista, con contratos, datos, seguridad o larga vida | **SDD spec-anchored**: spec corta más pruebas o contratos que la hagan cumplir |
| Comportamiento claro, corto plazo o de una sola vez | **SDD spec-first ligero** |
| Lógica pura y pequeña | **TDD** sin spec formal |
| Salida probabilística (LLM, ML, ranking) y la calidad **sí se puede medir** | **EDD**: resultado, set de evaluación y umbrales antes; el agente elige cómo |
| Salida probabilística y la calidad **aún no se puede medir** | **No avanzar con EDD todavía.** Primero construir la verificación (por ejemplo un set etiquetado a mano; eso es SDD de la evaluación). Mientras, revisión humana de cada salida |
| Producto con usuarios y valor incierto | **EDD con bucle de validación real**, con specs mínimas |
| Código derivable de un contrato formal (por ejemplo OpenAPI) | **spec-as-source**, solo si el generador es maduro |

Principios que mandan sobre la tabla:

- Usa el **mínimo rigor que elimina la ambigüedad**.
- **Sea cual sea el método, mantén un paso de riesgo obligatorio** hecho por alguien distinto de quien escribió el código (revisión separada o humano) y **reglas de la casa comprobables** (lint, pruebas). Un agente que juzga su propio riesgo falla en lo mismo que su código. En la demostración que sirve de referencia, ambos métodos pasaron todas las pruebas y fallaron en el mismo error de concurrencia, porque las pruebas enviaban las solicitudes de a una.
- **Pasar las pruebas no es lo mismo que estar bien.** Para ingesta y datos, incluye pruebas de concurrencia e idempotencia.
- El **ODD orgánico depende de que el agente clasifique bien.** Escribe el criterio de "tarea grande" en el proyecto (por ejemplo: toca esquema, API pública, política legal o más de un módulo) en vez de dejarlo a su juicio.
- **EDD no autoriza a dejar de leer el código** mientras la verificación sea débil.
- **SDD no autoriza a especificar todo.** Una spec que parece pseudocódigo, o que nadie actualiza, es burocracia. Es mal ajuste para prototipos desechables, proyectos solitarios y cortos, exploración y CRUD simple. Más especificación tiene retornos decrecientes y no resuelve la incertidumbre sobre lo que el usuario quiere.
- Si las decisiones solo viven en el commit, se pierden al cortarse una sesión. Para decisiones que importan, escribe un documento.

## Paso 4. Precondiciones y señales de alarma

Para cada recomendación indica qué debe existir antes de empezar:

- EDD: ¿existe el set de evaluación y el umbral de "suficiente"? Si no, esa es la primera tarea.
- SDD spec-anchored: ¿quién actualiza la spec cuando cambia el comportamiento y qué prueba detecta el desajuste?
- ODD orgánico: ¿hay criterio escrito de tamaño de tarea y un paso de riesgo independiente?
- Exploratoria: ¿qué decisión debe dejar tomada el spike y cuándo se termina?
- Alarma: el agente cumple la spec pero el resultado no sirve; la spec crece más que el código; las pruebas pasan pero nadie sabe si el resultado es bueno; "Riesgo: ninguno" escrito por quien hizo el cambio.

## Paso 5. Entregable

1. Tabla: **componente o tipo de tarea · estrategia · por qué (señales) · precondición · artefacto mínimo**.
2. Resumen de 2 o 3 líneas del híbrido resultante.
3. **Qué podría estar mal en esta recomendación** (1 a 3 puntos, sin suavizar).
4. Pregunta final: si quiere que arme el plan de implementación.

## Referencias

- `references/casos.md`: casos resueltos, empezando por NOW (News of World).
- `references/fuentes.md`: de dónde salen las definiciones y qué dice cada fuente.
