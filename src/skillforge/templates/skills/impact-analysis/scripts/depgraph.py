#!/usr/bin/env python3
"""Reverse-dependency tracer: who depends on the target, grouped by distance. Stdlib only, read-only.

Usage:
  depgraph.py java   --root . --target com.acme.Foo|Foo [--depth 4] [--prefix com.acme] [--source]
  depgraph.py python --root . --target pkg.module|path/to/file.py [--depth 4]
  depgraph.py js     --root . --target src/app/x.service.ts [--depth 4]
  add --json for machine-readable output, --edges to also print the direct-edge list.

java   : jdeps -verbose:class over compiled classes (accurate); --source or no classes -> source scan
python : ast import graph (absolute + relative imports, src/ layout)
js     : import/require/export-from/import() + tsconfig paths + Angular selector -> template usage
"""
import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
from collections import defaultdict, deque
from pathlib import Path

SKIP = {".git", "node_modules", "target", "build", "dist", ".venv", "venv", "env", "__pycache__",
        ".angular", "coverage", "graphify-out", ".next", "out", ".gradle", ".idea"}


def files(root: Path, exts):
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP and not d.startswith(".")]
        for f in fn:
            if f.endswith(exts):
                yield Path(dp) / f


def is_test(name: str) -> bool:
    name = name.split("  (")[-1].rstrip(")")      # python: test the file path part
    n = name.replace("\\", "/").lower()
    return bool(re.search(r"(^|/)(tests?|__tests__|spec)/|test_[^/]*\.py$|_test\.py$|"
                          r"tests?\.(java|kt)$|it\.java$|\.(spec|test)\.[jt]sx?$", n)) \
        or bool(re.search(r"\.[A-Za-z]*Tests?$|\.[A-Za-z]*IT$", name))


# ------------------------------------------------------------------ java
def java_graph(root: Path, prefix, force_source):
    dirs = [p for pat in ("**/target/classes", "**/target/test-classes",
                          "**/build/classes/*/main", "**/build/classes/*/test")
            for p in root.glob(pat) if "node_modules" not in p.parts]
    if dirs and shutil.which("jdeps") and not force_source:
        edges = defaultdict(set)
        rx = re.compile(r"^\s+(\S+)\s+->\s+(\S+)")
        for d in dirs:
            out = subprocess.run(["jdeps", "-verbose:class", "-filter:none", str(d)],
                                 capture_output=True, text=True).stdout
            for line in out.splitlines():
                m = rx.match(line)
                if m and not m.group(2).startswith(("java.", "javax.", "jdk.", "sun.")):
                    src, dst = m.group(1).split("$")[0], m.group(2).split("$")[0]
                    if src != dst:
                        edges[src].add(dst)
        mode = f"jdeps over {len(dirs)} compiled dir(s)"
    else:
        edges, mode = java_source_graph(root), "source scan (imports + same-package names); build for jdeps accuracy"
    if prefix:
        edges = {s: {d for d in ds if d.startswith(prefix)} for s, ds in edges.items() if s.startswith(prefix)}
    return edges, mode


def java_source_graph(root: Path):
    classes, info = {}, {}
    for f in files(root, (".java",)):
        t = f.read_text(errors="ignore")
        pkg = (re.search(r"^\s*package\s+([\w.]+)\s*;", t, re.M) or [None, ""])[1]
        fqn = f"{pkg}.{f.stem}" if pkg else f.stem
        classes[fqn] = f
        imports = re.findall(r"^\s*import\s+(?:static\s+)?([\w.]+?)(?:\.\*)?\s*;", t, re.M)
        wild = re.findall(r"^\s*import\s+([\w.]+)\.\*\s*;", t, re.M)
        info[fqn] = (pkg, imports, wild, set(re.findall(r"\b[A-Z]\w*\b", t)))
    by_pkg = defaultdict(set)
    for fqn in classes:
        by_pkg[fqn.rsplit(".", 1)[0] if "." in fqn else ""].add(fqn)
    edges = defaultdict(set)
    for fqn, (pkg, imports, wild, names) in info.items():
        for imp in imports:
            # static imports: strip member name until we hit a known class
            cand = imp
            while cand and cand not in classes and "." in cand:
                cand = cand.rsplit(".", 1)[0]
            if cand in classes and cand != fqn:
                edges[fqn].add(cand)
        for p in [pkg, *wild]:
            for other in by_pkg.get(p, ()):
                if other != fqn and other.rsplit(".", 1)[-1] in names:
                    edges[fqn].add(other)
    return edges


