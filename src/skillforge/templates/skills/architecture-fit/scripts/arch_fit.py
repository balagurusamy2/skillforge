#!/usr/bin/env python3
"""Decide WHERE a requirement belongs, deterministically, from evidence:

  L0  change in place            existing classes/functions change, nothing new structurally
  L1  new component(s)            new classes/files inside existing module(s)
  L2  new module                  new module/package with its own boundary, same deployable
  L3  new service / project       separate deployable (own repo or service), own data, own release

Usage:
  arch_fit.py --answers fit-answers.json [--profile profile.json] [--plan {{FEATURES_DIR}}/NNN/plan.md] [--root .] [--json]

fit-answers.json (the agent fills it from the spec, with evidence for each driver; null = unknown):
  {"change": "...", "host_module": "order",
   "drivers": {"new_capability": {"value": true, "evidence": "..."}, ...},
   "metrics": {"files_to_change": 6, "new_files": 3, "modules_touched": 1, "high_risk_dependents": 0}}
Metrics are computed from plan.md "Files to change" when --plan is given (and override the file).
"""
import argparse
import itertools
import json
import re
import sys
from pathlib import Path

DRIVERS = {
    "new_capability": "Introduces a business capability / bounded context no existing module owns",
    "own_data": "Needs data it owns exclusively (own tables/store), not shared with existing modules",
    "different_nfr": "Scaling, latency, availability or load profile materially different from the host",
    "independent_release": "Must be released on its own cadence or is owned by a different team",
    "different_tech": "Needs a runtime, language or framework the host does not use",
    "isolation_boundary": "Security, compliance or fault-isolation boundary (PII/PCI, blast radius)",
    "mostly_reuses_existing": "Mostly reuses existing entities, services and data of the host",
    "new_external_integration": "Adds a new external system, protocol or message flow",
}
STRONG = ("own_data", "different_nfr", "independent_release", "different_tech", "isolation_boundary")
LEVELS = {
    "L0": "Change in place: modify existing classes/functions",
    "L1": "New component(s) inside the existing module(s)",
    "L2": "New module inside the existing application (own package/boundary, same deployable)",
    "L3": "New service / project (separate deployable, own data and release)",
}


def decide(d, m):
    """d: driver -> bool, m: metrics. Returns (level, reasons)."""
    strong = [k for k in STRONG if d.get(k)]
    r = []
    hard = d.get("different_tech") or d.get("isolation_boundary")
    if d.get("new_capability") and not d.get("mostly_reuses_existing") and (len(strong) >= 2 or hard):
        r.append(f"new capability with strong separation drivers: {', '.join(strong)}")
        return "L3", r
    if hard:
        r.append(f"{'different tech' if d.get('different_tech') else 'isolation boundary'} required, but it "
                 f"is not a new capability on its own, so isolate it as a module first (re-check if it grows)")
        return "L2", r
    if d.get("new_capability"):
        r.append("new capability without enough drivers for a separate deployable" +
                 (f" (only {', '.join(strong)})" if strong else ""))
        return "L2", r
    if d.get("new_external_integration") and m.get("new_files", 0) >= 5:
        r.append("new external integration with a sizeable adapter: give it its own module boundary")
        return "L2", r
    if m.get("new_files", 0) > 0 or m.get("files_to_change", 0) > 8 or m.get("modules_touched", 0) >= 2:
        r.append(f"{m.get('new_files', 0)} new file(s), {m.get('files_to_change', 0)} file(s) to change, "
                 f"{m.get('modules_touched', 0)} module(s) touched")
        return "L1", r
    r.append("small change inside existing code")
    return "L0", r


