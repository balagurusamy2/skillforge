#!/usr/bin/env python3
"""Architecture fitness functions: executable rules for the code's structure.

  fitness.py init     [--root .] [--force]   propose .skillforge/architecture.json from the current code
  fitness.py check    [--root .] [--base origin/main] [--strict] [--json]
  fitness.py baseline [--root .]             accept today's violations; `check` then fails only on NEW ones
  fitness.py export   archunit|import-linter|dependency-cruiser [--root .]

Rules (.skillforge/architecture.json, one entry per language):
  module_pattern      regex with one group that extracts the module from a node
                      (Java FQN, Python dotted module, JS/TS relative path)
  layers              ordered top -> bottom; a layer may depend on itself and layers BELOW it only
  no_module_cycles    modules must not depend on each other in a cycle
  independent_modules modules matching this regex group must not import each other (e.g. Angular features)
  forbidden           [{from, to, reason}] regexes on nodes
Stdlib only; read-only except init/baseline.
"""
import argparse
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archlib as al  # noqa: E402

RULES = Path(".skillforge") / "architecture.json"
BASELINE = Path(".skillforge") / "fitness-baseline.json"

LAYER_WORDS = {
    "java": [("api", r"controller|web|rest|api|resource|endpoint"),
             ("service", r"service|application|usecase|facade"),
             ("persistence", r"repository|persistence|dao|jpa"),
             ("domain", r"domain|model|entity")],
    "python": [("api", r"api|routers?|views|endpoints|web"),
               ("service", r"services?|usecases?|application"),
               ("persistence", r"repositor(?:y|ies)|crud|dal|db"),
               ("domain", r"models?|domain|entities")],
}


# ---------------------------------------------------------------- init
def common_prefix(names):
    parts = [n.split(".") for n in names]
    out = []
    for seg in zip(*parts):
        if len(set(seg)) == 1:
            out.append(seg[0])
        else:
            break
    return ".".join(out)


def propose(lang, root):
    edges, files, _ = al.build(lang, root)
    nodes = sorted(set(edges) | {d for ds in edges.values() for d in ds} | set(files))
    if lang == "java":
        internal = [n for n in nodes if n in files and "/src/test/" not in files[n]]
        pkgs = sorted({n.rsplit(".", 1)[0] for n in internal if "." in n})
        base = common_prefix(pkgs) if pkgs else ""
        # if every class sits in one module, the "base" swallowed it: back off one segment
        if base and all(p == base or not p.startswith(base + ".") for p in pkgs) and "." in base:
            base = base.rsplit(".", 1)[0]
        rule = {"module_pattern": rf"^{re.escape(base)}\.([^.]+)" if base else r"^([^.]+)"}
        segs = {s for p in pkgs for s in p.split(".")}
    elif lang == "python":
        tops = Counter(n.split(".")[0] for n in nodes if n in files and not n.startswith(("tests", "test")))
        base = tops.most_common(1)[0][0] if tops else ""
        rule = {"module_pattern": rf"^{re.escape(base)}\.([^.]+)" if base else r"^([^.]+)"}
        segs = {s for n in nodes for s in n.split(".")}
    else:
        feats = [n for n in nodes if re.search(r"(^|/)src/app/features/[^/]+/", n)]
        if feats:
            rule = {"module_pattern": r"src/app/(?:features/)?([^/]+)/",
                    "independent_modules": r"src/app/features/([^/]+)/"}
        else:
            rule = {"module_pattern": r"src/app/([^/]+)/"}
        rule["no_module_cycles"] = True
        return rule
    layers = []
    for name, words in LAYER_WORDS[lang]:
        if any(re.fullmatch(words, s) for s in segs):
            sep = r"\." if lang in ("java", "python") else "/"
            layers.append({"name": name, "pattern": rf"(^|{sep})({words})({sep}|$)"})
    if len(layers) >= 2:
        rule["layers"] = layers
    rule["no_module_cycles"] = True
    rule["forbidden"] = []
    return rule


def cmd_init(a):
    root = Path(a.root).resolve()
    p = root / RULES
    if p.exists() and not a.force:
        sys.exit(f"{RULES} exists (use --force to regenerate)")
    counts = al.language_counts(root)
    rules = {"version": 1}
    for lang, n in sorted(counts.items(), key=lambda x: -x[1]):
        if n >= 3:
            rules[lang] = propose(lang, root)
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(rules, indent=2) + "\n")
    print(f"wrote {RULES} for {', '.join(k for k in rules if k != 'version')}. Review it: these rules "
          f"describe the architecture you WANT. Then run `fitness.py check` and, for an existing "
          f"codebase, `fitness.py baseline`.")
    print(json.dumps(rules, indent=2))


