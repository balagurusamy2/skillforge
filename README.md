# skillforge

One package that installs your team's AI setup into any repo, for **Claude Code** and **GitHub Copilot** (VS Code, Visual Studio, CLI, cloud agent).

## Install on Windows (PowerShell)
```powershell
# Option A: clone, then run the script (installs uv if missing, puts skillforge on PATH, checks python3)
git clone https://github.com/balagurusamy2/skillforge; cd skillforge
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1

# Option B: no clone, straight from GitHub (pin a tag with -Ref)
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/balagurusamy2/skillforge/main/scripts/install.ps1))) -Repo balagurusamy2/skillforge -Ref v0.3.0

# Option C: plain uv
uv tool install git+https://github.com/balagurusamy2/skillforge@v0.5.0

# Set up a project (new or existing)
.\scripts\init-project.ps1 -Path C:\work\my-app -Create -GitInit -Profiles java -Commit
.\scripts\init-project.ps1 -Path C:\work\legacy-app -Fitness       # existing code: + architecture rules and baseline

# Keep many projects current
.\scripts\update-projects.ps1 -Root C:\work -Upgrade
.\scripts\uninstall.ps1
```
`init-project` works even before the CLI is installed: it falls back to running Skillforge from the clone with your Python 3.10+ (offline, no build).
macOS / Linux / WSL / Git Bash: `scripts/install.sh` and `scripts/init-project.sh` take the same options (`--repo`, `--ref`, `--path`, `--git-init`, `--fitness`, …).