def java_resolve(target, nodes):
    if target in nodes:
        return [target]
    return sorted(n for n in nodes if n.rsplit(".", 1)[-1] == target or n.endswith("." + target))


# ------------------------------------------------------------------ python
def py_graph(root: Path):
    base = root / "src" if (root / "src").is_dir() else root
    mods = {}
    for f in files(root, (".py",)):
        d = f.parent
        if (d / "__init__.py").exists():
            # regular package: name from the top-most package dir (works for src/ layouts and
            # Python projects in sub-folders of a monorepo)
            parts = [] if f.name == "__init__.py" else [f.stem]
            while (d / "__init__.py").exists() and d != root.parent:
                parts.insert(0, d.name)
                d = d.parent
        else:
            rel = f.relative_to(base if base in f.parents else root).with_suffix("")
            parts = list(rel.parts)
            if parts[-1] == "__init__":
                parts = parts[:-1]
        if parts:
            mods.setdefault(".".join(parts), f)
    edges = defaultdict(set)
    for mod, f in mods.items():
        try:
            tree = ast.parse(f.read_text(errors="ignore"))
        except SyntaxError:
            continue
        is_pkg = f.name == "__init__.py"
        for node in ast.walk(tree):
            targets = []
            if isinstance(node, ast.Import):
                targets = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    pkg = mod.split(".") if is_pkg else mod.split(".")[:-1]
                    pkg = pkg[: len(pkg) - (node.level - 1)] if node.level > 1 else pkg
                    basemod = ".".join(pkg + ([node.module] if node.module else []))
                else:
                    basemod = node.module or ""
                targets = [basemod] + [f"{basemod}.{a.name}" for a in node.names]
            for t in targets:
                cand = t
                while cand and cand not in mods:
                    cand = cand.rsplit(".", 1)[0] if "." in cand else ""
                if cand and cand != mod:
                    edges[mod].add(cand)
    return edges, mods


# ------------------------------------------------------------------ js / ts / angular
JS_EXT = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
IMPORT_RX = re.compile(
    r"""(?:import|export)\s[^'";]*?from\s*['"]([^'"]+)['"]|import\s*['"]([^'"]+)['"]|"""
    r"""require\(\s*['"]([^'"]+)['"]\s*\)|import\(\s*['"]([^'"]+)['"]\s*\)""")


def load_tsconfig(root: Path):
    for name in ("tsconfig.json", "tsconfig.base.json"):
        p = root / name
        if p.exists():
            txt = re.sub(r"//[^\n]*|/\*.*?\*/", "", p.read_text(errors="ignore"), flags=re.S)
            txt = re.sub(r",\s*([}\]])", r"\1", txt)
            try:
                co = json.loads(txt).get("compilerOptions", {})
                return root / co.get("baseUrl", "."), co.get("paths", {})
            except json.JSONDecodeError:
                pass
    return root, {}


def js_resolve(spec, src: Path, base: Path, paths):
    cands = []
    if spec.startswith("."):
        cands.append((src.parent / spec))
    else:
        for alias, targets in paths.items():
            a = alias.rstrip("*")
            if spec.startswith(a) if alias.endswith("*") else spec == alias:
                rest = spec[len(a):] if alias.endswith("*") else ""
                cands += [base / t.replace("*", rest) for t in targets]
        if not cands:
            cands.append(base / spec)          # baseUrl-relative import
    for c in cands:
        c = Path(os.path.normpath(c))
        for p in [c, *[c.with_name(c.name + e) for e in JS_EXT], *[c / f"index{e}" for e in JS_EXT]]:
            if p.is_file():
                return p
    return None


