---
name: architecture-report
description: Produce an architecture design or analysis report with C4 diagrams in Mermaid, options with trade-offs, and an ADR. Use when designing a component, choosing a technology, or documenting how an existing system works.
---
# Architecture report

## Steps
1. Gather context: requirements doc (if any), existing `docs/architecture/`, `docs/adr/`, and the code's module and dependency structure.
2. State drivers: functional scope, NFRs with numbers, constraints (cloud, budget, team skills, compliance).
3. Draw C4 diagrams in Mermaid: **Context** (system + external actors/systems) and **Container** (apps, DBs, queues). Add a **sequence diagram** for the one or two critical flows.
4. Propose 2–3 options. For each: how it works, pros, cons, cost, risk, effort. Compare them in one table scored against the drivers.
5. Recommend one option and say what would change the decision.
6. Write an ADR (`adr-template.md`): Context, Decision, Consequences, Alternatives.

## Output
- `docs/architecture/<topic>.md` — the report
- `docs/adr/NNNN-<decision-slug>.md` — next free number
Use the `viz-report` skill for any extra charts.

## Quality bar
Every claim about the current system cites a file path. Every number has a unit. No option is a straw man.
