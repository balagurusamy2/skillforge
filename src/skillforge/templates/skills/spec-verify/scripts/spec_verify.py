#!/usr/bin/env python3
"""Verify a feature against its spec: traceability matrix, gates, task status and scope.

Usage: spec_verify.py {{FEATURES_DIR}}/NNN-slug [--base origin/main] [--root .] [--strict] [--json]

Reads spec.md (AC-x.y / NFR-n IDs, status, [NEEDS CLARIFICATION]), plan.md (status, "Files to change"),
tasks.md (- [ ] T001 ... (AC-1.1)), test files that mention requirement IDs, and git for changed files.
Stdlib only, read-only. Exit code 1 with --strict when anything is not OK.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

SKIP = {".git", "node_modules", "target", "build", "dist", ".venv", "venv", "__pycache__",
        ".angular", "coverage", "graphify-out", ".idea", ".gradle", "out"}
CODE_EXT = (".java", ".kt", ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cs", ".go", ".feature")
# AC-1.2 / AC_1_2 / ac1_2 / AC1.2 ; NFR-3 / NFR_3 / nfr3
AC_RX = re.compile(r"(?<![A-Za-z0-9])AC[-_]?(\d+)[._](\d+)(?![0-9])", re.I)
NFR_RX = re.compile(r"(?<![A-Za-z0-9])NFR[-_]?(\d+)(?![0-9])", re.I)
NOT_CODE = ("specs/", "docs/", ".claude/", ".github/", ".skillforge/", "AGENTS.md", "CLAUDE.md")


def ids_in(text):
    return {f"AC-{a}.{b}" for a, b in AC_RX.findall(text)} | {f"NFR-{n}" for n in NFR_RX.findall(text)}


def status_of(text):
    m = re.search(r"^\|\s*Status\s*\|\s*([^|]+?)\s*\|", text, re.M | re.I) or \
        re.search(r"Status:\s*([A-Za-z ]+)", text)
    return m.group(1).strip() if m else "unknown"


def is_test(rel):
    n = rel.replace("\\", "/").lower()
    return bool(re.search(r"(^|/)(tests?|__tests__|spec|e2e|it)/|(^|/)test_[^/]*\.py$|_test\.(py|go)$|"
                          r"tests?\.(java|kt|cs)$|it\.java$|\.(spec|test)\.[jt]sx?$|\.feature$", n))


def git(root, *args):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec_dir")
    ap.add_argument("--root")
    ap.add_argument("--base", help="branch the feature started from (e.g. origin/main)")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    sd = Path(a.spec_dir)
    root = Path(a.root or git(sd if sd.exists() else ".", "rev-parse", "--show-toplevel").strip() or ".").resolve()
    sd = (Path.cwd() / sd).resolve() if not sd.is_absolute() else sd
    files = {n: sd / f"{n}.md" for n in ("spec", "plan", "tasks")}
    if not files["spec"].exists():
        sys.exit(f"{files['spec']} not found")
    text = {n: p.read_text(errors="ignore") if p.exists() else "" for n, p in files.items()}

    # ---- requirements (removed ones are ~~struck~~)
    removed = ids_in(" ".join(re.findall(r"~~(.*?)~~", text["spec"])))
    reqs = sorted(ids_in(re.sub(r"~~.*?~~", "", text["spec"])) - removed,
                  key=lambda i: [int(x) for x in re.findall(r"\d+", i)] + [i.startswith("NFR")])
    reqs = sorted(reqs, key=lambda i: (i.startswith("NFR"), [int(x) for x in re.findall(r"\d+", i)]))
    clarify = re.findall(r"\[NEEDS CLARIFICATION:?\s*([^\]]*)\]", text["spec"])

    # ---- tasks
    tasks = []
    for m in re.finditer(r"^\s*- \[( |x|X)\]\s*(T\d+)\s*(.*)$", text["tasks"], re.M):
        tasks.append({"id": m.group(2), "done": m.group(1).lower() == "x",
                      "title": m.group(3).strip(), "reqs": sorted(ids_in(m.group(3)))})
    req_tasks = defaultdict(list)
    for t in tasks:
        for r in t["reqs"]:
            req_tasks[r].append(t)

    # ---- plan files
    planned = set()
    sec = re.search(r"^##\s*Files to change\s*$(.*?)(?=^##\s|\Z)", text["plan"], re.M | re.S)
    if sec:
        for line in sec.group(1).splitlines():
            if line.strip().startswith(("-", "*")) and "<!--" not in line:
                planned.update(re.sub(r"^(\./)+", "", p.strip()) for p in re.findall(r"`([^`]+)`", line)
                               if "path/to" not in p and "..." not in p)

    # ---- tests mentioning IDs
    req_tests = defaultdict(set)
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP and not d.startswith(".")]
        for f in fn:
            if not f.endswith(CODE_EXT):
                continue
            rel = os.path.relpath(os.path.join(dp, f), root).replace("\\", "/")
            if not is_test(rel):
                continue
            try:
                found = ids_in(Path(dp, f).read_text(errors="ignore"))
            except OSError:
                continue
            for r in found:
                req_tests[r].add(rel)

    # ---- scope: changed vs planned
    changed = set()
    ref = "HEAD"
    if a.base:
        if not git(root, "rev-parse", "--verify", "--quiet", a.base + "^{commit}").strip():
            sys.exit(f"base '{a.base}' not found. Use an existing branch (git branch -a), "
                     f"e.g. --base origin/main, after git fetch.")
        ref = git(root, "merge-base", "HEAD", a.base).strip()
        if not ref:
            sys.exit(f"no common ancestor between HEAD and '{a.base}'")
    changed.update(git(root, "diff", "--name-only", ref).split())
    changed.update(git(root, "ls-files", "--others", "--exclude-standard").split())
    code_changed = {c for c in changed if not c.startswith(NOT_CODE)}
    unplanned = sorted(code_changed - planned)
    untouched = sorted(p for p in planned if p not in changed)

    # ---- matrix
    rows = []
    for r in reqs:
        ts = req_tasks.get(r, [])
        tests = sorted(req_tests.get(r, ()))
        if not ts:
            st = "NO TASK"
        elif not all(t["done"] for t in ts):
            st = "TASK OPEN"
        elif not tests:
            st = "NO TEST"
        else:
            st = "OK"
        rows.append({"req": r, "tasks": [f"{t['id']}{'' if t['done'] else '*'}" for t in ts],
                     "tests": tests, "status": st})
    unknown_refs = sorted({r for t in tasks for r in t["reqs"]} - set(reqs))
    open_tasks = [t for t in tasks if not t["done"]]
    gates = {"spec_status": status_of(text["spec"]), "plan_status": status_of(text["plan"]) if text["plan"] else "missing",
             "tasks_status": status_of(text["tasks"]) if text["tasks"] else "missing",
             "open_clarifications": clarify}
    approved = all(gates[k].lower() in ("approved", "done") for k in ("spec_status", "plan_status"))
    ok = (all(r["status"] == "OK" for r in rows) and not clarify and not open_tasks and not unplanned
          and not unknown_refs and bool(rows) and approved)
    if not approved:
        gates["note"] = "spec and plan must be Approved for PASS"

    result = {"spec": str(sd.relative_to(root)) if sd.is_relative_to(root) else str(sd),
              "scope_ref": a.base or "uncommitted (HEAD)", "gates": gates, "matrix": rows,
              "open_tasks": [t["id"] for t in open_tasks], "tasks_referencing_unknown_ids": unknown_refs,
              "unplanned_changes": unplanned, "planned_not_touched": untouched,
              "removed_requirements": sorted(removed), "verdict": "PASS" if ok else "GAPS"}
    if a.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"Spec: {result['spec']}   scope: {result['scope_ref']}\n")
        print(f"Gates: spec={gates['spec_status']}  plan={gates['plan_status']}  tasks={gates['tasks_status']}  "
              f"open clarifications={len(clarify)}")
        for q in clarify:
            print(f"  ? {q.strip()}")
        print("\n| Requirement | Tasks (* = open) | Tests | Status |\n| --- | --- | --- | --- |")
        for r in rows:
            print(f"| {r['req']} | {', '.join(r['tasks']) or '-'} | "
                  f"{'<br>'.join(r['tests']) or '-'} | {r['status']} |")
        n = defaultdict(int)
        for r in rows:
            n[r["status"]] += 1
        print("\nSummary: " + ", ".join(f"{k} {v}" for k, v in sorted(n.items())))
        if open_tasks:
            print("Open tasks: " + ", ".join(t["id"] for t in open_tasks))
        if unknown_refs:
            print("Tasks reference IDs not in the spec: " + ", ".join(unknown_refs))
        if removed:
            print("Removed requirements (ignored): " + ", ".join(sorted(removed)))
        print(f"\nScope vs plan ({len(planned)} planned files, {len(code_changed)} changed code files):")
        for u in unplanned:
            print(f"  UNPLANNED  {u}")
        for u in untouched:
            print(f"  NOT DONE?  {u}")
        if not unplanned and not untouched:
            print("  matches the plan")
        print(f"\nVerdict: {result['verdict']}")
    if a.strict and not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
