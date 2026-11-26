#!/usr/bin/env python3
"""Impact of code that is ALREADY changed: uncommitted local edits, or a whole feature branch.

Usage:
  changes.py                          # uncommitted work (staged + unstaged + untracked) vs HEAD
  changes.py --base origin/main       # everything on this branch since it left main, incl. uncommitted
  changes.py --base origin/qa --depth 3 --json

Reads the working tree directly, so it needs no commit and no graph rebuild.
For each changed file it finds the changed methods/functions (from diff hunk headers), traces
dependents with the same tracers as depgraph.py, and greps for references to DELETED or RENAMED
files (their dependents are invisible to a graph built from the new code - they will break).
Stdlib only, read-only.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import depgraph as dg  # noqa: E402

LANG_OF = {".java": "java", ".kt": "java", ".py": "python", **{e: "js" for e in dg.JS_EXT}}
NOISE = ("graphify-out/", "target/", "build/", "dist/", "node_modules/", ".angular/", "coverage/")


def git(root, *args, check=False):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(r.stderr.strip())
    return r.stdout


def changed_files(root, ref):
    out = []
    for line in git(root, "diff", "--name-status", "-M", ref).splitlines():
        parts = line.split("\t")
        st = parts[0][0]
        if st == "R":
            out.append(("D", parts[1], parts[2]))        # old path disappears ...
            out.append(("R", parts[2], parts[1]))        # ... new path appears
        else:
            out.append((st, parts[-1], None))
    for p in git(root, "ls-files", "--others", "--exclude-standard").splitlines():
        out.append(("A", p, None))
    return [c for c in out if not c[1].startswith(NOISE)]


KEYWORDS = {"if", "for", "while", "switch", "catch", "return", "new", "super", "this", "else",
            "synchronized", "function", "constructor"}
DECL = {
    "java": re.compile(r"^\s*(?:@\w+\s+)*(?:(?:public|protected|private|static|final|abstract|"
                       r"synchronized|default)\s+)*[\w<>\[\],.?\s]+?\s+(\w+)\s*\([^;]*$"),
    "python": re.compile(r"^\s*(?:async\s+)?def\s+(\w+)|^\s*class\s+(\w+)"),
    "js": re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+(\w+)|"
                     r"^\s*(?:public|private|protected|static|async|\s)*(\w+)\s*\([^)]*\)\s*(?::\s*[\w<>\[\]|, ]+)?\s*\{|"
                     r"^\s*(?:export\s+)?(?:const|let)\s+(\w+)\s*=\s*(?:async\s*)?\("),
}


def changed_symbols(root, ref, path):
    """Methods/functions touched, classified:
      signature - declaration line changed (params, return type, visibility): callers may break
      removed   - declaration only on the old side: every caller breaks
      new       - declaration only on the new side: nothing depends on it yet
      body      - declaration unchanged, code inside changed: callers see new behaviour
    Returns {name: kind}, in order found."""
    lang = LANG_OF.get(Path(path).suffix.lower())
    decl = DECL.get(lang)
    if not decl:
        return {}
    minus, plus, enclosing = [], [], []

    def name_of(text):
        m = decl.search(text)
        n = next((g for g in m.groups() if g), None) if m else None
        return n if n and n not in KEYWORDS else None

    starts = []
    for line in git(root, "diff", "-U0", ref, "--", path).splitlines():
        h = re.match(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@ ?(.*)$", line)
        if h:
            if h.group(2) != "0":          # pure deletions have no new lines to enclose
                starts.append(int(h.group(1)))
        elif line.startswith("-") and not line.startswith("---"):
            if n := name_of(line[1:]):
                minus.append(n)
        elif line.startswith("+") and not line.startswith("+++"):
            if n := name_of(line[1:]):
                plus.append(n)
    # nearest enclosing declaration above each hunk in the current file
    p = root / path
    if p.is_file() and starts:
        lines = p.read_text(errors="ignore").splitlines()
        for s in starts:
            first = s - 1                      # index of first changed line
            for i in range(min(first, len(lines) - 1), -1, -1):
                n = name_of(lines[i])
                if not n:
                    continue
                if n in plus and i >= first:   # the hunk itself declares it (a new method)
                    break
                if inside(lines, i, first, lang):
                    enclosing.append(n)
                break                          # nearest declaration decides; don't look further up
    kinds = {}
    for n in minus + plus + enclosing:
        if n in kinds:
            continue
        if n in minus and n in plus:
            kinds[n] = "signature"
        elif n in minus:
            kinds[n] = "removed"
        elif n in plus:
            kinds[n] = "new"
        else:
            kinds[n] = "body"
    return kinds


def inside(lines, decl_i, line_i, lang):
    """Is line_i still inside the body that starts at decl_i?"""
    if line_i <= decl_i:
        return False
    if lang == "python":
        ind = lambda s: len(s) - len(s.lstrip())  # noqa: E731
        base = ind(lines[decl_i])
        for j in range(decl_i + 1, line_i + 1):
            t = lines[j]
            if t.strip() and ind(t) <= base and j < line_i:
                return False                   # dedented before reaching the change
        tgt = lines[line_i] if line_i < len(lines) else ""
        return not tgt.strip() or ind(tgt) > base
    bal, opened = 0, False
    for j in range(decl_i, line_i):
        code = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//.*', "", lines[j])
        bal += code.count("{") - code.count("}")
        opened = opened or "{" in code
        if opened and bal <= 0:
            return False                       # method closed before the change
    return opened or bal > 0


RISK = {"removed": "HIGH", "signature": "HIGH", "body": "MEDIUM", "new": "LOW"}


def calls(text, lang, names):
    """Which of `names` does this dependent's source actually use?"""
    # a call site: name followed by "(" - not `tax.label()` where tax is a module.
    # Method references passed as values (callbacks, Foo::bar) are also counted.
    return [n for n in names
            if re.search(rf"\b{re.escape(n)}\s*\(|::{re.escape(n)}\b", text)]


