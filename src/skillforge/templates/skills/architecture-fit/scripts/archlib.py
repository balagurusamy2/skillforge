"""Shared helpers for architecture-fit: build the code graph (via impact-analysis/depgraph.py),
map nodes to modules/files, and find cycles. Stdlib only."""
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
for cand in (HERE.parent.parent / "impact-analysis" / "scripts",):
    if cand.is_dir():
        sys.path.insert(0, str(cand))
try:
    import depgraph as dg  # noqa: E402
except ImportError:  # pragma: no cover
    sys.exit("architecture-fit needs the impact-analysis skill next to it (…/skills/impact-analysis/scripts)")

SKIP = dg.SKIP


def language_counts(root: Path) -> dict:
    c = defaultdict(int)
    for f in dg.files(root, (".java", ".kt", ".py", ".ts", ".tsx", ".js", ".jsx")):
        ext = f.suffix
        lang = {".java": "java", ".kt": "java", ".py": "python"}.get(ext, "js")
        if lang == "java" and "/src/test/" in f.as_posix():
            continue
        c[lang] += 1
    return dict(c)


def java_sources(root: Path) -> dict:
    """FQN -> relative file path for main + test sources."""
    out = {}
    for f in dg.files(root, (".java", ".kt")):
        m = re.search(r"^\s*package\s+([\w.]+)", f.read_text(errors="ignore"), re.M)
        fqn = f"{m.group(1)}.{f.stem}" if m else f.stem
        out[fqn] = f.relative_to(root).as_posix()
    return out


def build(lang: str, root: Path):
    """-> (edges {node: set(node)}, node_file {node: relpath}, mode)"""
    if lang == "java":
        edges, mode = dg.java_graph(root, None, False)
        src = java_sources(root)
        return {k: set(v) for k, v in edges.items()}, src, mode
    if lang == "python":
        edges, mods = dg.py_graph(root)
        return {k: set(v) for k, v in edges.items()}, \
            {m: f.relative_to(root).as_posix() for m, f in mods.items()}, "ast import graph"
    raw = dg.js_graph(root)
    rel = lambda p: os.path.relpath(p, root).replace("\\", "/")  # noqa: E731
    edges = defaultdict(set)
    for s, ds in raw.items():
        for d in ds:
            edges[rel(s)].add(rel(d))
    nodes = set(edges) | {d for ds in edges.values() for d in ds} | \
        {rel(str(f)) for f in dg.files(root, dg.JS_EXT)}
    return dict(edges), {n: n for n in nodes}, "import graph"


def module_of(node: str, pattern: str):
    m = re.search(pattern, node)
    return m.group(1) if m else None


def module_graph(edges: dict, pattern: str, extra_nodes=()):
    """Aggregate a node graph to modules. -> ({mod: {mod: [example edges]}}, nodes_per_module)"""
    mg = defaultdict(lambda: defaultdict(list))
    count = defaultdict(int)
    nodes = set(edges) | {d for ds in edges.values() for d in ds} | set(extra_nodes)
    for n in nodes:
        m = module_of(n, pattern)
        if m:
            count[m] += 1
    for s, ds in edges.items():
        ms = module_of(s, pattern)
        if not ms:
            continue
        for d in ds:
            md = module_of(d, pattern)
            if md and md != ms:
                mg[ms][md].append((s, d))
    return mg, dict(count)


def cycles(graph: dict) -> list:
    """Strongly connected components with more than one member (Tarjan, iterative)."""
    index, low, on, stack, out = {}, {}, set(), [], []
    counter = [0]
    nodes = set(graph) | {d for ds in graph.values() for d in ds}
    for start in sorted(nodes):
        if start in index:
            continue
        work = [(start, iter(sorted(graph.get(start, ()))))]
        index[start] = low[start] = counter[0]; counter[0] += 1
        stack.append(start); on.add(start)
        while work:
            v, it = work[-1]
            nxt = next(it, None)
            if nxt is not None:
                if nxt not in index:
                    index[nxt] = low[nxt] = counter[0]; counter[0] += 1
                    stack.append(nxt); on.add(nxt)
                    work.append((nxt, iter(sorted(graph.get(nxt, ())))))
                elif nxt in on:
                    low[v] = min(low[v], index[nxt])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[v])
                if low[v] == index[v]:
                    comp = []
                    while True:
                        w = stack.pop(); on.discard(w); comp.append(w)
                        if w == v:
                            break
                    if len(comp) > 1:
                        out.append(sorted(comp))
    return out


def load_rules(root: Path) -> dict:
    p = root / ".skillforge" / "architecture.json"
    return json.loads(p.read_text()) if p.exists() else {}
