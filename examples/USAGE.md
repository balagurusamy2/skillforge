# Skillforge Developer Usage Guide (GitHub Copilot, Claude Code & OpenCode)

Quick copy-paste prompts and CLI commands for daily Agile development with **Skillforge**.

---

## 1. One-Time Repo Setup

```bash
# Standard setup: installs skills into .github/skills/, creates docs/sdlc, docs/architecture, docs/adr, .github/features
skillforge init

# Opt-in to MCP servers only when needed (avoids token bloat)
skillforge init --mcp github,atlassian

# If using Claude Code (reads .claude/skills/) or both tools:
skillforge init --tools claude,copilot --skills-location auto
```

### Tool-Specific Skill Paths
| AI Tool | Reads Rules From | Reads Skills From | How to Invoke |
| :--- | :--- | :--- | :--- |
| **GitHub Copilot** (VS Code / CLI) | `AGENTS.md`, `.github/copilot-instructions.md` | `.github/skills/` (or `.claude/skills/`) | `@orchestrator`, `@architect`, `@reviewer`, or `/spec`, `/plan`, `/arch-advisor`, `/sdlc-report` |
| **Claude Code** | `CLAUDE.md` → `AGENTS.md` | `.claude/skills/` | `/spec`, `/plan`, `/implement-task`, `/arch-advisor`, `/sdlc-report`, or ask to use the `orchestrator` subagent |
| **OpenCode** | `AGENTS.md` | `.github/skills/` or `.claude/skills/` | Reference skill directly in prompt: *"Follow `.github/skills/arch-advisor/SKILL.md`..."* |

---

## 2. Daily Agile Workflows (Copy-Paste Prompts)

### Scenario A: New Application (Greenfield)
> **Prompt:**
> ```text
> I am starting a new application. Ask me a concise set of intake questions all at once:
> 1. Business goal & target users
> 2. Tech stack (backend, frontend, DB, cache/queue) & deployment target (e.g., Cloud Run, K8s)
> 3. Key functional requirements, NFRs (latency, scale, auth/compliance), and initial test strategy
>
> Record my answers in `AGENTS.md` (This repo) and `.github/features/001-initial-mvp/` (`feature.md`, `spec.md`, `plan.md`, `tasks.md`).
> Run `arch-advisor` for the deployment environment, implement test-first, update `.github/features/README.md` + `docs/sdlc/` changelog, and once the codebase exceeds ~20 source files, run `skillforge graphify setup && skillforge graphify build` and inform me.
> ```

### Scenario B: New Module (Existing Repo — L2 Architecture Fit)
> **Prompt:**
> ```text
> I need to add a new module (e.g., Billing / Notifications) to this existing repo.
> 1. Run `skillforge preflight --json` and `architecture-fit` to confirm L2 (new module) vs L1/L3 and check module boundaries.
> 2. Create `.github/features/NNN-<module-slug>/` with functional requirements, NFRs, and test cases.
> 3. After my approval, implement test-first, update `.github/features/README.md` changelog, and run `sdlc-report` (incremental mode) to update `docs/sdlc/`.
> ```

### Scenario C: Enhancement (Sprint Story, 1–3 Story Points — Lane 2)
> **GitHub Copilot / Claude Code / OpenCode:**
> ```text
> Use Agile Lane 2 (Enhancement) for: Add pagination (`page`, `size`) to GET /api/v1/orders.
> 1. Create a compact `.github/features/002-orders-pagination/feature.md` with ACs, NFRs, and files to touch, then stop for my approval.
> 2. After approval, implement test-first, run `spec-verify`, update `.github/features/README.md` changelog, and run `sdlc-report` in incremental mode to update `docs/sdlc/02-lld.md` and `05-developer-guide.md`.
> ```

### Scenario D: Bugfix / Hotfix (Fastest, ~5k tokens — Lane 1)
> **GitHub Copilot / Claude Code / OpenCode:**
> ```text
> Use Agile Lane 1 (Bugfix) for issue #412: NullPointerException / 500 error when order items list is empty.
> 1. Write a failing reproduction test first.
> 2. Implement the minimal fix.
> 3. Run `skillforge preflight --base origin/main --json` and the test suite (quiet mode).
> 4. Give me a 3-line PR summary (root cause, fix, test evidence).
> ```

