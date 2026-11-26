---
name: codebase-analysis
description: Analyse an existing or legacy codebase and write a report covering module map, dependencies, data flow, hotspots, tech debt and modernisation options. Use when onboarding to a repo, estimating a change, or planning a migration.
---
# Codebase analysis

## Steps
1. Inventory: languages, build files (`pom.xml`, `build.gradle`, `pyproject.toml`), frameworks and versions, CI config, deployment files.
2. Module map: top-level packages/modules and what each owns. Draw a Mermaid dependency graph between modules.
3. Entry points: REST controllers, schedulers, consumers, CLIs. List them in a table (type, path, file).
4. Data: entities/tables, external integrations (queues, APIs, files).
5. Hotspots: run `git log --format= --name-only | sort | uniq -c | sort -rn | head -20` for churn; combine with file size to find risky areas.
6. Tech debt: outdated or EOL dependencies, missing tests, duplicated logic, TODO/FIXME counts, security smells.
7. Recommendations ranked by impact vs effort.

## Output
`docs/analysis/codebase-<date>.md`. Cite file paths for every finding. Keep the summary to half a page; details below.
