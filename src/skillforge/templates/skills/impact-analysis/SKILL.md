---
name: impact-analysis
description: Analyse the impact or blast radius of a planned change in a large or legacy codebase before coding. Detects the tech stack, uses the Graphify knowledge graph for structure, then the language's own tools for exact callers and dependents, and writes a risk-rated report. Use when asked what a change will affect, what could break, or for impact or dependency analysis of an enhancement.
---
# Impact analysis

Two passes: **Graphify** for a fast, language-independent map, then **precise per-language tracing** with tools already on the machine. Never report an impact you did not trace to a file.

Scripts live in this skill's `scripts/` folder; run them via `skillforge run impact-analysis/<script>.py` (or `skillforge preflight --base <base> --json` for a 1-call summary).

## Quick Intake (Ask Once Before Analysing)
When the user asks for an impact assessment without giving all details:
1. Run `git branch --show-current` and `git status -s` to detect the active branch and pending changes.
2. Ask **one short numbered set of questions** (all at once) and wait for answers before scanning:
   - **1. Branch / Base:** You are on `<current-branch>` (base: `origin/main`). Confirm this branch, or name another?
   - **2. Requirement source:** What are we assessing? (a) Current Git diff, (b) Local Markdown/spec file path, (c) Jira/GitHub issue ID or pasted text, or (d) Short description here?
   - **3. Extras (optional):** Also run `arch-advisor` (cloud/cache/DB standards) or incremental `sdlc-report`? *(Default: only if infra/schema/boundary changes are detected.)*
3. Once answered, run `skillforge preflight --base <base> --json` (and `changes.py` / tracers as needed), auto-chain `arch-advisor` or `architecture-fit` **only** if relevant, and deliver the risk-rated assessment + recommended solution.

## Pick the mode first
| The developer… | Mode | Start with |
| --- | --- | --- |
| has a requirement, no code yet | **Planned change** | Steps 0–6 below |
| already edited files (uncommitted) | **Local changes** | `changes.py` |
| has a feature branch (commits + maybe uncommitted) | **Branch changes** | `changes.py --base origin/main` (or `origin/qa`) |

### Local / branch changes
```
python3 <skill>/scripts/changes.py                      # uncommitted work vs HEAD
python3 <skill>/scripts/changes.py --base origin/main   # whole branch since it left main
```
It reads the working tree (no commit, no graph rebuild needed) and for each changed file:
- classifies changed methods: **signature** / **removed** (callers break → HIGH), **body** (callers get new behaviour → MEDIUM), **new** (nothing depends on it yet → LOW)
- splits direct dependents into those that **call** a changed method and those that only reference the class (LOW), and follows only the callers further — so a one-method edit in a large class doesn't flag every importer
- falls back to class-level tracing when no method change is found (fields, constants, annotations)
- lists files that still reference **deleted or renamed** files (they will break)
- maps Angular template edits to their component; lists SQL/config/other files for Step 4
Then do Steps 4–6 for the HIGH and MEDIUM items. Run `git fetch` first so `origin/main` is current.
Limits to state in the report: method matching is by name (overloads with the same name are merged; calls through reflection, DI by name or method references stored in variables are not seen).

## Branches: one graph, not one per branch
- The Graphify graph is for orientation and finding seeds; the tracers read files directly. A graph a few commits behind on a feature branch is acceptable — `changes.py` covers the exact branch diff.
- Developers who often switch between main / qa / feature should use **git worktrees** (`git worktree add ../app-qa qa`): each folder keeps its own graph, build output and IDE index with no rebuilds on switching.
- **Decide by measuring once:** `time` a full Graphify build of the repo.
  - under ~1 min → keep `refresh_hooks.py` defaults (rebuild on commit, pull, rebase and branch switch)
  - over ~1 min → `refresh_hooks.py --no-checkout` (no rebuild on branch switch) and worktrees for long-lived branches
  - over ~10 min → rebuild only on `main` (e.g. nightly or after pulling main) and rely on `changes.py` for branch work