def plan_metrics(plan: Path, profile: dict):
    text = plan.read_text(errors="ignore")
    sec = re.search(r"^##\s*Files to change\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    files, new = [], 0
    for line in (sec.group(1) if sec else "").splitlines():
        ps = [p for p in re.findall(r"`([^`]+)`", line) if "path/to" not in p]
        if ps and line.strip().startswith(("-", "*")):
            files.append(ps[0])
            new += bool(re.search(r"\(new\)", line, re.I))
    mods = set()
    for f in files:
        if re.search(r"(^|/)(src/test|tests?)/", f):
            continue
        for lang, det in (profile or {}).get("languages_detail", {}).items():
            node = f
            if lang == "java":
                m = re.search(r"src/(?:main|test)/(?:java|kotlin)/(.+)\.(?:java|kt)$", f)
                node = m.group(1).replace("/", ".") if m else None
            elif lang == "python":
                node = re.sub(r"^src/", "", f).removesuffix(".py").replace("/", ".") if f.endswith(".py") else None
            mm = re.search(det["module_pattern"], node) if node else None
            if mm:
                mods.add(mm.group(1))
    return {"files_to_change": len(files), "new_files": new, "modules_touched": len(mods) or (1 if files else 0),
            "modules": sorted(mods)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--answers", required=True)
    ap.add_argument("--profile", help="JSON from arch_profile.py --json (or --out)")
    ap.add_argument("--plan", help="plan.md to compute metrics from")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    ans = json.loads(Path(a.answers).read_text())
    profile = json.loads(Path(a.profile).read_text()) if a.profile else {}
    raw = ans.get("drivers", {})
    vals = {k: (raw.get(k, {}) or {}).get("value") if isinstance(raw.get(k), dict) else raw.get(k) for k in DRIVERS}
    ev = {k: (raw.get(k) or {}).get("evidence", "") if isinstance(raw.get(k), dict) else "" for k in DRIVERS}
    metrics = dict(ans.get("metrics", {}))
    if a.plan:
        metrics.update(plan_metrics(Path(a.plan), profile))

    unknown = [k for k, v in vals.items() if v is None]
    known = {k: bool(v) for k, v in vals.items() if v is not None}
    level, reasons = decide({**known, **{k: False for k in unknown}}, metrics)
    # Which unknowns could change the outcome? Try every combination (8 drivers max -> small).
    outcomes = set()
    for combo in itertools.product([False, True], repeat=len(unknown)):
        outcomes.add(decide({**known, **dict(zip(unknown, combo))}, metrics)[0])
    deciding = []
    for u in unknown:
        alt = decide({**known, **{k: False for k in unknown}, u: True}, metrics)[0]
        if alt != level:
            deciding.append((u, alt))
    provisional = len(outcomes) > 1

    warnings = []
    host = ans.get("host_module")
    for lang, det in profile.get("languages_detail", {}).items():
        for cyc in det.get("cycles", []):
            if host and host in cyc:
                warnings.append(f"host module '{host}' is in a dependency cycle ({' <-> '.join(cyc)}): "
                                f"adding here deepens it. Break the cycle or place the new code outside it.")
        fan = det.get("fan_in", {})
        if host and fan and fan.get(host, 0) and fan.get(host, 0) >= max(fan.values()) and len(fan) > 2:
            warnings.append(f"host module '{host}' has the highest fan-in in {lang}: a hotspot; "
                            f"keep the new code behind a narrow interface")
    if metrics.get("modules_touched", 0) >= 3:
        warnings.append(f"the change spreads over {metrics['modules_touched']} modules: check whether a boundary "
                        f"is wrong (feature envy) before adding more cross-module calls")

    alternatives = []
    order = ["L0", "L1", "L2", "L3"]
    for lv in order:
        if lv == level:
            continue
        why = ("smaller than the evidence supports: the new code would blur an existing module's boundary"
               if order.index(lv) < order.index(level)
               else "larger than the evidence supports: extra deployable, data sync and ops cost without a driver")
        alternatives.append((lv, LEVELS[lv], why))

    consequences = {
        "L0": ["no ADR needed", "impact-analysis local mode after coding"],
        "L1": ["follow the host module's layering", "no ADR unless a new pattern is introduced"],
        "L2": ["ADR: new module and its public interface", "add the module to .skillforge/architecture.json "
               "(module_pattern / forbidden rules) so other modules can't reach its internals",
               "own package, no cycles with existing modules (fitness.py check)"],
        "L3": ["ADR with the drivers above", "API/event contract and versioning", "data ownership and migration "
               "(no shared tables)", "new repo/pipeline/deployment and run cost", "observability and on-call owner"],
    }[level]

    result = {"change": ans.get("change"), "level": level, "recommendation": LEVELS[level],
              "provisional": provisional, "reasons": reasons, "metrics": metrics,
              "drivers": {k: {"value": vals[k], "evidence": ev[k], "meaning": DRIVERS[k]} for k in DRIVERS},
              "questions": [{"driver": u, "question": DRIVERS[u] + "?", "if_yes": alt} for u, alt in deciding],
              "possible_levels": sorted(outcomes), "warnings": warnings,
              "alternatives": [{"level": l, "what": w, "why_not": y} for l, w, y in alternatives],
              "consequences": consequences}
    if a.json:
        print(json.dumps(result, indent=2))
        return
    print(f"# Architecture fit: {ans.get('change', '')}\n")
    print(f"**Recommendation: {level}, {LEVELS[level]}**" + ("  (PROVISIONAL: answers needed)" if provisional else ""))
    print("Why: " + "; ".join(reasons))
    print(f"\nMetrics: {metrics.get('files_to_change', 0)} files to change, {metrics.get('new_files', 0)} new, "
          f"{metrics.get('modules_touched', 0)} module(s) touched"
          + (f" ({', '.join(metrics['modules'])})" if metrics.get("modules") else ""))
    print("\n| Driver | Answer | Evidence |\n| --- | --- | --- |")
    for k in DRIVERS:
        v = vals[k]
        print(f"| {DRIVERS[k]} | {'unknown' if v is None else ('yes' if v else 'no')} | {ev[k] or '-'} |")
    if deciding:
        print("\nQuestions that change the answer:")
        for u, alt in deciding:
            print(f"- {DRIVERS[u]}? If yes: {alt}")
    if warnings:
        print("\nFitness warnings:")
        for w in warnings:
            print(f"- {w}")
    print("\nAlternatives not chosen:")
    for l, w, y in alternatives:
        print(f"- {l} {w}: {y}")
    print("\nConsequences:")
    for c in consequences:
        print(f"- {c}")


if __name__ == "__main__":
    main()