**`python3` on Windows:** skills call `python3`, which on Windows may open the Microsoft Store. Either turn off the *App execution aliases* for python/python3 and install Python, or run skill scripts with `skillforge run <skill>/<script>.py` (uses Skillforge's own Python). `AGENTS.md` tells the agents about this fallback.

## Install / update
```bash
# install once per machine (from your org's Git repo)
uv tool install git+https://github.com/balagurusamy2/skillforge

# in a project: detects java / python / angular and installs the matching stack skills
skillforge init                                   # = --tools claude,copilot --profiles auto
git add -A && git commit -m "chore: add skillforge setup"

# later: pull the new version, then re-sync each repo
uv tool upgrade skillforge
skillforge update            # keeps locally edited files, writes *.skillforge-new beside them
skillforge status            # edited / missing files, unapproved or changed vendored skills
skillforge list              # core, stack, team and vendored skills; agents; profiles
skillforge new-feature "Reject duplicate orders" --source <issue URL>   # .github/features/001-reject-duplicate-orders/
skillforge migrate-layout --dry-run   # older repos: move specs/ + docs/impact + fit-* into feature folders
skillforge preflight --feature 001-reject-duplicate-orders --json   # 1-call stack + diff + fitness summary
skillforge gate check spec 001-reject-duplicate-orders              # deterministic CI-ready gate check (spec|plan|verify)
skillforge run <skill>/<script>.py [args]                           # run any skill script without python3 (for impact analysis, just ask AI: "Do an impact assessment")
skillforge graphify setup    # install Graphify (uv), connect it to Copilot/Claude, add refresh hooks
skillforge graphify build [--clean]   # code graph, local, no model;  `/graphify . --update` in chat adds feature docs
skillforge graphify status   # installed? hooks? graph and feature docs fresh?
# setup also writes .graphifyignore (skills/agents/tool config out, feature docs in) and keeps
# the graph rules in AGENTS.md → 'Code graph', so Copilot and Claude both know when to query it
```

Options for `init`: `--tools claude|copilot|claude,copilot`, `--profiles auto|none|java,python,angular`,
`--skills-location github|claude|auto` (default `github` → `.github/skills`), `--mcp none|all|github,atlassian,...` (default `none`, opt-in), `--features-dir .github/features` (default), `--graphify` (also run `graphify setup`).

Developer quick-start & copy-paste prompts for GitHub Copilot, Claude Code, and OpenCode: see `examples/USAGE.md` and `examples/developer-guide.html`.

## Where files go
| Path | Used by | Purpose |
| --- | --- | --- |
| `AGENTS.md` (root) | both (+ Cursor, Codex…) | Shared always-on rules and engineering principles |
| `CLAUDE.md` (root) | Claude | Imports `@AGENTS.md` + Claude specifics |
| `.github/copilot-instructions.md` | Copilot | Points to `AGENTS.md` + Copilot specifics |
| `.github/instructions/*.instructions.md` / `.claude/rules/*.md` | Copilot / Claude | Language rules by file glob |
| `.github/skills/*/SKILL.md` | Copilot | All skills |
| `.claude/skills/*/SKILL.md` | Claude | Same skills (Claude Code reads only this folder) |
| `.github/agents/*.agent.md` / `.claude/agents/*.md` | Copilot / Claude | orchestrator, architect, reviewer |
| `.vscode/mcp.json` / `.mcp.json` | Copilot / Claude | MCP servers (GitHub, Context7, Playwright, Atlassian) |
| `.claude/settings.json` | Claude | Deny rules + post-edit format hook |
| `.github/features/NNN-slug/` | both (+ people) | **One folder per feature**: `feature.md` (status, sources, conventions — start here), `spec.md`, `plan.md`, `tasks.md`, `impact.md`, `arch-fit.md`. Catalog + change log in `.github/features/README.md`. Owned by the team, never overwritten by `update` |
| `docs/architecture/`, `docs/adr/` | both | Repo-wide only: architecture profile, reports, ADRs |
| `.skillforge/` | Skillforge | `config.json`, `lock.json`, `skills/` (team + vendored skills), `architecture.json` (fitness rules) |

With both tools, every skill is written to `.github/skills` **and** `.claude/skills` (identical copies kept in sync by the lock file). VS Code then lists each skill twice on its Skills page. If that bothers you, use `--skills-location claude`: Copilot also reads `.claude/skills`, so one copy serves both.

## Skills
| Group | Skills |
| --- | --- |
| Spec-driven flow | `spec`, `plan`, `tasks`, `implement-task`, `spec-verify` |
| Architecture | `architecture-fit` (L0–L3 placement + fitness functions), `arch-advisor` (env-aware cloud/cache/DB/queue standards), `architecture-report` (C4 + ADR), `codebase-analysis` |
| Change safety | `impact-analysis` (Graphify + per-language tracers, local/branch diff, hooks) |
| Quality and delivery | `sdlc-report` (incremental HLD, LLD, Schema, Sequences, Dev Guide in `docs/sdlc/`), `test-strategy`, `code-review`, `security-review`, `deploy-checklist`, `implement-feature`, `requirements-analysis`, `viz-report` |
| Stack: java | `spring-boot`, `spring-data-jpa`, `java-testing` |
| Stack: python | `fastapi`, `sqlalchemy` (+ Django ORM notes), `python-testing` |
| Stack: angular | `angular` |

## Spec-driven development
| Step | Skill (`/name`) | Output | Gate |
| --- | --- | --- | --- |
| 1 | `spec` | `.github/features/NNN-slug/spec.md` (+ `feature.md`, catalog row): `US-n`, `AC-n.m` (Gherkin), `NFR-n` | no `[NEEDS CLARIFICATION]`, Approved |
| 2 | `plan` (runs `impact-analysis` + `architecture-fit`) | `plan.md`: fit level + placement, files to change, contracts, impact, principles, tests | Approved, no new fitness violations |
| 3 | `tasks` | `tasks.md`: `T001 [P] … (AC-1.1)` in phases, test first | every AC and planned file covered |
| 4 | `implement-task` (repeat) | code + tests named with AC IDs | tests green, no unplanned files |
| 5 | `spec-verify` | AC → task → test matrix, scope check, fitness check | verdict PASS |

Each feature keeps everything in one folder, so one link (or the issue's branch) gives an agent the whole context. The file names inside match GitHub Spec Kit; only the parent folder differs (`.github/features/` instead of `specs/`, or pick another with `--features-dir`). The scripts still accept an old `specs/NNN-…` path, and `skillforge migrate-layout` moves an existing repo over (it also fixes a `.github/Features` folder whose case differs — Windows ignores case, GitHub doesn't).

**Graphify and feature docs.** The Graphify commit hook re-parses code only; Markdown needs Graphify's semantic pass, which uses a model, so it is never run from a hook. Set it up with `skillforge graphify setup` (or `init --graphify`); update docs by hand (`/graphify . --update`) or let the agent decide: `detect_stack.py` reports when feature docs changed after the graph was built, and `changes.py` already lists which features' plan/tasks name the changed files — with no model call.

## How to run & get reports (in AI chat)
You do **not** need to run individual Python scripts by hand—the skills run them automatically under the hood:

| Goal | Just ask Copilot / Claude Code / OpenCode | Output |
| :--- | :--- | :--- |
| **Impact assessment** | *"Do an impact assessment"* | Confirms branch & source (Git diff / `.md` / Jira / chat), runs `preflight`, outputs risk-rated blast radius |
| **Architecture fit & cloud eval** | *"Check architecture fit and evaluate cloud/caching options for this requirement"* | L0–L3 placement (`architecture-fit`) + env-aware standards (`arch-advisor`, e.g., Cloud Run local vs Redis cache) |
| **Incremental SDLC reports** | *"Generate/update SDLC reports"* | Living `docs/sdlc/` (`01-hld.md`, `02-lld.md`, `03-schema-design.md`, `04-sequences.md`, `05-developer-guide.md`) |
| **New app (greenfield)** | *"Bootstrap a new application"* | Intake questions → `AGENTS.md`, `.github/features/001-initial-mvp/`, `arch-advisor`, `docs/sdlc/` |

For CI/CD or 1-command checks, use `skillforge preflight --base origin/main --json` and `skillforge gate check <spec|plan|verify> <feature>`. See `examples/USAGE.md` and `examples/developer-guide.html` for copy-paste prompts.

## Team and external skills
```bash
skillforge new-skill acme-order-rules "Order validation rules for Acme. Use when changing order code."   # edit in .skillforge/skills/
skillforge add github/awesome-copilot --skill java-springboot         # vendor from GitHub, pinned to a commit
skillforge add https://github.com/o/r/tree/main/skills/x --ref v1.2   # or a tree URL / git URL / local path
skillforge approve <name>      # after reviewing a skill that contains scripts or network/shell calls
skillforge remove <name>
```
Vendored skills are copied into `.skillforge/skills/<name>/` with `SOURCE.json` (source, commit, file hashes). Skills with scripts or `curl`/`subprocess`/URLs are **not installed until approved**. `status` flags vendored skills that changed since approval. If your org allows it, `npx skills add …` (skills.sh) or `gh skill install …` also work, but they install unpinned and unreviewed.

## Authoring Skillforge itself
Everything lives in `src/skillforge/templates/` in one neutral format; `cli.py` renders it per tool.
- Core skill: `templates/skills/<name>/SKILL.md` (+ scripts). Stack skill: `templates/stack/<profile>/<name>/SKILL.md`.
- Agent: `templates/agents/<name>.md` (`name`, `description`, optional `claude_tools`, `copilot_tools`).
- Profile rules: `templates/rules/<profile>.md` with `applyTo:` globs (comma-separated).
- MCP server: `templates/mcp/servers.json` (secrets via env vars only).

## Tests
Run in Git Bash or WSL (needs `git` and `python3`):
```bash
bash tests/impact_scenarios.sh      # changes.py: signature / body / removed / new / field-only
bash tests/sdd_scenario.sh          # spec -> plan -> tasks -> verify (GAPS then PASS)
bash tests/arch_fit_scenarios.sh    # L0..L3 decisions, provisional questions, plan metrics
bash tests/graphify_scenario.sh     # graphify setup/build/hooks/status with fake uv + graphify
bash tests/migrate_scenario.sh      # old specs/ + docs -> .github/features/, links rewritten, case clash
```

Release: bump `version` in `pyproject.toml` and `src/skillforge/__init__.py`, tag `vX.Y.Z`, push.
Teams can pin: `uv tool install git+https://github.com/<org>/skillforge@v0.5.0`.
