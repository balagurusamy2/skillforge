---
name: plan
description: Turn an approved spec into a technical plan in {{FEATURES_DIR}}/NNN-<slug>/plan.md, covering approach, impact analysis of the existing code, files to change, data and API contracts, risks, a check against the engineering principles, and the test approach per acceptance criterion. Step 2 of spec-driven development. Use after a spec is approved, or when asked how to build a specified feature.
---
# Plan (step 2 of spec-driven development)

Input: an **Approved** `{{FEATURES_DIR}}/NNN-*/spec.md`. Refuse to plan if it still has `[NEEDS CLARIFICATION]` markers; list them instead.

## Steps
1. Run `skillforge gate check spec <feature-slug>` and `skillforge preflight --feature <feature-slug> --json` first (single-call stack, impact, and fitness summary). Read `spec.md`, `AGENTS.md`, and related ADRs in `docs/adr/`.
2. **Impact analysis & Architecture eval.** Use the `preflight` output; run deeper `impact-analysis` or `arch-advisor` only if `preflight` flags HIGH-risk dependents or infra/caching/scaling choices.
2b. **Architecture fit.** Run the `architecture-fit` skill: profile, answers file with evidence from the spec, `arch_fit.py` (pass `--plan` once *Files to change* is drafted). The level (L0 change in place → L3 new service/project) and the placement go in *Approach*. If it says PROVISIONAL, ask its questions before continuing. L2/L3 needs an ADR (`architecture-report`) and a new boundary rule in `.skillforge/architecture.json`.
3. Fill `plan.md` (template in this skill):
   - **Approach**: the design in a few paragraphs. If there is a real choice, give 2 options and pick one. Record significant choices as an ADR with the `architecture-report` skill.
   - **Files to change**: every file you expect to touch or create, one per line in backticks, each with the AC IDs it serves. `spec-verify` compares this list with the real diff later, so be complete.
   - **Contracts**: API (request/response, status codes), DB (tables, columns, migrations: expand, migrate, then contract), messages and config keys. Mark anything other teams consume.
   - **Impact summary**: HIGH/MEDIUM items from impact analysis and how each is handled.
   - **Principles check**: one row per principle in `AGENTS.md`: Pass, or a justified exception.
   - **Test approach**: one row per AC and NFR: test level (unit, integration, contract, E2E) and test class or file name.
   - **Risks and rollback.**
4. Do not write code in this step.

## Gate
The user approves `plan.md` (Status: Approved). Then run `tasks`.