def deleted_refs(root, lang, path):
    """Who still references a deleted/renamed-away file?"""
    stem = Path(path).stem
    if lang == "java":
        pats = ["-w", "-e", stem]
    elif lang == "python":
        mod = ".".join(Path(path).with_suffix("").parts)
        mod = re.sub(r"^src\.", "", mod).removesuffix(".__init__")
        pats = ["-E", "-e", rf"(from|import)\s+[.\w]*\b{re.escape(mod.split('.')[-1])}\b"]
    else:
        pats = ["-E", "-e", rf"['\"][^'\"]*\b{re.escape(stem)}['\"]"]
    hits = git(root, "grep", "-n", "-I", *pats, "--", ".").splitlines()
    return [h for h in hits if not h.startswith(path + ":") and not h.startswith(NOISE)]


def build(lang, root, java_force_source):
    """-> edges, mode, path->node, node->display, node->source file (Path or None)"""
    if lang == "java":
        edges, mode = dg.java_graph(root, None, java_force_source)
        nodes = set(edges) | {d for ds in edges.values() for d in ds}
        src_fqn = {}
        for f in dg.files(root, (".java", ".kt")):
            m = re.search(r"^\s*package\s+([\w.]+)", f.read_text(errors="ignore"), re.M)
            src_fqn[str(f.relative_to(root))] = f"{m.group(1)}.{f.stem}" if m else f.stem
        fqn_file = {v: root / k for k, v in src_fqn.items()}
        return edges, mode, (lambda p: src_fqn.get(p) if src_fqn.get(p) in nodes else None), \
            str, fqn_file.get
    if lang == "python":
        edges, mods = dg.py_graph(root)
        by_path = {str(f.relative_to(root)): m for m, f in mods.items()}
        show = lambda n: f"{n}  ({os.path.relpath(mods[n], root)})" if n in mods else n  # noqa: E731
        return edges, f"ast import graph over {len(mods)} modules", by_path.get, show, mods.get
    edges = dg.js_graph(root)
    nodes = set(edges) | {d for ds in edges.values() for d in ds}
    to_node = lambda p: str((root / p).resolve()) if str((root / p).resolve()) in nodes else None  # noqa: E731
    return edges, "import graph + tsconfig paths + Angular selectors", to_node, \
        (lambda n: os.path.relpath(n, root)), (lambda n: Path(n))


