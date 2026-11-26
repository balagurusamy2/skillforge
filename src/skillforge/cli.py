"""skillforge — install and update the team's AI setup for Claude Code and GitHub Copilot.

Usage:
    skillforge init   [--tools claude,copilot] [--profiles auto|java,python,angular]
                      [--skills-location auto|claude|github] [--dry-run]
    skillforge update [--force] [--dry-run]
    skillforge status
    skillforge list
    skillforge add <owner/repo | git-url | path> [--skill NAME] [--ref REF] [--yes]
    skillforge remove <skill-name>
    skillforge new-skill <name> "<description>"
    skillforge new-spec "<feature title>"
    skillforge run <skill>/<script>.py [args]     # run a skill script (no python3 needed)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from importlib import resources
from pathlib import Path

from . import __version__

TEMPLATES = resources.files("skillforge") / "templates"
STATE_DIR = ".skillforge"
CONFIG = f"{STATE_DIR}/config.json"
LOCK = f"{STATE_DIR}/lock.json"
VENDOR = f"{STATE_DIR}/skills"      # team-local and vendored skills (source of truth)
ALL_TOOLS = ("claude", "copilot")


# ---------------------------------------------------------------- helpers
def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def split_frontmatter(text: str) -> tuple[dict, str]:
    """Tiny YAML-subset parser (key: value, key: [a, b]) so we stay stdlib-only."""
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        return {}, text
    meta: dict = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        v = v.strip()
        if v.startswith("[") and v.endswith("]"):
            meta[k.strip()] = [x.strip().strip("'\"") for x in v[1:-1].split(",") if x.strip()]
        else:
            meta[k.strip()] = v.strip("'\"")
    return meta, m.group(2)


def frontmatter(meta: dict) -> str:
    lines = []
    for k, v in meta.items():
        if isinstance(v, list):
            v = "[" + ", ".join(f"'{x}'" for x in v) + "]"
        elif re.search(r"^[*&!|>%@`'\"\[{]|: | #", v):
            v = "'" + v.replace("'", "''") + "'"     # keep YAML valid (e.g. globs)
        lines.append(f"{k}: {v}")
    return "---\n" + "\n".join(lines) + "\n---\n"


def read_tpl(*parts: str) -> str:
    return TEMPLATES.joinpath(*parts).read_text(encoding="utf-8")


def iter_dir(*parts: str):
    d = TEMPLATES.joinpath(*parts)
    return sorted(d.iterdir(), key=lambda p: p.name) if d.is_dir() else []


# ---------------------------------------------------------------- render
def skill_dirs(tools: list[str], location: str) -> list[str]:
    """Where skills are written.
    auto   : Copilot -> .github/skills, Claude -> .claude/skills (both tools -> both folders)
    claude : .claude/skills only (Copilot reads it too; no duplicate entries in VS Code)
    github : .github/skills only (Claude Code will NOT see the skills)"""
    if location == "claude":
        return [".claude/skills"]
    if location == "github":
        return [".github/skills"]
    dirs = []
    if "copilot" in tools:
        dirs.append(".github/skills")
    if "claude" in tools:
        dirs.append(".claude/skills")
    return dirs


def skill_sources(profiles: list[str], root: Path | None = None):
    """Yield (skill_name, {relpath: text}) for core, stack (per profile) and vendored skills."""
    def collect(base):
        files = {}
        for f in sorted(base.rglob("*"), key=lambda p: str(p)):
            if f.is_file() and "__pycache__" not in f.parts and f.suffix not in (".pyc", ".pyo") \
                    and f.name != "SOURCE.json":
                files[f.relative_to(base).as_posix()] = f.read_text(encoding="utf-8")
        return files
    for s in iter_dir("skills"):
        yield s.name, collect(s), "core"
    for p in profiles:
        for s in iter_dir("stack", p):
            yield s.name, collect(s), f"stack:{p}"
    if root:
        vend = root / VENDOR
        for s in sorted(vend.iterdir()) if vend.is_dir() else []:
            src = load_json(s / "SOURCE.json", {})
            if s.is_dir() and src.get("approved"):
                yield s.name, collect(s), f"vendor:{src.get('source', '?')}"


def render(tools: list[str], profiles: list[str], location: str = "auto",
           root: Path | None = None) -> dict[str, str]:
    """Return {relative_path: content} for everything Skillforge owns."""
    out: dict[str, str] = {}
    sdirs = skill_dirs(tools, location)
    primary = sdirs[-1] if sdirs else ".claude/skills"   # path skills use to reach each other

    def fix_paths(text: str) -> str:
        return text.replace(".claude/skills/", primary + "/") if ".claude/skills" not in sdirs else text

    # 1. Always-on rules: AGENTS.md is the shared source; tool files point at it.
    out["AGENTS.md"] = fix_paths(read_tpl("core", "AGENTS.md")).replace(
        "{{SKILLS_DIRS}}", ", ".join(f"`{d}/`" for d in sdirs))
    if "claude" in tools:
        out["CLAUDE.md"] = read_tpl("core", "CLAUDE.md")
    if "copilot" in tools:
        out[".github/copilot-instructions.md"] = read_tpl("core", "copilot-instructions.md").replace(
            "{{SKILLS_DIR}}", ".github/skills" if ".github/skills" in sdirs else sdirs[0])

    # 2. Path-scoped rules per profile (java, python, ...)
    for p in profiles:
        meta, body = split_frontmatter(read_tpl("rules", f"{p}.md"))
        globs = meta.get("applyTo", "**")
        if "claude" in tools:
            paths = [g.strip() for g in globs.split(",")] if "," in globs else globs
            out[f".claude/rules/{p}.md"] = frontmatter({"paths": paths}) + body
        if "copilot" in tools:
            out[f".github/instructions/{p}.instructions.md"] = (
                frontmatter({"applyTo": globs}) + body)

    # 3. Skills (open Agent Skills format): core + stack skills for the selected profiles
    #    + approved vendored skills, written to every skills folder for the chosen tools.
    for name, files, _origin in skill_sources(profiles, root):
        for rel, text in files.items():
            for d in sdirs:
                out[f"{d}/{name}/{rel}"] = fix_paths(text)

    # 4. Agents: neutral source -> Claude subagent / Copilot custom agent.
    for a in iter_dir("agents"):
        meta, body = split_frontmatter(a.read_text(encoding="utf-8"))
        name = meta["name"]
        if "claude" in tools:
            cm = {"name": name, "description": meta["description"]}
            if meta.get("claude_tools"):
                cm["tools"] = ", ".join(meta["claude_tools"])
            out[f".claude/agents/{name}.md"] = frontmatter(cm) + body
        if "copilot" in tools:
            gm = {"name": name, "description": meta["description"]}
            if meta.get("copilot_tools"):
                gm["tools"] = meta["copilot_tools"]
            out[f".github/agents/{name}.agent.md"] = frontmatter(gm) + body

    # 5. MCP servers: neutral list -> both config shapes.
    servers = json.loads(read_tpl("mcp", "servers.json"))["servers"]
    if "claude" in tools:
        out[".mcp.json"] = json.dumps({"mcpServers": servers}, indent=2) + "\n"
    if "copilot" in tools:
        out[".vscode/mcp.json"] = json.dumps({"servers": servers}, indent=2) + "\n"

    # 6. Claude hooks (format/test after edits). Copilot relies on CI instead.
    if "claude" in tools:
        out[".claude/settings.json"] = read_tpl("core", "claude-settings.json")
    return out


# ---------------------------------------------------------------- sync
def load_json(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def sync(root: Path, tools, profiles, force=False, dry=False, location="auto") -> int:
    lock = load_json(root / LOCK, {"files": {}})
    old_hashes: dict = lock.get("files", {})
    new_hashes: dict = {}
    wrote = kept = 0

    for rel, content in render(tools, profiles, location, root).items():
        dest = root / rel
        new_hashes[rel] = sha(content)
        if dest.exists():
            current = dest.read_text(encoding="utf-8")
            if current == content:
                continue
            locally_edited = old_hashes.get(rel) != sha(current)
            if locally_edited and not force:
                # Never clobber a team's edits: drop the new version beside it.
                side = dest.with_name(dest.name + ".skillforge-new")
                print(f"  keep   {rel}  (edited locally -> new version at {side.name})")
                if not dry:
                    side.write_text(content, encoding="utf-8")
                kept += 1
                continue
        print(f"  write  {rel}")
        if not dry:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
        wrote += 1

    # Files Skillforge used to own but no longer ships.
    for rel in sorted(set(old_hashes) - set(new_hashes)):
        p = root / rel
        if p.exists() and sha(p.read_text(encoding="utf-8")) == old_hashes[rel]:
            print(f"  remove {rel}  (dropped from skillforge)")
            if not dry:
                p.unlink()
                parent = p.parent      # tidy now-empty folders (e.g. a removed skill)
                while parent != root and parent.is_dir() and not any(parent.iterdir()):
                    parent.rmdir()
                    parent = parent.parent

    if not dry:
        (root / STATE_DIR).mkdir(exist_ok=True)
        (root / LOCK).write_text(json.dumps(
            {"version": __version__, "files": new_hashes}, indent=2) + "\n")
        (root / CONFIG).write_text(json.dumps(
            {"tools": tools, "profiles": profiles, "skills_location": location}, indent=2) + "\n")
    print(f"\n{'[dry-run] ' if dry else ''}{wrote} written, {kept} kept "
          f"(skillforge {__version__})")
    return 0


# ---------------------------------------------------------------- commands
def csv(v: str) -> list[str]:
    return [x.strip() for x in v.split(",") if x.strip()]


DETECT_SKIP = {".git", "node_modules", "target", "build", "dist", ".venv", "venv", "env",
               "__pycache__", ".angular", ".gradle", ".idea", "out", "coverage"}


def available_profiles() -> list[str]:
    return sorted(p.name[:-3] for p in iter_dir("rules"))


def detect_profiles(root: Path) -> list[str]:
    """Guess stack profiles from build files and source counts (depth <= 6)."""
    counts = {"java": 0, "python": 0}
    found = set()
    for dp, dn, fn in os.walk(root):
        rel = Path(dp).relative_to(root).parts
        dn[:] = [d for d in dn if d not in DETECT_SKIP and not d.startswith(".")] if len(rel) < 6 else []
        names = set(fn)
        if names & {"pom.xml", "build.gradle", "build.gradle.kts"}:
            found.add("java")
        if names & {"pyproject.toml", "requirements.txt", "setup.py", "Pipfile"}:
            found.add("python")
        if "angular.json" in names:
            found.add("angular")
        counts["java"] += sum(f.endswith((".java", ".kt")) for f in fn)
        counts["python"] += sum(f.endswith(".py") for f in fn)
    for k, n in counts.items():
        if n >= 5:
            found.add(k)
    return sorted(found & set(available_profiles()))


def need_cfg(root: Path) -> dict:
    cfg = load_json(root / CONFIG, None)
    if not cfg:
        sys.exit("no .skillforge/config.json here — run `skillforge init` first")
    cfg.setdefault("skills_location", "auto")
    return cfg


def resync(root: Path, cfg: dict, force=False, dry=False) -> int:
    return sync(root, cfg["tools"], cfg["profiles"], force, dry, cfg["skills_location"])


def cmd_init(a):
    root = Path.cwd()
    tools = csv(a.tools)
    bad = set(tools) - set(ALL_TOOLS)
    if bad:
        sys.exit(f"unknown tool(s): {', '.join(bad)}")
    if a.profiles == "auto":
        profiles = detect_profiles(root)
        print(f"detected profiles: {', '.join(profiles) or 'none (generic skills only)'}")
    else:
        profiles = [] if a.profiles == "none" else csv(a.profiles)
        unknown = set(profiles) - set(available_profiles())
        if unknown:
            sys.exit(f"unknown profile(s) {', '.join(sorted(unknown))}; available: "
                     f"{', '.join(available_profiles())}")
    if a.skills_location == "github" and "claude" in tools:
        print("warning: Claude Code only reads .claude/skills — with --skills-location github "
              "Claude will not see the skills")
    dirs = skill_dirs(tools, a.skills_location)
    print(f"skills -> {', '.join(dirs)}")
    if len(dirs) > 1:
        print("note: VS Code lists a skill once per folder, so each skill shows twice in "
              "Copilot's Skills page. Use --skills-location claude for a single copy.")
    return sync(root, tools, profiles, a.force, a.dry_run, a.skills_location)


def cmd_update(a):
    root = Path.cwd()
    return resync(root, need_cfg(root), a.force, a.dry_run)


def vendor_hashes(d: Path) -> dict:
    return {f.relative_to(d).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(d.rglob("*")) if f.is_file() and f.name != "SOURCE.json"}


def cmd_status(a):
    root = Path.cwd()
    lock = load_json(root / LOCK, None)
    if not lock:
        sys.exit("not initialised")
    cfg = need_cfg(root)
    print(f"installed skillforge {lock['version']}, CLI {__version__}; tools={','.join(cfg['tools'])} "
          f"profiles={','.join(cfg['profiles']) or '-'} skills -> "
          f"{', '.join(skill_dirs(cfg['tools'], cfg['skills_location']))}")
    issues = 0
    for rel, h in sorted(lock["files"].items()):
        p = root / rel
        state = "missing" if not p.exists() else (
            "ok" if sha(p.read_text(encoding='utf-8')) == h else "edited")
        if state != "ok":
            issues += 1
            print(f"  {state:8} {rel}")
    vend = root / VENDOR
    for d in sorted(vend.iterdir()) if vend.is_dir() else []:
        src = load_json(d / "SOURCE.json", {})
        if not src.get("approved"):
            issues += 1
            print(f"  pending  {VENDOR}/{d.name}  (not approved: review it, then `skillforge approve {d.name}`)")
        elif src.get("source") != "local" and src.get("files") and vendor_hashes(d) != src["files"]:
            issues += 1
            print(f"  changed  {VENDOR}/{d.name}  (differs from {src.get('source')}@{src.get('commit', '')[:8]})")
    if not issues:
        print("  everything in sync")
    return 0


def cmd_list(a):
    root = Path.cwd()
    cfg = load_json(root / CONFIG, {}) or {}
    profiles = cfg.get("profiles", [])

    def show(title, items):
        print(title)
        for name, desc, tag in items:
            print(f"  {name:24} {tag:18} {desc[:70]}")

    core = []
    for s in iter_dir("skills"):
        meta, _ = split_frontmatter(s.joinpath("SKILL.md").read_text(encoding="utf-8"))
        core.append((meta["name"], meta["description"], "core"))
    show("Skills:", core)
    stack = []
    for p in available_profiles():
        for s in iter_dir("stack", p):
            meta, _ = split_frontmatter(s.joinpath("SKILL.md").read_text(encoding="utf-8"))
            stack.append((meta["name"], meta["description"],
                          f"{p}{' (installed)' if p in profiles else ''}"))
    show("Stack skills (by profile):", stack)
    vend = root / VENDOR
    extra = []
    for d in sorted(vend.iterdir()) if vend.is_dir() else []:
        src = load_json(d / "SOURCE.json", {})
        meta, _ = split_frontmatter((d / "SKILL.md").read_text(encoding="utf-8")) if (d / "SKILL.md").exists() else ({}, "")
        tag = "local" if src.get("source") == "local" else ("vendored" if src.get("approved") else "PENDING REVIEW")
        extra.append((d.name, meta.get("description", ""), tag))
    if extra:
        show("Team / vendored skills (.skillforge/skills):", extra)
    print("Agents:")
    for f in iter_dir("agents"):
        meta, _ = split_frontmatter(f.read_text(encoding="utf-8"))
        print(f"  {meta['name']:24} {meta['description'][:80]}")
    print("Profiles:", ", ".join(available_profiles()))
    return 0


def builtin_skill_names() -> set:
    names = {s.name for s in iter_dir("skills")}
    for p in available_profiles():
        names |= {s.name for s in iter_dir("stack", p)}
    return names


def cmd_new_skill(a):
    root = Path.cwd()
    cfg = need_cfg(root)
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", a.name):
        sys.exit("skill names are lowercase-with-hyphens")
    if a.name in builtin_skill_names():
        sys.exit(f"'{a.name}' is a built-in skill name; pick another")
    d = root / VENDOR / a.name
    if d.exists():
        sys.exit(f"{d} exists")
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(
        frontmatter({"name": a.name, "description": a.description})
        + f"\n# {a.name}\n\n## When to use\n\n## Steps\n1. \n\n## Output\n",
        encoding="utf-8")
    (d / "SOURCE.json").write_text(json.dumps({"source": "local", "approved": True}, indent=2) + "\n")
    print(f"created {VENDOR}/{a.name}/SKILL.md — edit it THERE, then run `skillforge update` "
          f"to copy it into the skills folders")
    return resync(root, cfg)


SCRIPT_EXT = (".sh", ".bash", ".py", ".js", ".mjs", ".ts", ".ps1", ".bat", ".cmd", ".rb", ".pl")
RISKY = re.compile(r"curl\s|wget\s|Invoke-WebRequest|Invoke-Expression|iwr\s|\beval\b|os\.system|"
                   r"subprocess|child_process|rm\s+-rf|base64\s+-d|https?://[^\s)\"']+", re.I)


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"failed: {' '.join(cmd)}\n{r.stderr.strip()}")
    return r.stdout.strip()


def cmd_add(a):
    """Vendor an external skill: copy it into .skillforge/skills/<name>/, pinned to a commit,
    scan it, and install it only after approval."""
    root = Path.cwd()
    cfg = need_cfg(root)
    tmp = Path(tempfile.mkdtemp(prefix="skillforge-add-"))
    src, ref, subpath = a.source, a.ref, None
    try:
        if Path(src).exists():
            repo, commit, url = Path(src).resolve(), "local-path", str(Path(src).resolve())
        else:
            m = re.match(r"https://github\.com/([^/]+/[^/]+?)(?:\.git)?/tree/([^/]+)/(.+)$", src)
            if m:
                url, ref, subpath = f"https://github.com/{m.group(1)}.git", ref or m.group(2), m.group(3)
            elif re.match(r"^(https?://|git@|ssh://)", src):
                url = src
            elif re.fullmatch(r"[\w.-]+/[\w.-]+", src):
                url = f"https://github.com/{src}.git"
            else:
                sys.exit(f"don't understand source '{src}' (use owner/repo, a git URL, or a local path)")
            repo = tmp / "repo"
            if ref and re.fullmatch(r"[0-9a-f]{7,40}", ref):
                run(["git", "init", "-q", str(repo)])
                run(["git", "-C", str(repo), "fetch", "-q", "--depth", "1", url, ref])
                run(["git", "-C", str(repo), "checkout", "-q", "FETCH_HEAD"])
            else:
                run(["git", "clone", "-q", "--depth", "1", *(["--branch", ref] if ref else []), url, str(repo)])
            commit = run(["git", "-C", str(repo), "rev-parse", "HEAD"])

        found = []
        for sk in sorted(repo.rglob("SKILL.md")):
            if ".git" in sk.parts or len(sk.relative_to(repo).parts) > 6:
                continue
            meta, _ = split_frontmatter(sk.read_text(encoding="utf-8", errors="ignore"))
            found.append((meta.get("name") or sk.parent.name, sk.parent))
        if subpath:
            found = [f for f in found if f[1].relative_to(repo).as_posix().startswith(subpath.strip("/"))]
        if a.skill:
            found = [f for f in found if a.skill in (f[0], f[1].name)]
        if not found:
            sys.exit("no matching SKILL.md found")
        if len(found) > 1:
            print(f"{len(found)} skills in {src}; pick one with --skill:")
            for n, d in found:
                print(f"  {n:30} {d.relative_to(repo).as_posix()}")
            return 1
        name, sdir = found[0]
        name = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")
        if name in builtin_skill_names():
            sys.exit(f"'{name}' clashes with a built-in Skillforge skill")
        dest = root / VENDOR / name
        if dest.exists():
            if not a.force:
                sys.exit(f"{VENDOR}/{name} exists — use --force to replace it with this version")
            shutil.rmtree(dest)
        shutil.copytree(sdir, dest, ignore=shutil.ignore_patterns(".git", "__pycache__"))

        scripts, risky = [], []
        for f in sorted(dest.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(dest).as_posix()
            if f.suffix.lower() in SCRIPT_EXT:
                scripts.append(rel)
            try:
                for i, line in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                    if RISKY.search(line):
                        risky.append(f"{rel}:{i}: {line.strip()[:100]}")
            except OSError:
                pass
        approved = bool(a.yes) or (not scripts and not risky)
        source = {"source": src, "url": url, "ref": ref, "commit": commit,
                  "path": sdir.relative_to(repo).as_posix(), "added": time.strftime("%Y-%m-%d"),
                  "approved": approved, "scripts": scripts, "findings": risky[:50],
                  "files": vendor_hashes(dest)}
        (dest / "SOURCE.json").write_text(json.dumps(source, indent=2) + "\n")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"vendored {name} from {src} @ {str(commit)[:12]} into {VENDOR}/{name}/")
    print(f"  files: {len(source['files'])}, scripts: {len(scripts)}, findings: {len(risky)}")
    for s in scripts:
        print(f"  script   {s}")
    for r in risky[:20]:
        print(f"  finding  {r}")
    if not approved:
        print(f"\nNOT installed yet: it contains scripts or network/shell calls. Review "
              f"{VENDOR}/{name}/, then run `skillforge approve {name}`.")
        return 0
    return resync(root, cfg)


def cmd_approve(a):
    root = Path.cwd()
    cfg = need_cfg(root)
    sj = root / VENDOR / a.name / "SOURCE.json"
    if not sj.exists():
        sys.exit(f"{VENDOR}/{a.name} not found")
    src = load_json(sj, {})
    src["approved"] = True
    src["approved_on"] = time.strftime("%Y-%m-%d")
    src["files"] = vendor_hashes(sj.parent)
    sj.write_text(json.dumps(src, indent=2) + "\n")
    print(f"approved {a.name}")
    return resync(root, cfg)


def cmd_remove(a):
    root = Path.cwd()
    cfg = need_cfg(root)
    d = root / VENDOR / a.name
    if not d.exists():
        sys.exit(f"{VENDOR}/{a.name} not found (built-in skills are removed by changing profiles)")
    shutil.rmtree(d)
    print(f"removed {VENDOR}/{a.name}")
    return resync(root, cfg)


def cmd_run(a):
    """Run a skill script with Skillforge's own Python: works on Windows without `python3`.
    Accepts a path, or a shorthand like impact-analysis/changes.py."""
    root = Path.cwd()
    cand = [Path(a.script)]
    if not cand[0].is_file():
        skill, _, rest = a.script.replace("\\", "/").partition("/")
        cfg = load_json(root / CONFIG, {}) or {}
        dirs = skill_dirs(cfg.get("tools", list(ALL_TOOLS)), cfg.get("skills_location", "auto")) \
            + [".claude/skills", ".github/skills"]
        for d in dirs:
            cand += [root / d / skill / "scripts" / rest, root / d / skill / rest]
    script = next((c for c in cand if c.is_file()), None)
    if not script:
        sys.exit(f"script not found: {a.script} (try e.g. `skillforge run impact-analysis/changes.py`)")
    args = a.args[1:] if a.args[:1] == ["--"] else a.args
    return subprocess.run([sys.executable, str(script), *args]).returncode


def cmd_new_spec(a):
    """Create specs/NNN-<slug>/ with spec, plan and tasks templates (Spec Kit-compatible layout)."""
    slug = re.sub(r"[^a-z0-9]+", "-", a.title.lower()).strip("-")[:50] or "feature"
    specs = Path.cwd() / "specs"
    nums = [int(m.group(1)) for p in specs.glob("*") if p.is_dir()
            and (m := re.match(r"(\d{3})-", p.name))] if specs.exists() else []
    num = f"{(max(nums) + 1) if nums else 1:03d}"
    d = specs / f"{num}-{slug}"
    d.mkdir(parents=True)
    for skill, name in (("spec", "spec"), ("plan", "plan"), ("tasks", "tasks")):
        t = read_tpl("skills", skill, f"{name}-template.md")
        t = t.replace("<Feature title>", a.title).replace("NNN-<slug>", f"{num}-{slug}")
        (d / f"{name}.md").write_text(t, encoding="utf-8")
    print(f"created {d.relative_to(Path.cwd())}/ (spec.md, plan.md, tasks.md)")
    print("next: fill spec.md with the `spec` skill, e.g. /spec in Claude Code or Copilot")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="skillforge", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="install Skillforge into this repo")
    p.add_argument("--tools", default="claude,copilot")
    p.add_argument("--profiles", default="auto", help="auto (detect), none, or e.g. java,python,angular")
    p.add_argument("--skills-location", default="auto", choices=["auto", "claude", "github"])
    p.add_argument("--force", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("update", help="re-sync after `uv tool upgrade skillforge` or skill changes")
    p.add_argument("--force", action="store_true", help="overwrite local edits")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_update)

    sub.add_parser("status", help="show edited/missing files and unapproved skills").set_defaults(fn=cmd_status)
    sub.add_parser("list", help="list skills, agents, profiles").set_defaults(fn=cmd_list)

    p = sub.add_parser("add", help="vendor an external skill (GitHub, git URL or path), pinned and reviewed")
    p.add_argument("source", help="owner/repo, https://github.com/o/r/tree/<ref>/<path>, git URL or local path")
    p.add_argument("--skill", help="skill name when the source has several")
    p.add_argument("--ref", help="branch, tag or commit to pin")
    p.add_argument("--yes", action="store_true", help="approve even if it has scripts (after reviewing)")
    p.add_argument("--force", action="store_true", help="replace an already vendored version")
    p.set_defaults(fn=cmd_add)

    p = sub.add_parser("approve", help="approve a reviewed vendored skill and install it")
    p.add_argument("name")
    p.set_defaults(fn=cmd_approve)

    p = sub.add_parser("remove", help="remove a team/vendored skill")
    p.add_argument("name")
    p.set_defaults(fn=cmd_remove)

    p = sub.add_parser("new-skill", help="scaffold a team skill in .skillforge/skills/")
    p.add_argument("name")
    p.add_argument("description")
    p.set_defaults(fn=cmd_new_skill)

    p = sub.add_parser("run", help="run a skill script with Skillforge's Python, e.g. "
                                   "`skillforge run impact-analysis/changes.py --base main`")
    p.add_argument("script")
    p.add_argument("args", nargs=argparse.REMAINDER)
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("new-spec", help="start a spec-driven feature: specs/NNN-<slug>/")
    p.add_argument("title")
    p.set_defaults(fn=cmd_new_spec)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
