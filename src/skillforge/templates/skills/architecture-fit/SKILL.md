---
name: architecture-fit
description: Decide where a requirement belongs in the existing architecture. Profiles the current architecture, scores the requirement against fit drivers, and recommends the right scope automatically (L0 change in place, L1 new component, L2 new module, L3 new service or project), then checks architecture fitness rules (layers, module cycles, boundaries). Use for architecture review, design suggestions, "where should this go", "new module or new service?", or as part of planning a spec.
---
# Architecture fit (requirements vs existing architecture)

Scripts are in `scripts/`: `python3 <skill>/scripts/<name>.py`. Stdlib only. They need the `impact-analysis` skill installed next to this one.

## Step 1: Know the current architecture
```
python3 <skill>/scripts/arch_profile.py --out docs/architecture/profile.md
```
This gives deployables, modules, layering style (by layer, by feature, hexagonal), the module dependency table with fan-in, module **cycles**, datastores, integration clients and ADRs. If `.skillforge/architecture.json` doesn't exist yet, run `fitness.py init` (Step 4) first and review it, because the profile uses its module pattern.

## Step 2: Score the requirement (fill the answers file)
Copy `fit-answers-template.json` to `{{FEATURES_DIR}}/NNN-<slug>/arch-fit.json` and fill **every driver** from the spec, the profile and the impact analysis:
- `value`: `true` / `false`, or `null` when the spec doesn't say. Never guess; null drivers become questions.
- `evidence`: the spec ID (`US-2`, `NFR-1`), file path or profile fact that justifies the answer.
- `host_module`: the existing module where it would live if it stays (from the profile).

| Driver | Ask yourself |
| --- | --- |
| new_capability | Is this a business capability no existing module owns (new nouns, new lifecycle)? |
| own_data | Does it need data nobody else writes, which could live in its own tables/store? |
| different_nfr | Is its load, latency or availability target very different from the host's (spec NFRs vs today)? |
| independent_release | Will another team own it, or must it ship on a different cadence? |
| different_tech | Does it need a runtime or stack the host doesn't have? |
| isolation_boundary | PII/PCI/regulatory scope, or must its failure not take the host down? |
| mostly_reuses_existing | Is it mostly reading or writing existing entities through existing services? |
| new_external_integration | New external system, protocol, file feed or topic? |

## Step 3: Get the recommendation (automatic and repeatable)
```
python3 <skill>/scripts/arch_fit.py --answers {{FEATURES_DIR}}/NNN-<slug>/arch-fit.json \
    --profile docs/architecture/profile.json --plan {{FEATURES_DIR}}/NNN-<slug>/plan.md
```
The rules are fixed and listed in the script, so the same evidence always gives the same level:
- **L3 new service/project**: a new capability, not mostly reuse, and at least 2 strong drivers (own data, different NFRs, independent release, different tech, isolation), or different tech/isolation is required.
- **L2 new module**: a new capability without enough drivers for a separate deployable; or a large new integration adapter.
- **L1 new components**: new files or more than 8 changed files or 2+ modules, no new capability.
- **L0 change in place**: everything else.
It also tells you which unknown answers **would change the level** (so you ask only those), warns when the host module is in a cycle or is the biggest hotspot, and lists alternatives with why they were rejected and the consequences of the choice.

If it says PROVISIONAL, ask the user only the listed questions, update the answers, run again.

## Step 4: Fitness functions (keep the architecture from eroding)
```
python3 <skill>/scripts/fitness.py init        # propose .skillforge/architecture.json from the code; review it
python3 <skill>/scripts/fitness.py baseline    # existing codebase: accept today's violations
python3 <skill>/scripts/fitness.py check --base origin/main   # fails only on NEW violations
python3 <skill>/scripts/fitness.py export archunit           # or import-linter / dependency-cruiser
```
Rules: layers may only depend downward, no module cycles, independent modules (e.g. Angular features) don't import each other, plus `forbidden` regex rules. `check` marks violations in **your change**. `export` turns the rules into an ArchUnit test, import-linter contract or dependency-cruiser config for the normal build.
For an L2/L3 decision, add the new boundary to `architecture.json` (a `forbidden` rule so nothing reaches the new module's internals) in the same change.

## Step 5: Write it up
Write `{{FEATURES_DIR}}/NNN-<slug>/arch-fit.md` (or `docs/architecture/fit-<slug>.md` for a change outside a feature folder): the recommendation and why (driver table with evidence), placement (module/package, or repo name and interface for L3), alternatives rejected, consequences, fitness results, open questions. For L2/L3 also write an ADR with the `architecture-report` skill. In spec-driven work, put the level and placement in `plan.md` → *Approach*.

## Review mode (no new requirement)
"Review our architecture": Step 1 + `fitness.py check` (no baseline). Report cycles, upward layer dependencies, hotspot modules (highest fan-in + churn from `impact-analysis/scripts/cochange.py`), and suggest the 3 most valuable fixes, each with effort and risk.
