# AGENTS.md — team rules for every AI agent (managed by skillforge)

> Shared by Claude Code, GitHub Copilot, Cursor and any AGENTS.md-aware tool.
> Put repo-specific facts in the "This repo" section; `skillforge update` keeps your edits
> (it writes `AGENTS.md.skillforge-new` beside an edited file instead of overwriting).

## This repo
- Purpose: <one line>
- Stack: <e.g. Java 21 + Spring Boot 3, Python 3.12 + FastAPI, PostgreSQL, Kafka>
- Build: `<./gradlew build | mvn -q verify | uv run pytest>`
- Run locally: `<command>`
- Key docs: `{{FEATURES_DIR}}/` (one folder per feature: feature.md, spec, plan, tasks, impact, arch-fit; catalog in `{{FEATURES_DIR}}/README.md`), `docs/architecture/` (repo-wide), `docs/adr/`

## Engineering principles
<!-- The project's "constitution": the plan skill checks every design against these. Edit to fit the repo; keep them testable. -->
1. **Spec first.** Features start as `{{FEATURES_DIR}}/NNN-<slug>/spec.md`; code never adds behaviour the spec doesn't describe.
2. **Test first.** Every acceptance criterion has an automated test that names its ID (e.g. `AC-1.2`).
3. **Backward-compatible contracts.** Public APIs, DB schemas, messages and config change by expand → migrate → contract; no breaking change without a versioned plan.
4. **Simple over clever.** Reuse existing modules and libraries before adding new ones; no new dependency without a reason in the plan.
5. **Secure by default.** Validate input, check authorisation on every entry point, no secrets in code or logs.
6. **Observable.** New flows log key events and expose health/metrics.

## How to work
1. Features use spec-driven development: `spec` → `plan` → `tasks` → `implement-task` → `spec-verify` (or the `orchestrator` agent). Small fixes may skip to implementation, but still plan first: restate the goal, list files to touch, call out risks. Wait for approval on changes that touch public APIs, schemas or security.
2. Small, reviewable steps. One concern per commit; Conventional Commits (`feat:`, `fix:`, `chore:`).
3. Write or update tests with every behaviour change. Run the build and tests before saying "done".
4. Never invent APIs, config keys or library versions — read the code or the docs (use the docs MCP server).
5. No secrets, tokens or customer data in code, logs, prompts or commit messages.
6. Prefer the team skills installed by Skillforge ({{SKILLS_DIRS}}) when a task matches them: spec-driven flow, architecture fit, impact analysis, stack skills, review, testing, deploy, reports. Team-specific skills are authored in `.skillforge/skills/`.

## Running skill scripts
Skills call helper scripts as `python3 <skills-dir>/<skill>/scripts/<script>.py`. If `python3` isn't available (common on Windows, where it can open the Microsoft Store), run the same script with `skillforge run <skill>/<script>.py <args>` (e.g. `skillforge run impact-analysis/changes.py --base origin/main`), or with `python` / `py -3`.

## Definition of done
- Builds clean, tests green, lint/format clean
- New behaviour covered by tests; no reduction in coverage
- Docs/ADR updated when design changes
- For specified features: `spec_verify.py` verdict PASS, and spec, plan and tasks match what was built
- PR description: what, why, how tested, risk/rollback
