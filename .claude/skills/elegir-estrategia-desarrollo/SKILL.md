---
name: elegir-estrategia-desarrollo
description: Decide which AI development strategy fits (SDD, organic ODD, EDD, TDD, exploratory or hybrid) for a project, a component or a task. Use before planning or implementing something new, when in doubt between specifying first or letting the agent decide the level of process, or for questions such as "which strategy do I use", "SDD or ODD", "do I specify or iterate".
---

# Choosing a development strategy (SDD · organic ODD · EDD · TDD · exploratory)

(The skill's folder name is kept in Spanish for compatibility; the content is in English.)

Recommends, **per component and per type of task**, the lowest-rigor strategy that removes ambiguity and can be verified. Almost no project uses a single strategy: a hybrid is the norm.

## Behavior rules

- Deliver a **recommendation**, not an implementation plan. At the end, ask whether the user wants the plan.
- If signals contradict each other or data is missing, say so. Do not force a verdict.
- **The acronym ODD has two uses.** By default, in this skill ODD means *Organic Driven Development* (the user's reference). The other use, "outcome-driven", is treated here as EDD / verification first. If the user uses another definition, fix it before deciding.
- Do not present any method as generally superior. In the searches I found no controlled comparisons; the evidence is mostly guides and single-case demonstrations. See `references/fuentes.md`.
- Before deciding a new case, re-read `references/casos.md` to stay consistent. When done, add the new case there.

## Working definitions

- **SDD (spec-driven):** the specification is the source of truth and the code is derived from it. The same flow always runs (spec, plan, tasks, analysis). Three levels: *spec-first* (written before, and may later fall behind), *spec-anchored* (lives with the code, with tests or contracts that enforce compliance) and *spec-as-source* (only the spec is edited and the code is regenerated; requires mature generators).
- **Organic ODD (Organic Driven Development):** the **agent decides how much process each task needs**. It reads the code first; it only asks about product decisions. It classifies the task: if it is small, of bounded risk and easy to review, it does it directly with tests and leaves the decision in the commit; if it is large, it creates **a single document** with the user's literal spec (and saves it to persistent memory so it survives long sessions). Then it implements with tests. A risk-review layer (RDD) is separate.
- **EDD / verification first (also called "outcome-driven"):** the observable result, the evaluation set and the thresholds are defined before building; the agent chooses the implementation. It is the natural option for components with non-deterministic output (LLM, ML, ranking).
- **TDD:** red-green-refactor micro-cycle for small units. It complements the others.
- **Exploratory / vibe:** fast iteration without a spec, to learn or discard.

## Step 1. Decompose

List the project's components (contracts and data, ingestion, LLM or ML parts, interface, infrastructure, audit) and distinguish **background work** (small day-to-day tasks) from **large tasks**. The strategy is decided per component and per task size.

## Step 2. Score the signals (low / medium / high, or yes / no)

1. **Value uncertainty:** is it known what to build and whether it is useful?
2. **Behavior clarity:** can it be written as observable criteria?
3. **Automatic verifiability:** are there tests, evals or metrics?
4. **Determinism:** does the same input always give the same output?
5. **Cost of an error:** security, data, legal, money, reputation.
6. **Lifetime and maintainers:** disposable, or long-term and with third parties.
7. **Cost of iterating:** is redoing cheap, or are there public contracts and migrations?
8. **Size and scope:** does it fit in one session? Does it touch several modules, contracts or data? Is it legacy code?
9. **Persistence of decisions:** will someone need the why later, or if the session is cut?
10. **Maturity of existing verification:** do the evaluation set and test infrastructure already exist?

## Step 3. Decision rule

| Profile | Strategy |
|---|---|
| Uncertain, disposable value, or pure exploration | **Exploratory** (spike). When done it is discarded or promoted to another row |
| Small, bounded task (fix, small function), bounded risk, fits in one session | **Organic ODD, short path:** straight in with tests; the decision stays in the commit |
| Large task, several modules, contracts or data, does not fit in one session, or legacy code | **SDD** (spec-anchored if durable) or the **long path of ODD** with a single document and literal spec |
| Clear, deterministic behavior, with contracts, data, security or long life | **Spec-anchored SDD**: short spec plus tests or contracts that enforce it |
| Clear behavior, short-term or one-off | **Light spec-first SDD** |
| Small, pure logic | **TDD** without a formal spec |
| Probabilistic output (LLM, ML, ranking) and quality **can** be measured | **EDD**: result, evaluation set and thresholds first; the agent chooses how |
| Probabilistic output and quality **cannot yet** be measured | **Do not proceed with EDD yet.** First build the verification (for example a hand-labelled set; that is SDD of the evaluation). Meanwhile, human review of each output |
| Product with users and uncertain value | **EDD with a real validation loop**, with minimal specs |
| Code derivable from a formal contract (for example OpenAPI) | **Spec-as-source**, only if the generator is mature |

Principles that override the table:

- Use the **minimum rigor that removes ambiguity**.
- **Whatever the method, keep a mandatory risk step** done by someone other than whoever wrote the code (separate review or a human) and **checkable house rules** (lint, tests). An agent judging its own risk fails at the same thing its code fails at. In the reference demonstration, both methods passed all tests and failed on the same concurrency error, because the tests sent requests one at a time.
- **Passing tests is not the same as being right.** For ingestion and data, include concurrency and idempotency tests.
- **Organic ODD depends on the agent classifying correctly.** Write the criterion for "large task" into the project (for example: touches the schema, the public API, legal policy or more than one module) instead of leaving it to its judgment.
- **EDD does not authorize you to stop reading the code** while verification is weak.
- **SDD does not authorize specifying everything.** A spec that looks like pseudocode, or that nobody updates, is bureaucracy. It is a poor fit for disposable prototypes, short solo projects, exploration and simple CRUD. More specification has diminishing returns and does not resolve uncertainty about what the user wants.
- If decisions live only in the commit, they are lost when a session is cut. For decisions that matter, write a document.

## Step 4. Preconditions and warning signs

For each recommendation state what must exist before starting:

- EDD: do the evaluation set and the threshold for "good enough" exist? If not, that is the first task.
- Spec-anchored SDD: who updates the spec when behavior changes and which test detects the mismatch?
- Organic ODD: is there a written criterion for task size and an independent risk step?
- Exploratory: what decision must the spike leave made and when does it end?
- Warning: the agent meets the spec but the result is useless; the spec grows faster than the code; tests pass but nobody knows whether the result is good; "Risk: none" written by whoever made the change.

## Step 5. Deliverable

1. Table: **component or task type · strategy · why (signals) · precondition · minimum artifact**.
2. A 2 or 3 line summary of the resulting hybrid.
3. **What could be wrong in this recommendation** (1 to 3 points, unsoftened).
4. Final question: whether the user wants the implementation plan.

## References

- `references/casos.md`: solved cases, starting with NOW (News of World).
- `references/fuentes.md`: where the definitions come from and what each source says.