def js_graph(root: Path):
    base, paths = load_tsconfig(root)
    srcs = list(files(root, JS_EXT))
    edges = defaultdict(set)
    selectors, comp_templates = {}, defaultdict(list)
    for f in srcs:
        t = f.read_text(errors="ignore")
        for m in IMPORT_RX.finditer(t):
            spec = next(g for g in m.groups() if g)
            r = js_resolve(spec, f, base, paths)
            if r and r != f:
                edges[str(f)].add(str(r))
        # Angular component metadata
        for sel in re.findall(r"selector\s*:\s*['\"]([^'\"]+)['\"]", t):
            for s in sel.split(","):
                s = s.strip()
                if re.fullmatch(r"[a-z][\w-]*", s):
                    selectors[s] = str(f)
                elif re.fullmatch(r"\[[\w-]+\]", s):
                    selectors[s] = str(f)
        for tu in re.findall(r"templateUrl\s*:\s*['\"]([^'\"]+)['\"]", t):
            comp_templates[str(f)].append((f.parent / tu).resolve())
        inline = re.search(r"template\s*:\s*`(.*?)`", t, re.S)
        if inline:
            comp_templates[str(f)].append(inline.group(1))
    if selectors:
        for comp, tpls in comp_templates.items():
            html = "".join(x if isinstance(x, str) else (x.read_text(errors="ignore") if x.is_file() else "")
                           for x in tpls)
            for sel, owner in selectors.items():
                if owner == comp:
                    continue
                if sel.startswith("["):
                    if re.search(r"[\s\[]" + re.escape(sel[1:-1]) + r"\b", html):
                        edges[comp].add(owner)
                elif re.search(r"<" + re.escape(sel) + r"[\s>/]", html):
                    edges[comp].add(owner)
    return edges


# ------------------------------------------------------------------ traversal
def reverse_bfs(edges, seeds, depth):
    rev = defaultdict(set)
    for s, ds in edges.items():
        for d in ds:
            rev[d].add(s)
    seen = {s: 0 for s in seeds}
    q = deque(seeds)
    while q:
        n = q.popleft()
        if seen[n] >= depth:
            continue
        for dep in sorted(rev.get(n, ())):
            if dep not in seen:
                seen[dep] = seen[n] + 1
                q.append(dep)
    return seen


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lang", choices=["java", "python", "js"])
    ap.add_argument("--root", default=".")
    ap.add_argument("--target", required=True)
    ap.add_argument("--depth", type=int, default=4)
    ap.add_argument("--prefix", help="java: only keep classes under this package prefix")
    ap.add_argument("--source", action="store_true", help="java: force source scan")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--edges", action="store_true")
    a = ap.parse_args()
    root = Path(a.root).resolve()

    def show(n):
        return n

    if a.lang == "java":
        edges, mode = java_graph(root, a.prefix, a.source)
        nodes = set(edges) | {d for ds in edges.values() for d in ds}
        seeds = java_resolve(a.target, nodes)
    elif a.lang == "python":
        edges, mods = py_graph(root)
        mode = f"ast import graph over {len(mods)} modules"
        t = a.target
        if t.endswith(".py"):
            tp = (root / t).resolve()
            t = next((m for m, f in mods.items() if f.resolve() == tp), t)
        seeds = [t] if t in mods else sorted(m for m in mods if m.endswith("." + t))
        show = lambda n: f"{n}  ({os.path.relpath(mods[n], root)})" if n in mods else n  # noqa: E731
    else:
        edges = js_graph(root)
        mode = "import graph + tsconfig paths + Angular selectors"
        tp = (root / a.target).resolve()
        seeds = [str(tp)] if tp.is_file() else sorted(
            {n for n in set(edges) | {d for ds in edges.values() for d in ds} if n.endswith(a.target)})
        show = lambda n: os.path.relpath(n, root)  # noqa: E731

    if not seeds:
        sys.exit(f"target '{a.target}' not found in the {a.lang} graph ({mode})")
    hit = reverse_bfs(edges, seeds, a.depth)
    by_d = defaultdict(list)
    for n, d in hit.items():
        by_d[d].append(n)

    if a.json:
        print(json.dumps({"mode": mode, "seeds": [show(s) for s in seeds],
                          "dependents": {d: sorted(show(n) for n in ns) for d, ns in by_d.items() if d},
                          "edge_count": sum(len(v) for v in edges.values())}, indent=2))
        return
    print(f"Mode: {mode}")
    print(f"Seeds: {', '.join(show(s) for s in seeds)}")
    total = sum(len(v) for d, v in by_d.items() if d)
    tests = sum(1 for d, v in by_d.items() if d for n in v if is_test(show(n)))
    print(f"Dependents within depth {a.depth}: {total} ({tests} tests)\n")
    for d in sorted(k for k in by_d if k):
        print(f"Distance {d} ({len(by_d[d])}):")
        for n in sorted(by_d[d], key=show):
            print(f"  {'[test] ' if is_test(show(n)) else ''}{show(n)}")
    if a.edges:
        print("\nDirect edges (dependent -> seed):")
        for s in seeds:
            for n in sorted(by_d.get(1, [])):
                if s in edges.get(n, ()):
                    print(f"  {show(n)} -> {show(s)}")


if __name__ == "__main__":
    main()
