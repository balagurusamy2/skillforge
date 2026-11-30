<div align="center">

<img src="assets/skillforge-logo.svg" alt="Skillforge Logo" width="96" height="96" />

# Skillforge

**Enterprise AI Engineering Setup for GitHub Copilot, Claude Code & OpenCode**

[![Version](https://img.shields.io/badge/version-0.5.0-0ea5e9?style=for-the-badge)](https://github.com/balagurusamy2/skillforge)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776ab?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/dependencies-zero%20(stdlib)-10b981?style=for-the-badge)](#)
[![License: MIT](https://img.shields.io/badge/license-MIT-f59e0b?style=for-the-badge)](LICENSE)

*One zero-dependency CLI that installs standardized AI skills, Agile 3-lane workflows, environment-aware architecture evaluation, deterministic `preflight` & `gate check` chaining, and incremental SDLC docs into any repository.*

[⚡ Quick Start](#-quick-start) • [🚦 Agile Lanes](#-agile-3-lane-workflow) • [💬 Chat-First Usage](#-just-ask-in-chat-zero-flags-needed) • [🛡️ Security](#-always-on-security--privacy-guardrails) • [📚 Developer Cheatsheet](examples/USAGE.md)

</div>

---

## ✨ Why Skillforge?

| Capability | What It Solves |
| :--- | :--- |
| 🚀 **Zero-Dependency CLI** | Pure Python 3.10+ stdlib — installs cleanly behind strict corporate proxies and air-gapped networks. |
| 💰 **50–70% Lower Token Cost** | `skillforge preflight --json` runs stack, diff, blast-radius, and fitness checks in **1 local call** instead of 5 LLM turns. Opt-in `--mcp` eliminates always-on MCP schema bloat. |
| 🚦 **Agile 3-Lane Delivery** | Right-sized workflows for **Bugfixes**, **Enhancements (1–3 pts)**, and **Major Features (5+ pts)** — no heavy ceremony for a 2-line fix. |
| 🏗️ **Env-Aware Architecture Eval** | `arch-advisor` challenges designs against your **real runtime & tools** (e.g., Cloud Run statelessness → local cache vs. Redis/Memorystore, DB pooling, queues). |
| 📄 **Incremental SDLC Reports** | `sdlc-report` generates and incrementally maintains living **HLD, LLD, Schema Design, Sequence Diagrams, and Developer Guide** under `docs/sdlc/`. |
| 🛡️ **Always-On Security & PII Guardrails** | Automatically redacts real PII into dummy data by default (with explicit authorized-env override), blocks SQL/command/prompt injection, and enforces `approve` on vendored skills. |

---

## ⚡ Quick Start

### 1. Install Once Per Machine
```bash
# Recommended (macOS / Linux / Windows with uv)
uv tool install git+https://github.com/balagurusamy2/skillforge@v0.5.0
```

<details>
<summary>🪟 Windows PowerShell &amp; Offline Install Options</summary>

```powershell
# Option A: Clone and run installer (installs uv if missing, configures PATH)
git clone https://github.com/balagurusamy2/skillforge; cd skillforge
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1

# Option B: Set up a project directly (works offline, no build required)
.\scripts\init-project.ps1 -Path C:\work\my-app -Create -GitInit -Profiles java -Commit
.\scripts\update-projects.ps1 -Root C:\work -Upgrade
```
*(macOS / Linux / WSL: `scripts/install.sh` and `scripts/init-project.sh` support the same flags.)*
</details>

### 2. Initialize Any Repository
```bash
# Auto-detects java / python / angular, installs skills to .github/skills/, creates standard docs/sdlc & .github/features
skillforge init

# Opt-in to MCP servers only when needed (keeps token usage low)
skillforge init --mcp github,atlassian

# Optional: add Graphify local code knowledge graph
skillforge init --graphify
```

> **Init Options:** `--tools copilot|claude|claude,copilot` • `--profiles auto|none|java,python,angular` • `--skills-location github|claude|auto` *(default: `github`)* • `--mcp none|all|github,atlassian,context7,playwright` *(default: `none`)* • `--features-dir .github/features`

---

## 💬 Just Ask in Chat (Zero Flags Needed)

You do **not** need to memorize Python scripts or CLI flags — the skills run them automatically under the hood in **GitHub Copilot**, **Claude Code**, and **OpenCode**:

| Goal | What to Type in Chat | What Skillforge Does Automatically |
| :--- | :--- | :--- |
| 🔍 **Impact Assessment** | *"Do an impact assessment"* or *"Do an impact assessment for feature 001-orders"* | Checks current Git branch, asks 3 quick questions once (branch, source: Git diff / `.md` / Jira / chat), runs `preflight`, challenges architecture & blast radius |
| 🏗️ **Architecture & Cloud Eval** | *"Check architecture fit and evaluate cloud/caching options"* | Runs L0–L3 placement (`architecture-fit`) + env-aware standards (`arch-advisor`: Cloud Run, Redis vs local cache, DB pooling, queues) |
| 📄 **Incremental SDLC Docs** | *"Generate/update SDLC reports"* | Creates/updates only affected sections in `docs/sdlc/` (`01-hld`, `02-lld`, `03-schema-design`, `04-sequences`, `05-developer-guide`) |
| 🌱 **New Application** | *"Bootstrap a new application"* | Runs greenfield intake once → populates `AGENTS.md`, `.github/features/001-initial-mvp/`, `arch-advisor`, and `docs/sdlc/` |

👉 **Full copy-paste prompt cookbook:** [examples/USAGE.md](examples/USAGE.md) & interactive offline [examples/developer-guide.html](examples/developer-guide.html)

---

## 🚦 Agile 3-Lane Workflow

```mermaid
flowchart LR
    T["Ticket or Idea"] --> S{"Sizing and Risk"}
    S -->|"Bugfix or Hotfix"| L1["Lane 1: Bugfix - repro test, fix, preflight, review"]
    S -->|"Enhancement 1-3 pts"| L2["Lane 2: Enhancement - feature.md, preflight, implement, verify, sdlc-report"]
    S -->|"Epic 5+ pts"| L3["Lane 3: Major Feature - spec, plan, arch-advisor, tasks, implement, verify, review"]
```

| CLI Command | Purpose |
| :--- | :--- |
| `skillforge preflight --feature <slug> --json` | 1-call stack, Git diff, blast-radius, fitness, and Graphify growth check (`> 25` files) |
| `skillforge gate check <spec\|plan\|verify> <slug>` | Deterministic CI-ready phase gate (`0` = PASS, `1` = FAIL) |
| `skillforge new-feature "<title>" --source <URL>` | Scaffolds `.github/features/NNN-slug/` and updates the feature catalog |
| `skillforge update` / `skillforge status` | Safely re-syncs templates (writes `*.skillforge-new` beside local edits) |
| `skillforge graphify setup\|build\|status` | Installs & refreshes the local code knowledge graph (no LLM cost for code) |

---

## 📁 Standardized Repository Layout

| Path | Purpose |
| :--- | :--- |
| `AGENTS.md` | Shared always-on rules, engineering principles, and security guardrails (Copilot, Claude, OpenCode, Cursor) |
| `.github/skills/*/SKILL.md` | Standardized skills folder (core + detected stack + approved team skills) |
| `.github/agents/` / `.claude/agents/` | `orchestrator`, `architect`, and `reviewer` agents |
| `.github/features/NNN-slug/` | Single folder per feature: `feature.md`, `spec.md`, `plan.md`, `tasks.md`, `impact.md`, `arch-fit.md` + `README.md` catalog |
| `docs/sdlc/` | Living incremental SDLC docs: `01-hld.md`, `02-lld.md`, `03-schema-design.md`, `04-sequences.md`, `05-developer-guide.md` |
| `docs/architecture/` & `docs/adr/` | Repo-wide architecture evaluations, profiles, and ADRs |
| `.skillforge/` | `config.json`, `lock.json`, `skills/` (team/vendored skills), `architecture.json` (fitness rules) |

---

## 🧩 Built-In Skills Catalog

| Category | Skills |
| :--- | :--- |
| **Spec-Driven & Agile** | `bootstrap-app`, `spec`, `plan`, `tasks`, `implement-task`, `spec-verify`, `implement-feature` |
| **Architecture & Cloud** | `arch-advisor` *(env-aware cloud/cache/DB/queue standards)*, `architecture-fit` *(L0–L3 + fitness)*, `architecture-report` *(C4 + ADR)*, `codebase-analysis` |
| **Change Safety & SDLC** | `impact-analysis` *(interactive intake + Graphify + tracers)*, `sdlc-report` *(incremental HLD/LLD/Schema/Seq/Dev Guide)* |
| **Quality & Delivery** | `code-review`, `security-review`, `test-strategy`, `deploy-checklist` |
| **Stack Profiles** | **Java:** `spring-boot`, `spring-data-jpa`, `java-testing` • **Python:** `fastapi`, `sqlalchemy`, `python-testing` • **Frontend:** `angular` |

---

## 🛡️ Always-On Security & Privacy Guardrails

* **PII & Real-Data Redaction (Default On):** Any real PII or production data pasted into prompts is automatically substituted with realistic dummy data (`user@example.com`, `CUST-0001`) before writing specs, tests, or docs. *Optional override:* Explicitly state *"authorized env — do not redact"* in secure environments (secrets/credentials are still never committed).
* **Injection & OWASP Defense:** Parameterized queries only, strict input validation, AuthN/AuthZ on every entry point, and prompt-injection defense against untrusted external text.
* **Vendored Skill Governance:** `skillforge add <repo>` pins by commit + file hashes (`SOURCE.json`) and blocks any skill with scripts/shell/URLs until reviewed via `skillforge approve <name>`.

---

## 🛠️ Team Skills & Contributing

```bash
# Author a team-specific skill in .skillforge/skills/
skillforge new-skill acme-order-rules "Order validation rules for Acme. Use when changing order code."

# Vendor & pin an external skill (requires review + approve if it contains scripts)
skillforge add github/awesome-copilot --skill java-springboot
skillforge approve java-springboot
```

<details>
<summary>🧪 Running Skillforge's Own Tests</summary>

```bash
bash tests/impact_scenarios.sh      # changes.py: signature / body / removed / new
bash tests/sdd_scenario.sh          # spec -> plan -> tasks -> verify
bash tests/arch_fit_scenarios.sh    # L0..L3 decisions & fitness checks
bash tests/graphify_scenario.sh     # graphify setup / build / hooks / status
bash tests/migrate_scenario.sh      # legacy layout migration
```
</details>

---

<div align="center">
<sub>Built with ❤️ for high-velocity enterprise engineering teams • MIT License</sub>
</div>
