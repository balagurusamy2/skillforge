---
name: implement-task
description: Implement the next task from {{FEATURES_DIR}}/NNN-<slug>/tasks.md test-first, staying inside the approved plan, then tick it off. Step 4 of spec-driven development, repeated until all tasks are done. Use when asked to implement, continue or do the next task of a specified feature.
---
# Implement task (step 4 of spec-driven development, repeat per task)

Input: Approved `spec.md`, `plan.md` and `tasks.md`. Work **one task at a time** (or one group of `[P]` tasks in the same phase).

## Steps
1. **Pick** the first unchecked task in phase order. Read its ACs in `spec.md`, its rows in `plan.md`, and its Files.
2. **Test first.** For a test task, write the test and make sure it fails for the right reason. Put the AC ID in the test so `spec-verify` can trace it:
   - Java: `@DisplayName("AC-1.2 rejects duplicate order")` or a method name like `ac1_2_rejectsDuplicateOrder`
   - Python: `def test_ac1_2_rejects_duplicate_order():`
   - TS/JS: `it('AC-1.2 rejects duplicate order', ...)`
3. **Implement** the smallest change that makes the task's tests pass. Follow the language rules (`.claude/rules/` or `.github/instructions/`).
4. **Verify:** run the full build and test suite (commands in `AGENTS.md`). Never tick a task with failing tests.
5. **Stay inside the plan:** run `python3 .claude/skills/impact-analysis/scripts/changes.py --base <base-branch>`.
   - A file you changed that isn't in the plan's *Files to change* → stop. Either revert it, or add it to `plan.md` with a reason and tell the user.
   - New HIGH-risk dependents that weren't in the plan's *Impact summary* → stop and tell the user before continuing.
6. **Stay inside the spec:** if the code needs behaviour the spec doesn't describe, don't invent it. Stop, propose a spec change (new AC ID), and continue only after the user agrees.
7. **Tick** the task `- [x]`, add a Progress log row (task, short commit message, note), and suggest a commit such as `feat(NNN): T003 reject duplicate orders [AC-1.2]`.
8. Report in 3 lines: what was done, test result, next task. Wait for "continue" unless the user asked you to run all tasks.

When every task is ticked, run `spec-verify`.
