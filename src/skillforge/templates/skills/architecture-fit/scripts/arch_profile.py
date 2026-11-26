#!/usr/bin/env python3
"""Profile the CURRENT architecture: deployables, modules, layering style, module coupling and cycles,
datastores, integrations and ADRs. Uses .skillforge/architecture.json if present, else proposes rules.

Usage: arch_profile.py [--root .] [--json] [--out docs/architecture/profile.md]
Stdlib only, read-only (except --out).
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archlib as al  # noqa: E402
import fitness  # noqa: E402

STORES = {
    "PostgreSQL": r"jdbc:postgresql|postgres(ql)?://|psycopg|asyncpg", "Oracle": r"jdbc:oracle|oracledb|cx_oracle",
    "MySQL/MariaDB": r"jdbc:(mysql|mariadb)|mysql://|pymysql", "SQL Server": r"jdbc:sqlserver|mssql",
    "MongoDB": r"mongodb(\+srv)?://|spring\.data\.mongodb|pymongo|motor", "Redis": r"redis://|spring\.(data\.)?redis|\bredis\b",
    "Kafka": r"kafka|bootstrap[-_.]servers", "RabbitMQ": r"rabbitmq|amqp://", "Elasticsearch": r"elasticsearch|opensearch",
    "S3/Blob": r"\bs3\b|s3://|blob\.core\.windows|azure-storage", "SFTP/FTP": r"\bsftp\b|ftp://", "H2 (in-memory)": r"jdbc:h2",
}
CLIENTS = r"RestTemplate|RestClient|WebClient|@FeignClient|KafkaTemplate|@KafkaListener|JmsTemplate|@JmsListener|" \
          r"RabbitTemplate|requests\.(get|post|put)|httpx\.|aiohttp|HttpClient|axios|fetch\("
CONFIG_GLOBS = ["**/application*.yml", "**/application*.yaml", "**/application*.properties", "**/*.env.example",
                "**/.env.example", "**/settings*.py", "**/docker-compose*.yml", "**/environment*.ts", "**/config*.py"]


def scan_text(root, globs, limit=400):
    out = []
    for g in globs:
        for f in root.glob(g):
            if any(p in al.SKIP for p in f.parts) or not f.is_file():
                continue
            out.append((f, f.read_text(errors="ignore")))
            if len(out) >= limit:
                return out
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    root = Path(a.root).resolve()

    rules = al.load_rules(root)
    counts = al.language_counts(root)
    langs = [l for l, n in sorted(counts.items(), key=lambda x: -x[1]) if n >= 3]
    profile = {"root": str(root), "languages": counts, "rules_source": "architecture.json" if rules else "proposed",
               "deployables": [], "languages_detail": {}, "datastores": [], "integrations": {}, "adrs": []}

    # deployables
    for pat, kind in (("**/Dockerfile", "container"), ("**/Chart.yaml", "helm chart"), ("**/pom.xml", "maven"),
                      ("**/build.gradle*", "gradle"), ("**/package.json", "npm"), ("**/pyproject.toml", "python")):
        for f in root.glob(pat):
            if any(p in al.SKIP for p in f.relative_to(root).parts):
                continue
            profile["deployables"].append({"kind": kind, "path": f.parent.relative_to(root).as_posix() or "."})
    for f in root.glob("**/*.y*ml"):
        if any(p in al.SKIP for p in f.relative_to(root).parts):
            continue
        t = f.read_text(errors="ignore")
        if re.search(r"^kind:\s*(Deployment|StatefulSet|CronJob)", t, re.M):
            profile["deployables"].append({"kind": "k8s workload", "path": f.relative_to(root).as_posix()})

    # per language: modules, layering, coupling, cycles
    for lang in langs:
        rule = rules.get(lang) or fitness.propose(lang, root)
        edges, files, mode = al.build(lang, root)
        pat = rule["module_pattern"]
        mg, sizes = al.module_graph(edges, pat, files.keys())
        graph = {m: set(t) for m, t in mg.items()}
        fan_in = Counter(t for m in graph for t in graph[m])
        layers = [l["name"] for l in rule.get("layers", [])]
        # layering style: are layer words directly under the module level (by layer) or inside modules (by feature)?
        style = "unknown"
        if lang in ("java", "python") and layers:
            mods = set(sizes)
            layer_words = {w for _, ws in fitness.LAYER_WORDS[lang] for w in re.findall(r"[a-z]+", ws)}
            by_layer = sum(1 for m in mods if m in layer_words)
            style = "layered by technical layer" if by_layer >= max(1, len(mods) // 2) else "package by feature (layers inside modules)"
            if any(re.search(r"(^|\.)(adapter|adapters|port|ports)(\.|$)", n) for n in files):
                style = "hexagonal / ports and adapters"
        elif lang == "js":
            style = "feature folders" if rule.get("independent_modules") else "folder-based"
        profile["languages_detail"][lang] = {
            "graph": mode, "module_pattern": pat, "modules": dict(sorted(sizes.items(), key=lambda x: -x[1])),
            "layers": layers, "style": style,
            "module_dependencies": {m: sorted(t) for m, t in sorted(graph.items())},
            "fan_in": dict(fan_in.most_common()), "cycles": al.cycles(graph),
        }

    # datastores and integrations
    blob = "\n".join(t for _, t in scan_text(root, CONFIG_GLOBS))
    profile["datastores"] = [name for name, rx in STORES.items() if re.search(rx, blob, re.I)]
    hits = Counter()
    for f in al.dg.files(root, (".java", ".kt", ".py", ".ts", ".js")):
        if "/test" in f.as_posix().lower():
            continue
        for m in re.finditer(CLIENTS, f.read_text(errors="ignore")):
            hits[m.group(0).split("(")[0].rstrip(".")] += 1
    profile["integrations"] = dict(hits.most_common())
    for f in sorted((root / "docs" / "adr").glob("*.md")) if (root / "docs" / "adr").is_dir() else []:
        title = next((l.lstrip("# ").strip() for l in f.read_text(errors="ignore").splitlines() if l.startswith("#")), f.stem)
        profile["adrs"].append(f"{f.name}: {title}")

    if a.json:
        print(json.dumps(profile, indent=2))
        return
    md = [f"# Architecture profile\n", f"Languages (source files): " + ", ".join(f"{k} {v}" for k, v in counts.items()),
          f"Rules: {profile['rules_source']} (`.skillforge/architecture.json`)\n", "## Deployables"]
    md += [f"- {d['kind']}: `{d['path']}`" for d in profile["deployables"]] or ["- none found"]
    for lang, d in profile["languages_detail"].items():
        md += [f"\n## {lang}: {d['style']}", f"Module pattern `{d['module_pattern']}`; layers: {', '.join(d['layers']) or 'none detected'}",
               "", "| Module | Nodes | Depends on | Used by (fan-in) |", "| --- | --- | --- | --- |"]
        for m, n in d["modules"].items():
            md.append(f"| {m} | {n} | {', '.join(d['module_dependencies'].get(m, [])) or '-'} | {d['fan_in'].get(m, 0)} |")
        md.append("\nModule cycles: " + ("; ".join(" <-> ".join(c) for c in d["cycles"]) or "none"))
    md += ["\n## Datastores and messaging", ", ".join(profile["datastores"]) or "none found in config",
           "\n## Integration clients (call sites)", ", ".join(f"{k} {v}" for k, v in profile["integrations"].items()) or "none found",
           "\n## ADRs"] + ([f"- {x}" for x in profile["adrs"]] or ["- none"])
    text = "\n".join(md) + "\n"
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text)
        (Path(a.out).with_suffix(".json")).write_text(json.dumps(profile, indent=2))
        print(f"wrote {a.out} and {Path(a.out).with_suffix('.json')}")
    print(text)


if __name__ == "__main__":
    main()
