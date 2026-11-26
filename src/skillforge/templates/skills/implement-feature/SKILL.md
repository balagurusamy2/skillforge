---
name: implement-feature
description: Implement a feature or fix end to end with plan, tests first, code, and verification, following the repo's Java or Python rules. Use when asked to build, add, change or fix behaviour in code.
---
# Implement a feature

## Steps
1. **Understand.** Read the requirements doc or ticket. Find the code that will change and the tests that cover it.
2. **Plan.** Write a short plan in chat: files to touch, new types/endpoints, DB migrations, risks. Wait for approval if it changes a public API, schema, or security behaviour.
3. **Test first.** Add failing tests for each acceptance criterion (unit first; integration with Testcontainers where IO matters).
4. **Implement** in small steps. Follow `.claude/rules/` (Claude) or `.github/instructions/` (Copilot) for the language.
5. **Verify.** Run the build and the full test suite; fix lint/format. Paste the command and the result summary.
6. **Document.** Update README/API docs/ADR if behaviour or design changed.
7. **Hand off.** Draft the commit message (Conventional Commits) and PR description: what, why, how tested, risk/rollback.

## Commands
- Java (Gradle): `./gradlew spotlessApply test`
- Java (Maven): `mvn -q spotless:apply verify`
- Python: `uv run ruff format && uv run ruff check --fix && uv run pytest -q`
