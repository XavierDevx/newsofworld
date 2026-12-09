# Solved cases

Each new case is added at the end in the same format. Re-read before deciding another.

---

## Case 1: NOW (News of World) · 2026-12-08

**Context:** personal portfolio project aimed at data engineering, APIs and backend, developed with AI. Public repository with a noncommercial license. A single developer. Not a product, but it will be maintained over time and may receive contributions. Design in `docs/superpowers/specs/2026-12-07-now-design.md`.

**General signals:** value understood conceptually (news context) but uncertain in the differentiating piece ("How we got here"); several parts with probabilistic output (clustering, antecedent chain, summaries, ranking); verification currently nonexistent for those parts; low cost of error in product but **high in legal matters** (third-party text, source licenses); ingestion with concurrency risk (two processes on the same URL).

| Component or task type | Strategy | Why | Precondition | Minimum artifact |
|---|---|---|---|---|
| Source registry and access policy | Spec-anchored SDD | Curated data, legal risk, others will edit it | Validatable YAML schema | Schema + validator in CI |
| Ingestion, normalization, deduplication | Spec-anchored SDD + TDD on pure functions | Clear, deterministic behavior; idempotency is a requirement | Canonical URL and syndication rules written down | Short spec + canonicalization, dedupe **and concurrency** tests |
| DB schema and API | Spec-anchored SDD; spec-as-source only for types and stubs if the generator is mature | Public, long-lived contract | Versioned schema | SQL schema + API contract |
| Clustering into stories | EDD | Probabilistic output, measurable with examples | Hand-labelled story set | Evaluation set + metric and threshold |
| How we got here (3 to 5 antecedents) | EDD, **blocked by the precondition** | Differentiating and most uncertain piece; causal relations inferred by AI | No reference set exists: build it first. Meanwhile, human review of every chain and the rule "without support, fewer nodes" | Labelled set + criterion for "reasonable chain" + supported-coverage metric |
| Summary and context with citations (LLM) | EDD with automatic checks | Probabilistic output with partially automatable verification | Check that every claim cites an existing article | Citation verifier + "no source" rate |
| Ranking: trend | Light spec-first SDD | Deterministic, documentable formula | Definition of independent source | Documented formula + tests |
| Ranking: ML personalization | EDD with offline evaluation | Little data; it is a demonstration | Event log and a split for evaluation | Metrics panel and the declared limitation |
| Consumption analytics | Spec-first SDD + TDD on aggregations | Well-defined events | Event schema | Event schema + aggregation tests |
| Interface | Exploratory guided by art direction, then SDD of design tokens | Judged by looking at it; the useful spec is the design system | `DESIGN.md` before writing components | `DESIGN.md` + tokens + accessibility and performance gates |
| CI, audit and licenses | Spec-first SDD | Checklist convertible into gates | Tools chosen | Pipeline with the gates |
| **Background work** (fixes, small features, bounded refactors) | **Organic ODD, short path** | Fast and cheap for bounded tasks | Written criterion of what a "large task" is | Tests + decision in the commit |
| **Large tasks** (new phase, changes crossing modules, contracts or data) | **ODD long path / SDD**: single document with the literal spec | They do not fit in one session and decisions must persist | Document in `docs/tareas/` | Literal spec + tests |
| **Risk step** on every change to ingestion, data or source policy | Review separate from the code's author | An agent judging its own risk is not enough | Reviewer (human or a different agent) | Findings log per change |

**Resulting hybrid:** a light-SDD backbone (contracts, data, legal policy), the differentiating core with EDD, an exploratory interface with art direction, and **organic ODD as the daily working mode** with a mandatory risk step. TDD wherever there are pure functions.

**What could be wrong in this recommendation:**

- The biggest risk is "How we got here": EDD assumes verification and today it does not exist. If the labelled set is not built, it becomes vibe coding under another name.
- Organic ODD leaves classification and risk in the agent's hands. Without a written criterion for "large task" and without a separate review, that is the source of the errors nobody sees.
- The evidence behind organic ODD is a demonstration of one case, one model and one project; its time and cost figures are not generalizable.
- A solo project penalizes over-specification. If the specs weigh more than the code, drop to light spec-first everywhere except contracts and source policy.
- ML personalization on a single user does not show real improvement; it works as a technical demonstration and must be declared as such.

**First three artifacts (before writing product code):** minimal contracts (DB schema, API and source registry), a hand-labelled evaluation set, and `DESIGN.md`.