### Scenario E: Major Feature / Epic (5+ Story Points — Lane 3)
Start a **fresh chat session per phase** to save 60%+ tokens:
1. **Session 1 (Spec):**
   ```text
   Run the `spec` skill for "Reject duplicate orders within 5 minutes" (source: JIRA-1042).
   ```
2. **Session 2 (Plan + Arch Eval):**
   ```text
   Run the `plan` skill for `.github/features/001-reject-duplicate-orders/spec.md`.
   Also run `arch-advisor` to evaluate local cache vs Redis for our Cloud Run deployment.
   ```
3. **Session 3 (Tasks & Build):**
   ```text
   Run `tasks` for `.github/features/001-reject-duplicate-orders/plan.md`, then implement tasks one by one with `implement-task`.
   ```
4. **Session 4 (Verify + Incremental SDLC Docs):**
   ```text
   Run `spec-verify` and then `sdlc-report` (incremental mode) for feature `001-reject-duplicate-orders`.
   ```

---

## 3. Impact Assessment (Zero Flags Needed)

> **Just type any of these in Copilot, Claude Code, or OpenCode:**
> ```text
> # Interactive (AI checks your current branch & asks 3 quick questions once):
> Do an impact assessment.
>
> # For a specific feature folder:
> Do an impact assessment for feature 001-reject-duplicate-orders.
>
> # For a custom Markdown / requirements file:
> Do an impact assessment for docs/requirements/billing-v2.md.
>
> # For a Jira / GitHub ticket against a specific base branch:
> Do an impact assessment for JIRA-1042 against origin/develop.
>
> # For your current branch diff before opening a PR:
> Do an impact assessment for my current branch before I open a PR.
> ```
> The AI automatically checks your current Git branch, confirms any missing details once, runs `skillforge preflight --json`, auto-chains `arch-advisor` / `architecture-fit` only if needed, and delivers the risk-rated assessment + solution.

---

## 4. Architecture Evaluation (`arch-advisor`)

> **Example Prompt (Cloud Run + Caching):**
> ```text
> Use `arch-advisor` to evaluate caching for our order-lookup service deployed on Google Cloud Run (scales 0 to 20 instances) with Cloud SQL PostgreSQL.
> Compare simple in-memory cache vs Redis (Memorystore) against consistency, cold starts, cost, and industry standards. Output a scored table and recommendation.
> ```

---

## 4. Incremental SDLC Report Generation (`sdlc-report`)

> **First-Time Baseline:**
> ```text
> Run `sdlc-report` in full baseline mode to generate HLD, LLD, Schema Design, Sequence Diagrams, and Developer Guide under `docs/sdlc/`. Ground every diagram and table in actual source files.
> ```

> **After Any Feature / PR (Incremental — Low Token Cost):**
> ```text
> Run `sdlc-report` in incremental mode for my current branch diff (`skillforge run impact-analysis/changes.py --base origin/main`). Update only the affected files in `docs/sdlc/` and append a row to the Incremental Change Log in `docs/sdlc/05-developer-guide.md`.
> ```

---

## 5. Token-Saving Checklist
- **Opt-in MCP only:** Keep `--mcp none` unless you actively need Jira/GitHub/Playwright in that session.
- **Fresh chat per SDD phase:** Never carry `spec` brainstorming history into `implement-task`.
- **Use `skillforge preflight` & `gate check`:** Run `skillforge preflight --feature <slug> --json` (1 call instead of 5 turns) and `skillforge gate check <spec|plan|verify> <slug>` (CI-ready deterministic exit code).
- **Use `skillforge run`:** Let Python scripts compute diffs, blast radius, and AC traceability instead of asking the LLM to read 30 files.
- **Quiet tests:** Always run `pytest -q --tb=short`, `mvn -q`, or `./gradlew test --console=plain`.
