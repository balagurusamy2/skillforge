---
name: bootstrap-app
description: Greenfield intake for a brand-new application. Asks tech stack, cloud/runtime, functional requirements, NFRs, and test strategy in one prompt, records them in AGENTS.md and {{FEATURES_DIR}}/001-initial-mvp/, runs arch-advisor, and sets up incremental SDLC docs. Use when starting a new app from scratch.
---
# Bootstrap New Application (Greenfield)

## Step 1 — Ask Intake Questions (All at Once)
Ask the user **one concise numbered list** before scaffolding any code:
1. **Business goal & users:** What does the app do and who uses it?
2. **Tech stack & runtime:** Backend, frontend, database, cache/queue, and deployment target (e.g. Cloud Run, GKE/K8s, VM, serverless)?
3. **Core MVP features:** Top 3–5 user stories (`US-1` … `US-n`) and key acceptance criteria.
4. **NFRs & constraints:** Latency, expected traffic/scale, auth/compliance, budget, or offline needs.
5. **Testing & CI:** Preferred test frameworks and coverage expectations.

## Step 2 — Record & Validate Decisions
1. Update `AGENTS.md` → **This repo** (Purpose, Stack, Build, Run locally).
2. Run `arch-advisor` against the chosen deployment environment (e.g. Cloud Run statelessness → Redis vs local cache, DB connection pooling, async queues).
3. Create `{{FEATURES_DIR}}/001-initial-mvp/` (`feature.md`, `spec.md`, `plan.md`, `tasks.md`) capturing all functional requirements, NFRs, and test cases, and register it in `{{FEATURES_DIR}}/README.md`.
4. Stop for user approval of `spec.md` / `plan.md`.

## Step 3 — Build, Track Changelog & Scale with Graphify
1. Implement test-first (`implement-task`), then run `skillforge gate check verify 001-initial-mvp`.
2. Generate initial living docs with `sdlc-report` (`docs/sdlc/01-hld.md` … `05-developer-guide.md`) and log every completed feature in `{{FEATURES_DIR}}/README.md` and `docs/sdlc/05-developer-guide.md`.
3. **As the app grows:** When `skillforge preflight --json` reports `"graphify_recommended": true` (> 25 source files without `graphify-out/graph.json`), inform the user and offer to run `skillforge graphify setup && skillforge graphify build`.
