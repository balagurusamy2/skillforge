#!/usr/bin/env python3
"""Detect a repo's tech stack and which tracing tools are available. Stdlib only, read-only.

Usage: python3 detect_stack.py [repo_root] [--json]
"""
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "target", "build", "dist", ".venv", "venv", "env",
             "__pycache__", ".idea", ".vscode", ".gradle", "out", "coverage", ".angular",
             "graphify-out", ".next", "bin", "obj"}
LANG_EXT = {
    ".java": "Java", ".kt": "Kotlin", ".groovy": "Groovy", ".scala": "Scala",
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript",
    ".cjs": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".html": "HTML",
    ".jsp": "JSP", ".sql": "SQL", ".cs": "C#", ".go": "Go", ".rb": "Ruby", ".php": "PHP",
    ".scss": "SCSS", ".xml": "XML", ".yml": "YAML", ".yaml": "YAML", ".sh": "Shell",
    ".c": "C", ".cpp": "C++", ".h": "C/C++ header", ".cbl": "COBOL", ".pls": "PL/SQL",
}
BUILD_FILES = {
    "pom.xml": "Maven", "build.gradle": "Gradle", "build.gradle.kts": "Gradle (Kotlin DSL)",
    "settings.gradle": "Gradle multi-project", "package.json": "npm/yarn/pnpm",
    "angular.json": "Angular CLI", "pyproject.toml": "Python (pyproject)",
    "requirements.txt": "pip requirements", "setup.py": "setuptools", "Pipfile": "Pipenv",
    "manage.py": "Django manage.py", "tsconfig.json": "TypeScript config",
    "Dockerfile": "Docker", "docker-compose.yml": "Docker Compose", "Jenkinsfile": "Jenkins",
    "web.xml": "Java EE web.xml", "go.mod": "Go modules", "*.csproj": ".NET",
}
FRAMEWORK_HINTS = [
    # (file glob, regex, framework)
    ("pom.xml", r"spring-boot", "Spring Boot"), ("pom.xml", r"springframework", "Spring"),
    ("build.gradle*", r"spring-boot|org\.springframework", "Spring / Spring Boot"),
    ("pom.xml", r"hibernate|jakarta\.persistence|javax\.persistence", "JPA / Hibernate"),
    ("pom.xml", r"struts", "Struts"), ("pom.xml", r"kafka", "Kafka"),
    ("package.json", r"\"@angular/core\"", "Angular"), ("package.json", r"\"react\"", "React"),
    ("package.json", r"\"vue\"", "Vue"), ("package.json", r"\"express\"", "Express"),
    ("package.json", r"\"@nestjs/core\"", "NestJS"), ("package.json", r"\"@ngrx/store\"", "NgRx"),
    ("package.json", r"\"next\"", "Next.js"),
    ("pyproject.toml", r"django", "Django"), ("requirements*.txt", r"(?i)django", "Django"),
    ("pyproject.toml", r"fastapi", "FastAPI"), ("requirements*.txt", r"(?i)fastapi", "FastAPI"),
    ("pyproject.toml", r"flask", "Flask"), ("requirements*.txt", r"(?i)flask", "Flask"),
    ("pyproject.toml", r"sqlalchemy", "SQLAlchemy"), ("requirements*.txt", r"(?i)sqlalchemy", "SQLAlchemy"),
    ("pyproject.toml", r"celery", "Celery"), ("requirements*.txt", r"(?i)celery", "Celery"),
]
TOOLS = ["git", "rg", "graphify", "java", "javac", "jdeps", "mvn", "gradle", "node", "npx",
         "tsc", "ng", "python3", "pyright", "pydeps", "madge", "dotnet", "go"]
REFERENCES = {"Java": "java.md", "Kotlin": "java.md", "Python": "python.md",
              "JavaScript": "javascript.md", "TypeScript": "javascript.md"}