def trace_seed(edges, seed, kinds, lang, src_of, depth):
    """Method-aware trace. Direct dependents are split into those that CALL a changed method and
    those that only reference the class/module. Only callers are followed further (class-level).
    If no method-level change was detected (fields, constants, imports, annotations), fall back to
    class-level tracing of every dependent - that is the safe default."""
    rev = defaultdict(set)
    for s, ds in edges.items():
        for d in ds:
            rev[d].add(s)
    relevant = [n for n, k in kinds.items() if k != "new"]
    direct = sorted(rev.get(seed, ()))
    out = {}                      # node -> (distance, risk, reason)
    if not relevant:
        if kinds and all(k == "new" for k in kinds.values()):
            # only new methods added: existing dependents are unaffected
            return {n: (1, "LOW", "references class; only new methods added") for n in direct}
        for n, d in dg.reverse_bfs(edges, [seed], depth).items():
            if d:
                out[n] = (d, "MEDIUM" if d == 1 else "LOW",
                          "depends on changed file (no method-level change detected)")
        return out
    frontier = []
    for n in direct:
        f = src_of(n)
        text = f.read_text(errors="ignore") if f and f.is_file() else ""
        used = calls(text, lang, relevant)
        if used:
            worst = "HIGH" if any(RISK[kinds[u]] == "HIGH" for u in used) else "MEDIUM"
            out[n] = (1, worst, "calls " + ", ".join(f"{u}() [{kinds[u]}]" for u in used))
            frontier.append(n)
        else:
            out[n] = (1, "LOW", "references class but not the changed methods")
    if frontier and depth > 1:
        for n, d in dg.reverse_bfs(edges, frontier, depth - 1).items():
            if d and n not in out and n != seed:
                out[n] = (d + 1, "LOW" if d > 1 else "MEDIUM",
                          "depends on a caller of the changed methods")
    return out


def html_owner(root, html_path):
    """Angular: a changed template belongs to the component whose templateUrl points at it."""
    target = (root / html_path).resolve()
    for f in dg.files(root, (".ts",)):
        for tu in re.findall(r"templateUrl\s*:\s*['\"]([^'\"]+)['\"]", f.read_text(errors="ignore")):
            if (f.parent / tu).resolve() == target:
                return str(f.relative_to(root))
    return None


FEATURE_DIRS = ("{{FEATURES_DIR}}", "specs")   # current layout first, old Spec Kit layout second
TASK_RE = re.compile(r"^\s*- \[( |x|X)\] (T\d+)[^(\n]*(\(([^)]*)\))?")