# ---------------------------------------------------------------- check
def layer_of(node, layers):
    for i, l in enumerate(layers):
        if re.search(l["pattern"], node):
            return i
    return None


def evaluate(root, rules):
    found = []      # dicts: rule, lang, from, to, detail, file
    for lang, rule in rules.items():
        if lang == "version" or not isinstance(rule, dict):
            continue
        edges, files, mode = al.build(lang, root)
        pat = rule.get("module_pattern")
        internal = (lambda n: al.module_of(n, pat) is not None) if pat else (lambda n: True)
        layers = rule.get("layers", [])
        for s, ds in edges.items():
            if not internal(s):
                continue
            for d in ds:
                if not internal(d):
                    continue
                if layers:
                    ls, ld = layer_of(s, layers), layer_of(d, layers)
                    if ls is not None and ld is not None and ls > ld:
                        found.append({"rule": "layers", "lang": lang, "from": s, "to": d, "file": files.get(s),
                                      "detail": f"{layers[ls]['name']} -> {layers[ld]['name']} (upward)"})
                for fb in rule.get("forbidden", []):
                    if re.search(fb["from"], s) and re.search(fb["to"], d):
                        found.append({"rule": "forbidden", "lang": lang, "from": s, "to": d, "file": files.get(s),
                                      "detail": fb.get("reason", "forbidden dependency")})
                ind = rule.get("independent_modules")
                if ind:
                    ms, md = al.module_of(s, ind), al.module_of(d, ind)
                    if ms and md and ms != md:
                        found.append({"rule": "independent_modules", "lang": lang, "from": s, "to": d,
                                      "file": files.get(s), "detail": f"module {ms} imports module {md}"})
        if rule.get("no_module_cycles") and pat:
            mg, _ = al.module_graph(edges, pat)
            graph = {m: set(t) for m, t in mg.items()}
            for comp in al.cycles(graph):
                ex = []
                for m in comp:
                    for t in comp:
                        if t in mg.get(m, {}):
                            s, d = mg[m][t][0]
                            ex.append(f"{s} -> {d}")
                found.append({"rule": "no_module_cycles", "lang": lang, "from": " <-> ".join(comp), "to": "",
                              "file": None, "detail": "; ".join(ex[:4])})
    return found


def key(v):
    return f"{v['rule']}|{v['lang']}|{v['from']}|{v['to']}"


def changed_files(root, base):
    def git(*a):
        r = subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else ""
    ref = "HEAD"
    if base:
        if not git("rev-parse", "--verify", "--quiet", base + "^{commit}").strip():
            sys.exit(f"base '{base}' not found")
        ref = git("merge-base", "HEAD", base).strip()
    return set(git("diff", "--name-only", ref).split()) | set(git("ls-files", "--others", "--exclude-standard").split())


def cmd_check(a):
    root = Path(a.root).resolve()
    rules = al.load_rules(root)
    if not rules:
        sys.exit(f"no {RULES} — run `fitness.py init` first")
    found = evaluate(root, rules)
    base = json.loads((root / BASELINE).read_text()) if (root / BASELINE).exists() else None
    known = set(base["violations"]) if base else set()
    changed = changed_files(root, a.base)
    for v in found:
        v["new"] = key(v) not in known if base else True
        v["in_your_change"] = bool(v["file"] and v["file"] in changed)
    new = [v for v in found if v["new"]]
    if a.json:
        print(json.dumps({"violations": found, "new": len(new), "baseline": bool(base)}, indent=2))
    else:
        by = defaultdict(list)
        for v in found:
            by[v["rule"]].append(v)
        print(f"Fitness check: {len(found)} violation(s)"
              + (f", {len(new)} new since baseline" if base else " (no baseline: all count as new)"))
        for rule, vs in by.items():
            print(f"\n== {rule} ({len(vs)})")
            for v in sorted(vs, key=lambda x: (not x["in_your_change"], not x["new"], x["from"]))[:40]:
                tag = ("NEW " if v["new"] else "old ") + ("[your change] " if v["in_your_change"] else "")
                arrow = f"{v['from']} -> {v['to']}" if v["to"] else v["from"]
                print(f"  {tag}{arrow}   ({v['detail']})")
        print("\nVerdict:", "FAIL" if new else "PASS")
    if a.strict and new:
        sys.exit(1)


