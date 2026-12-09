# Sources of the skill

Reviewed on 2026-12-08. Terms keep moving; re-read before treating any criterion as settled.

## Organic ODD (the user's reference)

- Joki Ruiz, "What is ODD (Organic Driven Development)" (in Spanish): ODD is the flow of gentle-ai, the agent ecosystem of Gentleman Programming, which replaced its earlier SDD (per the article, ODD became the default in v3.0.0 and SDD was removed in v4.0.0). The agent decides how much process each task needs: it reads the code, classifies the task (small: directly; large: a single document with the literal spec and persistent memory) and implements with tests; a risk-review layer (RDD) is separate. In a demonstration of a single feature, a single model and a single project, both methods passed the 12 hidden tests; ODD took about 1.4 minutes and cost an estimated US$0.38, SDD about 6.2 minutes and US$1.44. Both missed the same concurrency error. The author recommends the full SDD-style flow for changes that cross modules, contracts or data, changes that do not fit in one session and legacy projects, short ODD for fixes and small features, and a mandatory risk step in any case. It is a demonstration, not a study. https://jokiruiz.com/inteligencia-artificial/que-es-odd-organic-driven-development/

## SDD

- Martin Fowler / Birgitta Böckeler, "Understanding Spec-Driven-Development: Kiro, spec-kit, and Tessl": the definition of SDD is in flux; a spec is a structured, behavior-oriented artifact that guides the agent. https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html
- Deepak Babu Piskala, "Spec-Driven Development: From Code to Contract in the Age of AI Coding Assistants" (arXiv 2602.00180): three levels (spec-first, spec-anchored, spec-as-source), the "minimum rigor" criterion and cases where SDD adds little (disposable prototypes, short solo projects, exploration, simple CRUD). https://arxiv.org/html/2602.00180
- GitHub Spec Kit: open, agent-agnostic SDD kit. https://github.github.com/spec-kit/
- InfoWorld, "4 cutting-edge tools for spec-driven development" (2026-05): Kiro, Spec Kit, Tessl and Zenflow; the author doubts that any tool implements spec-as-source today. https://infoworld.com/article/4171332/four-cutting-edge-tools-for-spec-driven-development.html

## Outcome-driven / EDD (the other use of the ODD acronym)

- Maxim, "Instruction-Driven Development vs Outcome-Driven Development vs Vibe Coding": describe the result and what "good" is and let the agent choose the path; the human role shifts from reviewing code to designing verification; no longer reviewing code is dangerous today if verification is weak. https://o1maxim.substack.com/p/instruction-driven-development-vs
- Yuval Yeret (Scrum.org), "Spec-driven Development Isn't Waterfall - Unless You're Using It That Way": more spec does not guarantee results; a validation loop with real customers is needed; use "just enough guardrails" and lean more on iterative learning when uncertainty is high. https://www.scrum.org/resources/blog/spec-driven-development-isnt-waterfall-unless-youre-using-it-way

## On SkillsHub (reviewed, not installed)

- Intent-Oriented Development (`desarrollo-orientado-a-intenciones`): turns ambiguous requests into observable acceptance criteria.
- AI Evaluation Harness (`harness-de-evaluacion-ia`): evaluation-driven development (EDD) and pass@k metrics.
- MVP Orchestrator (`orquestador-de-mvp`): from an SDD document or PRD to an MVP with vertical slices and TDD.
- Agent Skills (`agent-skills`): 26 skills covering spec, plan, build, test, review and ship.

## Limitations

- I found no controlled studies comparing SDD, ODD, EDD and TDD with AI agents. The evidence consulted is guides, technical reports and a single-case demonstration.
- The organic-ODD demonstration describes the flow of a specific tool (gentle-ai); carrying it over to other tools is an inference.