## Step 0 — Make sure the graph is fresh
- If Graphify isn't installed, suggest `skillforge graphify setup` (installs it, connects it to Copilot/Claude, adds the refresh hooks).
- If `graphify-out/` is missing, build it: `skillforge graphify build` (code only, no model) or `/graphify .` in chat. Keep `graphify-out/` in `.gitignore` — it is a local cache, rebuilt per checkout.
- `detect_stack.py` (Step 1) reports the graph and compiled Java classes as **stale** if they are older than the last commit, pull, rebase, branch switch or local edit. Rebuild before tracing; never analyse a stale graph.
- To keep it fresh automatically: `skillforge graphify hooks` (= `graphify hook install` + `python3 <skill>/scripts/refresh_hooks.py`: rebuild after commit, `git pull`, rebase and branch switch). `git fetch` alone changes no files and needs nothing.
- The tracers (`depgraph.py`, `cochange.py`) keep no index; they always read the current checkout. Only rebuild Java classes before using jdeps.
- **Feature docs are not indexed automatically.** The commit hook re-parses code only (no LLM); Markdown in `{{FEATURES_DIR}}/` needs Graphify's semantic pass, which uses a model. That is a **manual choice** — the developer's, or yours when the question needs it:
  - Update the docs part of the graph (`/graphify . --update`, which re-extracts only changed files) when `detect_stack.py` says *Feature docs: changed since the graph was built* **and** the question is about requirements (e.g. "which features does this touch?", "where is AC-2.1 implemented?"). Ask the user first if they haven't asked for it.
  - Skip it for pure code questions — `changes.py` already lists the features whose `tasks.md`/`plan.md` name the changed files, without any model call.
  - If the graph report shows no feature-doc nodes after an update, Graphify may be skipping the dot folder: run `/graphify {{FEATURES_DIR}} --update` once and say so in the report.
- Read `graphify-out/GRAPH_REPORT.md` first: central (god) nodes and communities tell you which areas are risky.

## Step 1 — Detect the stack
```
python3 <skill>/scripts/detect_stack.py .
```
It prints languages, frameworks, build tools, which tracing tools are installed, and Graphify freshness. Then open **only** the matching reference(s):
- Java / Kotlin / Spring → `references/java.md`
- Python (Django, Flask, FastAPI) → `references/python.md`
- JavaScript / TypeScript / Angular / React / Node → `references/javascript.md`
- Always → `references/non-code-links.md` (SQL, config, routes, messages)

## Step 2 — Find the seeds
Turn the change request into concrete starting points: classes, functions, endpoints, tables, config keys.
- Search the graph by concept: `/graphify explain "<concept>"`, `/graphify path "<A>" "<B>"`.
- Confirm with `rg -n "<name>"`. List each seed with its file path.

## Step 3 — Trace dependents (precise)
For each seed, run the language's tracer from the reference file, e.g.
```
python3 <skill>/scripts/depgraph.py java   --root . --target com.acme.parts.PartService --depth 4
python3 <skill>/scripts/depgraph.py python --root . --target app.billing.tax --depth 4
python3 <skill>/scripts/depgraph.py js     --root . --target src/app/core/auth.service.ts --depth 4
```
Output is grouped by distance (1 = direct dependents). Cross-check depth-1 results against the graph; investigate any disagreement.

## Step 4 — Trace links the compiler can't see
Follow `references/non-code-links.md`: SQL/stored procedures, ORM mappings, config keys, REST routes and their consumers, message topics, scheduled jobs, reflection/DI by name, templates.

## Step 5 — History and tests
```
python3 <skill>/scripts/cochange.py --target <path-substring> --months 24
```
Files that often change together with the seed are hidden coupling — include them. Then list tests that cover the affected files (name match, imports, coverage report if present) and flag affected code with **no** tests.

## Step 6 — Report
Write the report with `report-template.md` to `{{FEATURES_DIR}}/NNN-<slug>/impact.md` when the change belongs to a feature folder, otherwise to `docs/impact/<change-slug>.md`:
- Summary: risk level (High / Medium / Low) and why, in 3 lines
- Seeds, then affected items by distance, each with file path and how it was found (graph / tracer / grep / history)
- Mermaid diagram of seeds → depth-1 → depth-2 (cap at ~25 nodes)
- External contracts touched (APIs, DB, messages, config) — these need other teams
- Tests to run, tests to add
- Open questions and anything you could not trace (reflection, dynamic dispatch)