def cmd_baseline(a):
    root = Path(a.root).resolve()
    rules = al.load_rules(root)
    if not rules:
        sys.exit(f"no {RULES} — run `fitness.py init` first")
    found = evaluate(root, rules)
    (root / BASELINE).write_text(json.dumps({"violations": sorted(key(v) for v in found)}, indent=2) + "\n")
    print(f"baseline: {len(found)} existing violation(s) accepted in {BASELINE}. "
          f"Fix them over time; `check` now fails only on new ones.")


# ---------------------------------------------------------------- export
def cmd_export(a):
    root = Path(a.root).resolve()
    rules = al.load_rules(root)
    if not rules:
        sys.exit(f"no {RULES} — run `fitness.py init` first")
    if a.target == "archunit":
        r = rules.get("java") or sys.exit("no java rules")
        base = re.sub(r"^\^|\\\.\(\[\^\.\]\+\)$", "", r["module_pattern"]).replace("\\.", ".")
        lines = ["import com.tngtech.archunit.junit.*;", "import com.tngtech.archunit.lang.ArchRule;",
                 "import static com.tngtech.archunit.library.Architectures.layeredArchitecture;",
                 "import static com.tngtech.archunit.library.dependencies.SlicesRuleDefinition.slices;", "",
                 f'@AnalyzeClasses(packages = "{base}")', "class ArchitectureTest {"]
        layers = r.get("layers", [])
        if layers:
            lines.append("    @ArchTest static final ArchRule layers = layeredArchitecture().consideringOnlyDependenciesInLayers()")
            for l in layers:
                words = re.search(r"\((?:\^\|\\\.)\)\((.*?)\)", l["pattern"]).group(1).split("|")
                lines.append(f'        .layer("{l["name"]}").definedBy({", ".join(chr(34) + ".." + w + ".." + chr(34) for w in words)})')
            for i, l in enumerate(layers):
                above = [x["name"] for x in layers[:i]]
                if not above:
                    lines.append(f'        .whereLayer("{l["name"]}").mayNotBeAccessedByAnyLayer()')
                else:
                    lines.append(f'        .whereLayer("{l["name"]}").mayOnlyBeAccessedByLayers({", ".join(chr(34) + x + chr(34) for x in above)})')
            lines[-1] += ";"
        if r.get("no_module_cycles"):
            lines.append(f'    @ArchTest static final ArchRule noCycles = slices().matching("{base}.(*)..").should().beFreeOfCycles();')
        lines.append("}")
        print("\n".join(lines))
    elif a.target == "import-linter":
        r = rules.get("python") or sys.exit("no python rules")
        base = re.sub(r"^\^|\\\.\(\[\^\.\]\+\)$", "", r["module_pattern"]).replace("\\.", ".")
        out = ["[importlinter]", f"root_package = {base}"]
        if r.get("layers"):
            edges, files, _ = al.build("python", root)
            segs = {n.split(".")[1] for n in files if n.startswith(base + ".") and n.count(".") >= 1}
            out += ["", "[importlinter:contract:layers]", "name = Layers (top to bottom)", "type = layers",
                    "containers =", f"    {base}", "layers ="]
            for l in r["layers"]:
                words = re.search(r"\((?:\^\|\\\.)\)\((.*)\)\(", l["pattern"]).group(1)
                real = sorted(s for s in segs if re.fullmatch(words, s))
                if real:
                    out.append(f"    {' | '.join(real)}")
        print("\n".join(out))
    else:
        r = rules.get("js") or sys.exit("no js rules")
        forb = [{"name": "no-circular", "severity": "error", "from": {}, "to": {"circular": True}}]
        if r.get("independent_modules"):
            forb.append({"name": "features-independent", "severity": "error",
                         "from": {"path": "src/app/features/([^/]+)/"},
                         "to": {"path": "src/app/features/", "pathNot": "src/app/features/$1/"}})
        print("module.exports = " + json.dumps({"forbidden": forb, "options": {"tsConfig": {"fileName": "tsconfig.json"}}}, indent=2) + ";")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("init", cmd_init), ("check", cmd_check), ("baseline", cmd_baseline), ("export", cmd_export)):
        p = sub.add_parser(name)
        p.add_argument("--root", default=".")
        p.set_defaults(fn=fn)
        if name == "init":
            p.add_argument("--force", action="store_true")
        if name == "check":
            p.add_argument("--base")
            p.add_argument("--strict", action="store_true")
            p.add_argument("--json", action="store_true")
        if name == "export":
            p.add_argument("target", choices=["archunit", "import-linter", "dependency-cruiser"])
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