def features_touched(root, paths):
    """Reverse lookup, no LLM: which feature folders planned work on these files, and which
    tasks / acceptance criteria name them (from the `Files:` lines in tasks.md and plan.md)."""
    hits = []
    want = {p.replace("\\", "/") for p in paths}
    for fd in FEATURE_DIRS:
        base = root / fd
        if "{{" in fd or not base.is_dir():
            continue
        for feat in sorted(d for d in base.iterdir() if d.is_dir()):
            files, tasks, acs = set(), [], set()
            for doc in ("tasks.md", "plan.md"):
                f = feat / doc
                if not f.is_file():
                    continue
                cur = None
                for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
                    m = TASK_RE.match(line) if doc == "tasks.md" else None
                    if m:
                        cur = (m.group(2), m.group(4) or "")
                    named = {w for w in want if w in line or Path(w).name in re.findall(r"`([^`]+)`", line)}
                    if named:
                        files |= named
                        acs |= set(re.findall(r"\b(?:AC-\d+\.\d+|NFR-\d+)\b", line))
                        if cur:
                            tasks.append(cur[0])
                            acs |= {x.strip() for x in cur[1].split(",") if x.strip()}
            if files:
                hits.append({"feature": f"{fd}/{feat.name}", "files": sorted(files),
                             "tasks": sorted(set(tasks)), "criteria": sorted(acs)})
    return hits


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".")
    ap.add_argument("--base", default="HEAD", help="HEAD = uncommitted only; a branch = whole branch")
    ap.add_argument("--depth", type=int, default=4)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    root = Path(git(a.root, "rev-parse", "--show-toplevel", check=True).strip())

    if a.base == "HEAD":
        ref, scope = "HEAD", "uncommitted changes (staged + unstaged + untracked) vs HEAD"
    else:
        ref = git(root, "merge-base", "HEAD", a.base, check=True).strip()
        scope = f"branch '{git(root, 'rev-parse', '--abbrev-ref', 'HEAD').strip()}' since it left " \
                f"{a.base} ({ref[:8]}), including uncommitted changes"

    changes = changed_files(root, ref)
    if not changes:
        print(f"No changes found ({scope}).")
        return

    by_lang, other, deleted = defaultdict(list), [], []
    for st, path, old in changes:
        ext = Path(path).suffix.lower()
        if ext == ".html":
            owner = html_owner(root, path)
            if owner:
                by_lang["js"].append((st, owner, f"template {path}"))
                continue
        lang = LANG_OF.get(ext)
        if not lang:
            other.append((st, path))
        elif st == "D":
            deleted.append((lang, path))
        else:
            by_lang[lang].append((st, path, None))

    # Java: compiled classes do not contain uncommitted edits -> use source scan if they are older
    java_src = False
    if by_lang.get("java") or any(l == "java" for l, _ in deleted):
        classes = [p for pat in ("**/target/classes", "**/build/classes/*/main") for p in root.glob(pat)]
        newest_cls = max((f.stat().st_mtime for d in classes for f in d.rglob("*.class")), default=0)
        newest_src = max(((root / p).stat().st_mtime for _, p, _ in by_lang.get("java", [])
                          if (root / p).exists()), default=0)
        java_src = not classes or newest_src > newest_cls or bool(deleted)

    result = {"scope": scope, "languages": {}, "deleted_or_renamed": [], "other_changed_files": other}
    for lang, items in by_lang.items():
        edges, mode, to_node, show, src_of = build(lang, root, java_src)
        seed_info, reach = [], {}
        order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        seeds = []
        for st, path, note in items:
            node = to_node(path)
            kinds = changed_symbols(root, ref, path) if st == "M" else {}
            seed_info.append({"status": {"M": "modified", "A": "added", "R": "renamed-to"}.get(st, st),
                              "file": path, "node": show(node) if node else None,
                              "changed_symbols": kinds, "note": note})
            if node:
                seeds.append(node)
        for (st, path, note), info in zip(items, seed_info):
            node = to_node(path)
            if not node or st == "A":
                continue
            for n, (d, risk, why) in trace_seed(edges, node, info["changed_symbols"], lang,
                                                src_of, a.depth).items():
                if n in seeds:
                    continue
                cur = reach.get(n)
                cand = {"distance": d, "risk": risk, "item": show(n), "test": dg.is_test(show(n)),
                        "via": [show(node)], "why": [why]}
                if not cur:
                    reach[n] = cand
                else:   # keep the worst risk / shortest distance, merge reasons
                    if (order[risk], d) < (order[cur["risk"]], cur["distance"]):
                        cur.update(distance=d, risk=risk)
                    cur["via"] = sorted(set(cur["via"]) | {show(node)})
                    cur["why"] = sorted(set(cur["why"]) | {why})
        result["languages"][lang] = {
            "mode": mode + (" [source scan: compiled classes older than your edits]" if lang == "java" and java_src else ""),
            "changed": seed_info,
            "dependents": sorted(reach.values(),
                                 key=lambda x: (order[x["risk"]], x["distance"], x["item"])),
        }
    for lang, path in deleted:
        result["deleted_or_renamed"].append({"file": path, "still_referenced_by": deleted_refs(root, lang, path)})
    touched = {p for _, p, _ in changes} | {
        d["item"] for r in result["languages"].values() for d in r["dependents"] if "/" in d["item"]}
    result["features_touched"] = features_touched(root, touched)

    if a.json:
        print(json.dumps(result, indent=2))
        return
    print(f"Scope: {scope}\n")
    for lang, r in result["languages"].items():
        print(f"== {lang}  ({r['mode']})")
        for c in r["changed"]:
            syms = ("  methods: " + ", ".join(f"{n} [{k}]" for n, k in c["changed_symbols"].items())
                    if c["changed_symbols"] else "")
            note = f"  [{c['note']}]" if c["note"] else ""
            print(f"  {c['status']:<10} {c['file']}{note}{syms}")
        deps = r["dependents"]
        cnt = {k: sum(d["risk"] == k for d in deps) for k in ("HIGH", "MEDIUM", "LOW")}
        print(f"  -> {len(deps)} dependents within depth {a.depth}: "
              f"{cnt['HIGH']} high, {cnt['MEDIUM']} medium, {cnt['LOW']} low "
              f"({sum(d['test'] for d in deps)} tests)")
        for d in deps:
            print(f"     {d['risk']:<6} d{d['distance']} {'[test] ' if d['test'] else ''}{d['item']}"
                  f"  - {'; '.join(d['why'])}")
        print()
    if result["deleted_or_renamed"]:
        print("== DELETED / RENAMED-AWAY files (references below will break):")
        for d in result["deleted_or_renamed"]:
            print(f"  {d['file']}: {len(d['still_referenced_by'])} reference(s)")
            for h in d["still_referenced_by"][:20]:
                print(f"     {h}")
        print()
    if result["features_touched"]:
        print("== Features whose plan/tasks name these files (re-check their acceptance criteria):")
        for f in result["features_touched"]:
            print(f"  {f['feature']}: {', '.join(f['criteria']) or 'no AC ids'}"
                  f"  (tasks {', '.join(f['tasks']) or '-'}; files {', '.join(f['files'][:5])})")
        print()
    if other:
        print("== Other changed files (check with references/non-code-links.md):")
        for st, p in other:
            print(f"  {st} {p}")


if __name__ == "__main__":
    main()
