---
name: spec
description: Write the feature specification, the single source of truth for a change, as {{FEATURES_DIR}}/NNN-<slug>/spec.md with numbered user stories, acceptance criteria and NFRs, and no technical design. First step of spec-driven development. Use when starting a feature, or when asked to specify, write a spec, or define what to build.
---
# Spec (step 1 of spec-driven development)

Flow: **spec** → `plan` → `tasks` → `implement-task` (loop) → `spec-verify`.
The spec says **what** and **why**, never **how**. It is the source of truth: if behaviour changes later, the spec changes first.

## Steps
1. Create the folder: `skillforge new-feature "<feature title>" --source <issue URL>` (makes `{{FEATURES_DIR}}/NNN-<slug>/` with `feature.md`, `spec.md`, `plan.md`, `tasks.md`, and adds a row to `{{FEATURES_DIR}}/README.md`). If the CLI isn't available, copy `feature-template.md` and `spec-template.md` from this skill into `{{FEATURES_DIR}}/NNN-<slug>/` using the next free number, and add the catalog row by hand.
2. Read the source: ticket (via MCP if available), notes, or the user's description. Read `AGENTS.md` → *Engineering principles*.
3. Fill `spec.md`:
   - Goal and users, in plain language.
   - **User stories** `US-1`, `US-2`, … each with priority (P1 = must, P2 = should, P3 = could).
   - **Acceptance criteria** `AC-1.1`, `AC-1.2`, … under each story, in Gherkin. At least one negative or edge case per story.
   - **NFRs** `NFR-1`, … each with a number and unit (p95 < 300 ms, 99.9 %, 7-year retention).
   - **Out of scope**: what this feature will not do.
   - Anything unknown: write `[NEEDS CLARIFICATION: <question>]` inline. **Never guess.**
4. Self-check before handing over:
   - every AC is testable (an observable result), with no "fast", "user-friendly" or "robust" without a number
   - no class names, frameworks, tables or endpoints (those belong in `plan.md`)
   - IDs are unique and never reused, even if a story is deleted
5. Ask the user the `[NEEDS CLARIFICATION]` questions, all at once. Update the spec with the answers.

## Keep the feature page current
Fill `feature.md` (purpose, users, source links). Whenever the status changes (Proposed → Approved → In progress → Done), update it in `feature.md` **and** in the catalog row in `{{FEATURES_DIR}}/README.md`, and add a line to the catalog's change log.

## Gate
`spec.md` status may become **Approved** only when it has zero `[NEEDS CLARIFICATION]` markers and the user has approved it. Do not start `plan` before that.

## Changing an approved spec
Add or edit criteria with new IDs, mark removed ones `~~AC-2.3~~ (removed YYYY-MM-DD: reason)`, add a line to the Change log, then re-run `plan` for the affected parts.
