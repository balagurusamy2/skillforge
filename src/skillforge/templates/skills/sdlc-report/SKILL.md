---
name: sdlc-report
description: Generate and incrementally maintain SDLC documentation in docs/sdlc/: HLD, LLD, Schema Design, Sequence Diagrams, and Developer Guide. Use when asked for SDLC reports, HLD/LLD, schema docs, or developer guides for a repo or after a feature/enhancement.
---
# Incremental SDLC Report Generator

Maintain living, **incremental** SDLC documentation under `docs/sdlc/` so every new feature, enhancement, or bugfix updates the existing baseline instead of regenerating everything from scratch (saves tokens and preserves history).

## Standard Output Layout
### 1. Living Markdown SDLC Docs (`docs/sdlc/`)
| File | Contents |
| :--- | :--- |
| `docs/sdlc/01-hld.md` | **High-Level Design**: System context & container diagrams (Mermaid C4), deployment topology (e.g. Cloud Run/K8s), caching/queueing/auth architecture, NFRs, and key ADRs. |
| `docs/sdlc/02-lld.md` | **Low-Level Design**: Module/package breakdown, key classes/services, REST/event API contracts, validation & error-handling matrix, retry/idempotency rules. |
| `docs/sdlc/03-schema-design.md` | **Schema Design**: Mermaid `erDiagram`, tables/collections, primary/foreign keys, indexes, constraints, and migration strategy (expand → migrate → contract). |
| `docs/sdlc/04-sequences.md` | **Sequence Diagrams**: Mermaid `sequenceDiagram` for critical user/system flows (happy path + failure/timeout/compensation path). |
| `docs/sdlc/05-developer-guide.md` | **Developer Guide**: Prerequisites, local setup, env vars (no secrets), build/test/lint commands, debugging tips, and **Incremental Change Log** per feature/PR. |
| `docs/sdlc/06-deployment-runbook.md` | **Deployment & Runbook**: Build/release steps (Docker, CI/CD, Cloud Run/K8s/VM), required env vars & secrets (names only), health/readiness probes, rollback procedure, SLOs/alerts, and common incident troubleshooting. |

### 2. Deployable Static Developer & API Portal (`docs/<app-name>/`) — *generated automatically*
| File | Contents |
| :--- | :--- |
| `docs/<app-name>/openapi.yaml` | **OpenAPI 3.1 / Swagger spec** generated from actual controllers/routers & schemas (methods, paths, auth, request/response models, error codes, examples). |
| `docs/<app-name>/api.html` | **Google API-style static API reference** (clean 3-column layout: left sidebar nav, center endpoint/schema docs, right copyable `curl`/JSON examples) — pure static HTML/CSS/JS, zero backend required. |
| `docs/<app-name>/index.html` | **Deployable Static Portal Home** linking HLD, LLD, Schema, Sequences, Developer Guide, and API Reference — ready to deploy as-is to **GitHub Pages, Cloud Storage, S3, Netlify, or Cloud Run**. |

## Steps (Incremental Mode — Default)
1. **Check existing docs**: Read only the relevant `docs/sdlc/*.md` files that exist, plus the current feature folder (`{{FEATURES_DIR}}/NNN-<slug>/`) or git diff (`skillforge run impact-analysis/changes.py --base origin/main`).
2. **Scope the update**:
   - **Full baseline** (first run or user asks for full SDLC report): Generate all 5 files grounded in actual source files (cite `file:path` for every component/table/endpoint).
   - **Incremental update** (after a feature, enhancement, or bugfix): Update **only** the affected sections in the relevant files (e.g., a schema change updates `03-schema-design.md` and `02-lld.md`; a bugfix only appends to `05-developer-guide.md` if behavior/setup changed).
3. **Environment & Standards check**: If the change introduces caching, DB changes, queues, or new infra, run the `arch-advisor` criteria so `01-hld.md` documents *why* the pattern fits the deployment environment.
4. **Append Incremental Log**: Add a dated row to `## Incremental Change Log` in `docs/sdlc/05-developer-guide.md`:
   `| Date | Feature / PR | Docs Updated | Summary |`

## Rules
- **Ground every claim in code**: Cite real file paths, class/function names, and table/column names. Never invent endpoints or tables.
- **Mermaid only** for diagrams (`C4Context`, `C4Container`, `flowchart`, `erDiagram`, `sequenceDiagram`) so they render natively in GitHub/VS Code.
- **Token discipline**: In incremental mode, never rewrite unchanged sections—edit only the delta.
