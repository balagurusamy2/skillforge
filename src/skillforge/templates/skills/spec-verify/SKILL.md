---
name: spec-verify
description: Check that a feature matches its spec. Builds a traceability matrix (acceptance criterion to tasks to tests) and checks for open clarifications, unfinished tasks, and changed files that are missing from the plan or planned files that were never touched. Final step of spec-driven development, and useful before a PR. Use when asked to verify, check completeness, or confirm a feature is done.
---
# Spec verify (step 5 of spec-driven development)

## Run
```
python3 .claude/skills/spec-verify/scripts/spec_verify.py {{FEATURES_DIR}}/NNN-<slug> --base origin/main
```
(`--base` is the branch the feature started from. Leave it out to check only uncommitted work. Add `--strict` to exit non-zero on any gap, e.g. in a pre-push hook.)

It reports:
- **Gates**: spec and plan status, open `[NEEDS CLARIFICATION]` markers
- **Traceability matrix**: every AC/NFR → tasks (done/open) → tests that mention the ID → status `OK`, `NO TASK`, `TASK OPEN` or `NO TEST`
- **Tasks** still unchecked
- **Scope**: changed files not in the plan (*unplanned*) and planned files never touched (*not done?*)

## Then
1. For each gap, either fix it (add the test, finish the task, update the plan) or record an accepted exception in `plan.md`.
2. Run `python3 <skills>/architecture-fit/scripts/fitness.py check --base <base> --strict`: no new architecture violations.
3. Run the `impact-analysis` skill in **branch mode** (`changes.py --base <base>`) and compare its HIGH/MEDIUM items with the plan's *Impact summary*. Anything new goes into the PR description.
4. When the matrix is all `OK`: set `tasks.md` Status to Done, fill *Validation* in `feature.md` (verdict, test and coverage numbers, fitness result), set the feature to **Done** in `feature.md` and in the `{{FEATURES_DIR}}/README.md` catalog (plus a change-log line), and write the PR description: spec link, ACs delivered, tests, impact summary, risks and rollback.

Tests are found by ID mentions (`AC-1.2`, `AC_1_2`, `ac1_2`) in test files, so name tests as `implement-task` describes. A test that mentions an ID only shows that a test exists, not that it is good. `code-review` still applies.
