---
name: tasks
description: Break an approved plan into small, ordered, test-first tasks in {{FEATURES_DIR}}/NNN-<slug>/tasks.md, each linked to acceptance criteria, files and a done condition. Step 3 of spec-driven development. Use after a plan is approved, or when asked to break work into tasks.
---
# Tasks (step 3 of spec-driven development)

Input: Approved `spec.md` and `plan.md`.

## Rules for each task
- Format: `- [ ] T001 [P] <imperative title> (AC-1.1, AC-1.2)`. `[P]` means it can run in parallel with other `[P]` tasks in the same phase, because it touches different files.
- Small: one reviewable change, about 1–3 files and under half a day.
- Under each task, indented: **Files:** (from the plan's *Files to change*) and **Done when:** (an observable check, such as tests green or the endpoint returning 409).
- **Test first:** a test task for a criterion comes before the task that makes it pass.
- Every AC and NFR in the spec appears in at least one task. Every file in the plan appears in at least one task.

## Phases (in this order)
1. **Setup**: migrations, config, scaffolding
2. **Tests**: failing tests for each P1 acceptance criterion
3. **Core**: domain and service logic to make them pass
4. **Integration**: API, messaging, UI wiring, contract tests
5. **Polish**: NFR checks (performance, security), docs, cleanup

## Steps
1. Fill `tasks.md` from the template in this skill.
2. Self-check coverage: list any AC/NFR or plan file with no task, and fix it before handing over.
3. Ask the user to approve. Then use `implement-task`, one task at a time.