def walk(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for f in filenames:
            yield Path(dirpath) / f


def git(root, *args):
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                              text=True, timeout=30).stdout.strip()
    except Exception:
        return ""


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = Path(args[0] if args else ".").resolve()
    langs, builds, lines = Counter(), Counter(), Counter()
    build_paths = {}
    for p in walk(root):
        ext = p.suffix.lower()
        if ext in LANG_EXT:
            langs[LANG_EXT[ext]] += 1
        name = p.name
        for bf, label in BUILD_FILES.items():
            if name == bf or (bf.startswith("*") and name.endswith(bf[1:])):
                builds[label] += 1
                build_paths.setdefault(label, []).append(str(p.relative_to(root)))

    frameworks = set()
    for glob, rx, fw in FRAMEWORK_HINTS:
        for paths in build_paths.values():
            for rel in paths:
                if Path(rel).match(glob):
                    try:
                        if re.search(rx, (root / rel).read_text(errors="ignore")):
                            frameworks.add(fw)
                    except OSError:
                        pass
        # requirements*.txt is not in BUILD_FILES by glob; check directly
        if glob.startswith("requirements"):
            for req in root.glob(glob):
                if re.search(rx, req.read_text(errors="ignore")):
                    frameworks.add(fw)

    tools = {t: bool(shutil.which(t)) for t in TOOLS}

    compiled = [str(p.relative_to(root)) for p in root.glob("**/target/classes")
                if "node_modules" not in p.parts]
    compiled += [str(p.relative_to(root)) for p in root.glob("**/build/classes/*/main")]

    # When did the checkout last change? .git/logs/HEAD is touched by commit, pull/merge,
    # rebase, checkout and reset. A commit's own date is NOT enough: pulled commits are
    # usually dated before your graph was built.
    head_changed = 0.0
    git_dir = git(root, "rev-parse", "--absolute-git-dir")
    if git_dir and Path(git_dir, "logs", "HEAD").exists():
        head_changed = Path(git_dir, "logs", "HEAD").stat().st_mtime
    # uncommitted edits count too
    try:   # not via git(): .strip() would eat the leading status column
        porcelain = subprocess.run(["git", "-C", str(root), "status", "--porcelain"],
                                   capture_output=True, text=True, timeout=60).stdout
    except Exception:
        porcelain = ""
    dirty = [l[3:].split(" -> ")[-1] for l in porcelain.splitlines()
             if len(l) > 3 and not l[3:].startswith(("graphify-out", "target/", "build/"))]
    for rel in dirty[:200]:
        p = root / rel.strip('"')
        if p.is_file():
            head_changed = max(head_changed, p.stat().st_mtime)

    def age_state(path: Path, what: str, fix: str):
        if not path.exists():
            return "missing"
        newest = max((f.stat().st_mtime for f in path.rglob("*") if f.is_file()), default=0)
        if head_changed and newest < head_changed:
            return f"stale ({what} older than your last commit/pull/checkout/edit) - {fix}"
        return "fresh"

    graph_state = age_state(root / "graphify-out", "graph", "rebuild with /graphify .")
    # Feature docs: the graphify commit hook re-parses code only, never Markdown.
    feat_dir = root / "{{FEATURES_DIR}}"
    feat_md = [f for f in feat_dir.rglob("*.md")] if "{{" not in str(feat_dir) and feat_dir.is_dir() else []
    graph_files = [f for f in (root / "graphify-out").rglob("*") if f.is_file()] if (root / "graphify-out").exists() else []
    newest_md = max((f.stat().st_mtime for f in feat_md), default=0)
    newest_graph = max((f.stat().st_mtime for f in graph_files), default=0)
    if not feat_md:
        docs_state = "no feature docs"
    elif not graph_files:
        docs_state = f"{len(feat_md)} feature doc(s), not in a graph (optional: /graphify . --update)"
    elif newest_md > newest_graph:
        docs_state = (f"{len(feat_md)} feature doc(s), changed since the graph was built "
                      f"(optional: /graphify . --update; the commit hook does not index Markdown)")
    else:
        docs_state = f"{len(feat_md)} feature doc(s), graph is newer"
    classes_state = "n/a"
    if compiled:
        stale = [c for c in compiled
                 if age_state(root / c, "classes", "").startswith("stale")]
        classes_state = (f"stale in {len(stale)} dir(s) - rebuild (mvn -q -DskipTests compile "
                         f"/ ./gradlew classes) before jdeps") if stale else "fresh"

    code_langs = [l for l, _ in langs.most_common() if l in REFERENCES]
    refs = sorted({REFERENCES[l] for l in code_langs}) + ["non-code-links.md"]
    result = {
        "root": str(root),
        "commit": git(root, "rev-parse", "--short", "HEAD") or None,
        "languages_by_file_count": dict(langs.most_common()),
        "build_files": {k: build_paths[k][:5] for k in builds},
        "frameworks": sorted(frameworks),
        "compiled_java_classes": compiled[:20],
        "tools_available": [t for t, ok in tools.items() if ok],
        "tools_missing": [t for t, ok in tools.items() if not ok],
        "graphify": graph_state,
        "feature_docs": docs_state,
        "compiled_classes_state": classes_state,
        "read_references": refs,
    }
    if "--json" in sys.argv:
        print(json.dumps(result, indent=2))
        return
    print(f"Repo: {root}  (commit {result['commit']})")
    print("Languages: " + ", ".join(f"{k} {v}" for k, v in langs.most_common(10)))
    print("Build/config: " + ", ".join(f"{k} x{v}" for k, v in builds.items()))
    print("Frameworks: " + (", ".join(result["frameworks"]) or "none detected"))
    if langs.get("Java") or langs.get("Kotlin"):
        print("Compiled classes: " + (f"{', '.join(compiled[:5])} [{classes_state}]" if compiled
              else "none - build first for precise jdeps tracing (fallback: source imports)"))
    print("Tools available: " + ", ".join(result["tools_available"]))
    print("Tools missing:   " + ", ".join(result["tools_missing"]))
    print("Graphify graph:  " + graph_state)
    print("Feature docs:    " + docs_state)
    print("Read references: " + ", ".join(refs))


if __name__ == "__main__":
    main()
