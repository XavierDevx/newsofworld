# Fuentes de la skill

Revisadas el 2026-12-08. Los términos siguen en movimiento; releer antes de dar por cerrado cualquier criterio.

## ODD orgánico (referencia del usuario)

- Joki Ruiz, "Qué es ODD (Organic Driven Development)": ODD es el flujo de gentle-ai, el ecosistema de agentes de Gentleman Programming, que reemplazó a su SDD anterior (según el artículo, ODD fue el predeterminado en v3.0.0 y SDD se eliminó en v4.0.0). El agente decide cuánto proceso necesita cada tarea: lee el código, clasifica la tarea (pequeña: directo; grande: un documento único con la spec textual y memoria persistente) e implementa con pruebas; una capa de revisión de riesgo (RDD) va aparte. En una demostración de una sola funcionalidad, un solo modelo y un solo proyecto, ambos métodos pasaron las 12 pruebas ocultas; ODD tardó unos 1,4 minutos y costó unos US$0,38 estimados, SDD unos 6,2 minutos y US$1,44. Ambos pasaron por alto el mismo error de concurrencia. El autor recomienda el flujo tipo SDD completo para cambios que cruzan módulos, contratos o datos, cambios que no caben en una sesión y proyectos heredados, ODD corto para arreglos y funciones pequeñas, y un paso de riesgo obligatorio en cualquier caso. Es una demostración, no un estudio. https://jokiruiz.com/inteligencia-artificial/que-es-odd-organic-driven-development/

## SDD

- Martin Fowler / Birgitta Böckeler, "Understanding Spec-Driven-Development: Kiro, spec-kit, and Tessl": la definición de SDD está en flujo; una spec es un artefacto estructurado y orientado a comportamiento que guía al agente. https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html
- Deepak Babu Piskala, "Spec-Driven Development: From Code to Contract in the Age of AI Coding Assistants" (arXiv 2602.00180): tres niveles (spec-first, spec-anchored, spec-as-source), criterio de "mínimo rigor" y casos donde SDD aporta poco (prototipos desechables, proyectos solitarios y cortos, exploración, CRUD simple). https://arxiv.org/html/2602.00180
- GitHub Spec Kit: kit abierto de SDD agnóstico del agente. https://github.github.com/spec-kit/
- InfoWorld, "4 cutting-edge tools for spec-driven development" (2026-05): Kiro, Spec Kit, Tessl y Zenflow; el autor duda de que alguna herramienta implemente hoy spec-as-source. https://infoworld.com/article/4171332/four-cutting-edge-tools-for-spec-driven-development.html

## Outcome-driven / EDD (otro uso de la sigla ODD)

- Maxim, "Instruction-Driven Development vs Outcome-Driven Development vs Vibe Coding": describir el resultado y qué es "bueno" y dejar que el agente elija el camino; el rol humano pasa de revisar código a diseñar verificación; dejar de revisar código hoy es peligroso si la verificación es débil. https://o1maxim.substack.com/p/instruction-driven-development-vs
- Yuval Yeret (Scrum.org), "Spec-driven Development Isn't Waterfall - Unless You're Using It That Way": más spec no garantiza resultados; hace falta un bucle de validación con clientes reales; usar "justo las barandas necesarias" y apoyarse más en aprendizaje iterativo cuando la incertidumbre es alta. https://www.scrum.org/resources/blog/spec-driven-development-isnt-waterfall-unless-youre-using-it-way

## En SkillsHub (revisadas, no instaladas)

- Desarrollo Orientado a Intenciones (`desarrollo-orientado-a-intenciones`): convierte peticiones ambiguas en criterios de aceptación observables.
- Harness de Evaluación IA (`harness-de-evaluacion-ia`): desarrollo dirigido por evaluaciones (EDD) y métricas pass@k.
- Orquestador de MVP (`orquestador-de-mvp`): de un documento SDD o PRD a un MVP con rebanadas verticales y TDD.
- Agent Skills (`agent-skills`): 26 skills que cubren spec, plan, build, test, review y ship.

## Limitaciones

- No encontré estudios controlados que comparen SDD, ODD, EDD y TDD con agentes de IA. La evidencia consultada son guías, informes técnicos y una demostración de un solo caso.
- La demostración del ODD orgánico describe el flujo de una herramienta concreta (gentle-ai); trasladarlo a otras herramientas es una inferencia.
