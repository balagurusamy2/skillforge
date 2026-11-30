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
    skillforge new-feature "<feature title>" [--source URL ...]   # alias: new-spec
    skillforge migrate-layout [--dry-run]       # move specs/, docs/impact, docs/architecture/fit-* into feature folders
    skillforge run <skill>/<script>.py [args]     # run a skill script (no python3 needed)
    skillforge graphify setup|build|hooks|status  # install + wire up Graphify (code knowledge graph)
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
FEATURES_DIR = ".github/features"   # one folder per feature: feature.md, spec, plan, tasks, impact, arch-fit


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


def render(tools: list[str], profiles: list[str], location: str = "github",
           root: Path | None = None, features_dir: str = FEATURES_DIR,
           mcp_servers: list[str] | None = None) -> dict[str, str]:
    """Return {relative_path: content} for everything Skillforge owns."""
    out = _render(tools, profiles, location, root, mcp_servers or [])
    return {k: v.replace("{{FEATURES_DIR}}", features_dir) for k, v in out.items()}


def _render(tools, profiles, location, root, mcp_servers: list[str]) -> dict[str, str]:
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

    # 5. MCP servers: opt-in only (--mcp github,atlassian or --mcp all) to avoid token bloat.
    all_servers = json.loads(read_tpl("mcp", "servers.json"))["servers"]
    selected = all_servers if "all" in mcp_servers else {
        k: v for k, v in all_servers.items() if k in mcp_servers
    }
    if selected:
        if "claude" in tools:
            out[".mcp.json"] = json.dumps({"mcpServers": selected}, indent=2) + "\n"
        if "copilot" in tools:
            out[".vscode/mcp.json"] = json.dumps({"servers": selected}, indent=2) + "\n"

    # 6. Claude hooks (format/test after edits). Copilot relies on CI instead.
    if "claude" in tools:
        out[".claude/settings.json"] = read_tpl("core", "claude-settings.json")
    return out


# ---------------------------------------------------------------- sync
def load_json(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def sync(root: Path, tools, profiles, force=False, dry=False, location="github",
         features_dir=FEATURES_DIR, mcp_servers: list[str] | None = None) -> int:
    mcp_servers = mcp_servers or []
    lock = load_json(root / LOCK, {"files": {}})
    old_hashes: dict = lock.get("files", {})
    new_hashes: dict = {}
    wrote = kept = 0

    for rel, content in render(tools, profiles, location, root, features_dir, mcp_servers).items():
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
        for std_dir in (features_dir, "docs/architecture", "docs/adr", "docs/sdlc"):
            (root / std_dir).mkdir(parents=True, exist_ok=True)
        (root / LOCK).write_text(json.dumps(
            {"version": __version__, "files": new_hashes}, indent=2) + "\n")
        (root / CONFIG).write_text(json.dumps(
            {"tools": tools, "profiles": profiles, "skills_location": location,
             "features_dir": features_dir, "mcp": mcp_servers}, indent=2) + "\n")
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
    cfg.setdefault("skills_location", "github")
    cfg.setdefault("features_dir", FEATURES_DIR)
    cfg.setdefault("mcp", [])
    return cfg


def resync(root: Path, cfg: dict, force=False, dry=False) -> int:
    return sync(root, cfg["tools"], cfg["profiles"], force, dry, cfg["skills_location"],
                cfg["features_dir"], cfg.get("mcp", []))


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
    mcp_servers = [] if a.mcp == "none" else csv(a.mcp)
    avail_mcp = set(json.loads(read_tpl("mcp", "servers.json"))["servers"])
    if "all" not in mcp_servers:
        bad_mcp = set(mcp_servers) - avail_mcp
        if bad_mcp:
            sys.exit(f"unknown MCP server(s) {', '.join(sorted(bad_mcp))}; available: "
                     f"{', '.join(sorted(avail_mcp))}, all, none")
    print(f"features -> {a.features_dir}/NNN-<slug>/")
    print(f"mcp      -> {', '.join(mcp_servers) or 'none (opt-in via --mcp)'}")
    rc = sync(root, tools, profiles, a.force, a.dry_run, a.skills_location,
              a.features_dir.strip("/"), mcp_servers)
    if rc == 0 and a.graphify and not a.dry_run:
        print("\nGraphify:")
        if graphify_setup(root, tools) == 0:
            graphify_hooks(root)
    return rc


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
          f"{', '.join(skill_dirs(cfg['tools'], cfg['skills_location']))}; features -> {cfg['features_dir']}")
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

    fdir = cfg.get("features_dir", FEATURES_DIR)

    def show(title, items):
        print(title)
        for name, desc, tag in items:
            print(f"  {name:24} {tag:18} {desc.replace('{{FEATURES_DIR}}', fdir)[:70]}")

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


def features_dir(root: Path) -> str:
    cfg = load_json(root / CONFIG, {}) or {}
    return cfg.get("features_dir", FEATURES_DIR)


def slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:50] or "feature"


def catalog_add(root: Path, fdir: str, row: str, log: str, dry=False):
    """Append a catalog row and a change-log line to <features>/README.md (created if missing)."""
    cat = root / fdir / "README.md"
    text = cat.read_text(encoding="utf-8") if cat.exists() else \
        read_tpl("skills", "spec", "catalog-template.md")
    lines = text.splitlines()
    def insert_after_table(heading, new):
        i = next((n for n, l in enumerate(lines) if l.strip().lower() == heading), None)
        if i is None:
            lines.extend(["", heading.title() if heading.startswith("## ") else heading, ""])
            i = len(lines) - 1
        j = i + 1
        while j < len(lines) and not lines[j].startswith("|"):
            j += 1
        while j < len(lines) and lines[j].startswith("|"):
            j += 1
        lines.insert(j, new)
    insert_after_table("## catalog", row)
    insert_after_table("## change log", f"| {time.strftime('%Y-%m-%d')} | {log} |")
    if not dry:
        cat.parent.mkdir(parents=True, exist_ok=True)
        cat.write_text("\n".join(lines) + "\n", encoding="utf-8")


def next_number(base: Path) -> str:
    nums = [int(m.group(1)) for p in base.glob("*") if p.is_dir()
            and (m := re.match(r"(\d{3})-", p.name))] if base.exists() else []
    return f"{(max(nums) + 1) if nums else 1:03d}"


def cmd_new_feature(a):
    """Create <features>/NNN-<slug>/ with feature.md, spec.md, plan.md, tasks.md and a catalog row."""
    root = Path.cwd()
    fdir = features_dir(root)
    parent = (root / fdir).parent
    clash = [n for n in (os.listdir(parent) if parent.is_dir() else [])
             if n.lower() == Path(fdir).name.lower() and n != Path(fdir).name]
    if clash:
        sys.exit(f"{parent.relative_to(root).as_posix()}/{clash[0]} differs only in case from {fdir}; "
                 f"run `skillforge migrate-layout` first (Windows/macOS ignore case, GitHub does not)")
    slug = slugify(a.title)
    base = root / fdir
    num = next_number(base)
    d = base / f"{num}-{slug}"
    d.mkdir(parents=True)
    sources = ", ".join(f"[{s.rstrip('/').rsplit('/', 1)[-1] if '/issues/' in s else s}]({s})"
                        if s.startswith("http") else s for s in (a.source or [])) or "<issue / ticket links>"
    for skill, name in (("spec", "feature"), ("spec", "spec"), ("plan", "plan"), ("tasks", "tasks")):
        t = read_tpl("skills", skill, f"{name}-template.md").replace("{{FEATURES_DIR}}", fdir)
        t = t.replace("<Feature title>", a.title).replace("NNN-<slug>", f"{num}-{slug}")
        if name == "feature":
            t = t.replace("<issue / ticket links>", sources)
        (d / f"{name}.md").write_text(t, encoding="utf-8")
    catalog_add(root, fdir, f"| {num} | [{a.title}]({num}-{slug}/feature.md) | Proposed | {sources} "
                            f"| feature/{num}-{slug} |", f"Added {num} {a.title} (Proposed).")
    print(f"created {d.relative_to(root).as_posix()}/ (feature.md, spec.md, plan.md, tasks.md) "
          f"and a row in {fdir}/README.md")
    print("next: fill spec.md with the `spec` skill, e.g. /spec in Claude Code or Copilot")
    return 0


def fix_dir_case(root: Path, rel: str, dry=False) -> list[str]:
    """Windows and macOS folders ignore case, git and GitHub don't: an existing `.github/Features`
    would swallow `.github/features` and every link to it would break on GitHub.
    Rename any folder on the path whose case differs (via a temporary name). Returns old paths."""
    fixed, cur = [], root
    for part in Path(rel).parts:
        names = os.listdir(cur) if cur.is_dir() else []
        actual = next((n for n in names if n.lower() == part.lower()), None)
        if actual and actual != part:
            old_rel = (cur / actual).relative_to(root).as_posix()
            print(f"  case   {old_rel}/  ->  {(cur / part).relative_to(root).as_posix()}/")
            if not dry:
                tmp = cur / f".{part}.skillforge-tmp"
                os.rename(cur / actual, tmp)
                os.rename(tmp, cur / part)
            fixed.append(old_rel)
        cur = cur / part
    return fixed


LINK = re.compile(r"(\]\()([^)\s#]+)(#[^)\s]*)?(\))")


def cmd_migrate_layout(a):
    """Move the old layout into one folder per feature under <features>/:
    specs/NNN-x/*  ->  <features>/NNN-x/*         docs/impact/x.md            -> NNN-x/impact.md
    .github/Features/x.md -> NNN-x/feature.md      docs/architecture/fit-x.md|json -> NNN-x/arch-fit.*
    .github/project_changelog.md -> <features>/README.md
    Relative Markdown links in moved files (and in other repo .md files) are rewritten."""
    root = Path.cwd()
    fdir = features_dir(root)
    base = root / fdir
    renamed_case = fix_dir_case(root, fdir, a.dry_run)
    moves: dict[Path, Path] = {}
    old_specs = root / "specs"
    feats = sorted(p for p in old_specs.iterdir() if p.is_dir()) if old_specs.is_dir() else []
    feats += sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []
    for f in feats:
        num, _, slug = f.name.partition("-")
        target = base / f.name
        if f.parent == old_specs:
            for x in sorted(f.rglob("*")):
                if x.is_file():
                    moves[x] = target / x.relative_to(f)
        # loose per-feature docs: match on full slug, or on the slug without a numeric prefix
        def find(folder, names):
            for n in names:
                c = root / folder / n
                if c.is_file():
                    return c
        cands = {slug, f.name}
        for folder, pat, dest in ((".github/Features", "{}.md", "feature.md"),
                                  (".github/features", "{}.md", "feature.md"),
                                  ("docs/impact", "{}.md", "impact.md"),
                                  ("docs/architecture", "fit-{}.md", "arch-fit.md"),
                                  ("docs/architecture", "fit-{}.json", "arch-fit.json")):
            src = find(folder, [pat.format(c) for c in cands])
            if src and not (target / dest).exists():
                moves[src] = target / dest
    for old in (".github/project_changelog.md", ".github/Features/README.md"):
        if (root / old).is_file() and not (base / "README.md").exists():
            moves[root / old] = base / "README.md"
            break
    seen, uniq = set(), {}
    for s, d in moves.items():      # case-insensitive disks: two spellings, one file
        st = s.stat()
        key = (st.st_dev, st.st_ino)            # same file whatever the spelling
        if key not in seen and not (d.exists() and os.path.samefile(s, d)):
            seen.add(key)
            uniq[s] = d
    moves = uniq
    if not moves:
        print("nothing to migrate")
        return 0
    for s, d in moves.items():
        print(f"  move   {s.relative_to(root).as_posix()}  ->  {d.relative_to(root).as_posix()}")

    rmoves = {s.resolve(): d.resolve() for s, d in moves.items()}

    def fix_links(text: str, old_at: Path, new_at: Path) -> str:
        def sub(m):
            href = m.group(2)
            if re.match(r"^[a-z]+:|^/", href):
                return m.group(0)
            tgt = (old_at.parent / href).resolve()
            if tgt == old_specs.resolve():
                tgt = base.resolve()
            elif tgt.is_relative_to(old_specs.resolve()) and tgt not in rmoves:
                tgt = base.resolve() / tgt.relative_to(old_specs.resolve())   # a moved folder
            if tgt.exists():
                k = (tgt.stat().st_dev, tgt.stat().st_ino)
                tgt = by_id.get(k, tgt).resolve()
            else:
                tgt = rmoves.get(tgt, tgt)
            if tgt == (old_at.parent / href).resolve() and old_at == new_at:
                return m.group(0)                                           # untouched link
            rel = os.path.relpath(tgt, new_at.resolve().parent).replace("\\", "/")
            return f"{m.group(1)}{rel}{m.group(3) or ''}{m.group(4)}"
        return LINK.sub(sub, text)

    # rewrite links in every Markdown file outside tool folders (moved or not)
    skip = {".git", "node_modules", ".venv", ".claude", "graphify-out"}
    managed = set(load_json(root / LOCK, {"files": {}})["files"])   # `update` re-renders these
    mds = [p for p in root.rglob("*.md") if not (set(p.relative_to(root).parts) & skip)
           and "skills" not in p.relative_to(root).parts
           and (p.relative_to(root).as_posix() not in managed or p.name == "AGENTS.md")]
    by_id = {(s.stat().st_dev, s.stat().st_ino): d for s, d in moves.items()}
    for p in mds:
        st = p.stat()
        if (st.st_dev, st.st_ino) in by_id:          # moved: link base = where it will live
            new_at = by_id[(st.st_dev, st.st_ino)]
        else:
            new_at = p
        text = p.read_text(encoding="utf-8")
        out = fix_links(text, p, new_at)
        # bare code paths like `specs/001-x/spec.md` in prose
        for s, d in moves.items():
            out = out.replace(s.relative_to(root).as_posix(), d.relative_to(root).as_posix())
        out = re.sub(r"(?<![\w./-])specs/(?=[`\s)]|NNN)", f"{fdir}/", out)
        for old in renamed_case + ([".github/Features"] if (root / ".github/Features").is_dir() else []):
            out = out.replace(old + "/", f"{fdir}/")
        if out != text:
            print(f"  links  {new_at.relative_to(root).as_posix()}")
            if not a.dry_run:
                p.write_text(out, encoding="utf-8")
    if a.dry_run:
        print("\n[dry-run] nothing moved")
        return 0
    for s, d in moves.items():
        d.parent.mkdir(parents=True, exist_ok=True)
        os.replace(s, d)
    # leave empty old folders for git to forget (removing them may be blocked); report them
    left = [x for x in (old_specs, root / ".github/Features", root / "docs/impact") if x.is_dir()]
    for x in left:
        for sub in sorted((y for y in x.rglob("*") if y.is_dir()), reverse=True):
            try:
                sub.rmdir()
            except OSError:
                pass
        try:
            x.rmdir()
        except OSError:
            left_files = [y for y in x.rglob("*") if y.is_file()]
            print(f"  note   {x.relative_to(root).as_posix()}/ " + (
                "still has files" if left_files else "is empty but could not be removed: delete it yourself"))
    print(f"\nmigrated {len(moves)} file(s) into {fdir}/. Review with `git status`, then commit "
          f"(git detects the renames).")
    return 0

# ---------------------------------------------------------------- graphify
GRAPHIFY_PKG = "graphifyy"      # PyPI name; the command is `graphify`


def sh(cmd: list[str], cwd=None) -> int:
    print("  $ " + " ".join(cmd))
    try:
        return subprocess.run(cmd, cwd=cwd).returncode
    except FileNotFoundError:
        print(f"  ! {cmd[0]} not found")
        return 127


def ensure_gitignore(root: Path, line: str):
    gi = root / ".gitignore"
    text = gi.read_text(encoding="utf-8") if gi.exists() else ""
    if line not in text.splitlines():
        gi.write_text(text + ("" if text.endswith("\n") or not text else "\n")
                      + f"\n# Graphify local cache\n{line}\n", encoding="utf-8")
        print(f"  .gitignore: added {line}")


GRAPHIFYIGNORE = """# Managed by skillforge: keep tool files out of the code graph (every skill exists twice,
# in .claude/skills and .github/skills, and would double the graph). Feature docs stay in.
.claude/
.github/skills/
.github/agents/
.github/instructions/
.github/copilot-instructions.md
.skillforge/
.vscode/
.mcp.json
AGENTS.md
CLAUDE.md
graphify-out/
.venv/
node_modules/
# machine-readable twins of Markdown reports: the .md already carries the meaning,
# and every extra doc costs a model call in `/graphify --update`
.github/features/*/arch-fit.json
docs/architecture/*.json
"""


def strip_graphify_block(root: Path):
    """`graphify vscode install` / `graphify install` append a '## graphify' section to the
    instruction files. Skillforge owns those files and AGENTS.md already carries the graph rules,
    so take the block out again (otherwise `skillforge update` sees an edited file)."""
    for rel in (".github/copilot-instructions.md", "CLAUDE.md"):
        f = root / rel
        if not f.exists():
            continue
        text = f.read_text(encoding="utf-8")
        m = re.search(r"\n+## graphify\b.*?(?=\n## |\Z)", text, re.S | re.I)
        if m:
            f.write_text(text[:m.start()].rstrip("\n") + "\n" + text[m.end():].lstrip("\n"),
                         encoding="utf-8")
            print(f"  {rel}: moved graphify's section out (AGENTS.md → 'Code graph' has the rules)")


def graphify_setup(root: Path, tools: list[str]) -> int:
    if not shutil.which("graphify"):
        if not shutil.which("uv"):
            print("Graphify is not installed and uv was not found. Install uv, then run:\n"
                  f"  uv tool install {GRAPHIFY_PKG}")
            return 1
        if sh(["uv", "tool", "install", GRAPHIFY_PKG]) != 0:
            return 1
        sh(["uv", "tool", "update-shell"])
        if not shutil.which("graphify"):
            print("Installed, but `graphify` is not on PATH in this terminal yet. Open a new "
                  "terminal and run `skillforge graphify setup` again.")
            return 1
    else:
        print("graphify found: " + shutil.which("graphify"))
    # Connect it to the assistants so /graphify works in chat.
    if "copilot" in tools:
        sh(["graphify", "vscode", "install"], cwd=root)
    if "claude" in tools:
        sh(["graphify", "install"], cwd=root)
    strip_graphify_block(root)
    ensure_gitignore(root, "graphify-out/")
    gi = root / ".graphifyignore"
    if not gi.exists():
        gi.write_text(GRAPHIFYIGNORE, encoding="utf-8")
        print("  .graphifyignore: excludes skills, agents and tool config (edit to taste)")
    return 0


def skill_script(root: Path, rel: str):
    return next((root / d / rel for d in (".claude/skills", ".github/skills")
                 if (root / d / rel).exists()), None)


def graphify_hooks(root: Path, no_checkout=False, remove=False) -> int:
    if not (root / ".git").exists():
        print("not a git repository: skipping hooks")
        return 1
    script = skill_script(root, "impact-analysis/scripts/refresh_hooks.py")
    if remove:
        if script:
            subprocess.run([sys.executable, str(script), "--root", str(root), "--remove"])
        return sh(["graphify", "hook", "uninstall"], cwd=root)
    rc = sh(["graphify", "hook", "install"], cwd=root)       # rebuild code graph after commit
    if rc == 0 and script:                                   # ... and after pull/rebase/checkout
        rc = subprocess.run([sys.executable, str(script), "--root", str(root),
                             *(["--no-checkout"] if no_checkout else [])]).returncode
    return rc


def cmd_graphify(a):
    root = Path.cwd()
    cfg = load_json(root / CONFIG, {}) or {}
    tools = cfg.get("tools", list(ALL_TOOLS))
    if a.action == "setup":
        rc = graphify_setup(root, tools)
        if rc == 0 and not a.no_hooks:
            rc = graphify_hooks(root, a.no_checkout)
        if rc == 0:
            print("\nnext: `skillforge graphify build` (code graph, no model), or type `/graphify .` "
                  "in Copilot/Claude chat (code + docs; docs use the chat model)")
        return rc
    if a.action == "hooks":
        return graphify_hooks(root, a.no_checkout, a.remove)
    if a.action == "build":
        if not shutil.which("graphify"):
            sys.exit("graphify not installed: run `skillforge graphify setup`")
        if a.clean and (root / "graphify-out").is_dir():
            shutil.rmtree(root / "graphify-out", ignore_errors=True)
            print("  removed graphify-out/ (full rebuild)")
        rc = sh(["graphify", "extract", a.path, "--code-only"], cwd=root)
        if rc != 0:
            print("  extract failed; trying `graphify update`")
            rc = sh(["graphify", "update", a.path], cwd=root)
        if rc == 0:
            print(f"\ncode graph built in graphify-out/. Feature docs ({features_dir(root)}) need "
                  "the semantic pass: type `/graphify . --update` in chat when you want them.")
        return rc
    # status: graph + feature-doc freshness, from the impact-analysis skill
    script = skill_script(root, "impact-analysis/scripts/detect_stack.py")
    if not script:
        sys.exit("impact-analysis skill not installed here: run `skillforge init` first")
    print("graphify: " + (shutil.which("graphify") or "NOT installed (run `skillforge graphify setup`)"))
    hooks = root / ".git/hooks/post-commit"
    print("hooks:    " + ("installed" if hooks.exists() and "graphify" in hooks.read_text(errors="ignore").lower()
                          else "not installed (run `skillforge graphify hooks`)"))
    out = subprocess.run([sys.executable, str(script), "."], cwd=root, capture_output=True, text=True)
    for line in out.stdout.splitlines():
        if line.startswith(("Graphify graph", "Feature docs")):
            print(line)
    return out.returncode



def _run_py(script: Path, args: list[str], cwd: Path) -> tuple[int, str]:
    p = subprocess.run([sys.executable, str(script), *args], cwd=cwd, capture_output=True, text=True)
    out = (p.stdout or "") + (("\n" + p.stderr) if p.stderr else "")
    return p.returncode, out.strip()


def _resolve_feature_dir(root: Path, slug_or_path: str) -> Path:
    p = Path(slug_or_path)
    if p.is_dir():
        return p
    fdir = root / features_dir(root) / slug_or_path
    if fdir.is_dir():
        return fdir
    return root / slug_or_path


def _count_source_files(root: Path, limit: int = 30) -> int:
    exts = {".py", ".java", ".kt", ".ts", ".tsx", ".js", ".jsx", ".go", ".cs", ".rs", ".rb"}
    count = 0
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in DETECT_SKIP and not d.startswith(".")]
        for f in fn:
            if Path(f).suffix.lower() in exts:
                count += 1
                if count >= limit:
                    return count
    return count


def cmd_preflight(a):
    root = Path.cwd()
    cfg = load_json(root / CONFIG, {}) or {}
    src_count = _count_source_files(root)
    graph_exists = (root / "graphify-out" / "graph.json").exists()
    result: dict = {
        "profiles": cfg.get("profiles") or detect_profiles(root),
        "features_dir": features_dir(root),
        "source_files_sampled": src_count,
        "graphify_recommended": (src_count >= 25 and not graph_exists),
    }
    if a.feature:
        fdir = _resolve_feature_dir(root, a.feature)
        result["feature"] = {
            "path": fdir.relative_to(root).as_posix() if fdir.is_relative_to(root) else str(fdir),
            "exists": fdir.is_dir(),
            "files": sorted(f.name for f in fdir.iterdir() if f.is_file()) if fdir.is_dir() else [],
        }

    ds = skill_script(root, "impact-analysis/scripts/detect_stack.py")
    if ds:
        rc, out = _run_py(ds, ["."], root)
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()][:15]
        result["stack_scan"] = {"ok": rc == 0, "summary": lines}

    ch = skill_script(root, "impact-analysis/scripts/changes.py")
    if ch and (root / ".git").exists():
        cargs = ["--base", a.base] if a.base else []
        rc, out = _run_py(ch, cargs, root)
        lines = [ln for ln in out.splitlines() if ln.strip()][:25]
        result["changes"] = {"ok": rc == 0, "summary": lines}

    fit = skill_script(root, "architecture-fit/scripts/fitness.py")
    if fit and (root / STATE_DIR / "architecture.json").exists():
        fargs = ["check", *(["--base", a.base] if a.base else [])]
        rc, out = _run_py(fit, fargs, root)
        lines = [ln for ln in out.splitlines() if ln.strip()][:15]
        result["fitness"] = {"ok": rc == 0, "summary": lines}

    if a.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"profiles: {', '.join(result['profiles']) or 'none'}")
        if "feature" in result:
            f = result["feature"]
            print(f"feature:  {f['path']} ({', '.join(f['files']) or 'missing'})")
        for key in ("stack_scan", "changes", "fitness"):
            if key in result:
                status = "OK" if result[key]["ok"] else "WARN"
                print(f"\n[{key}: {status}]")
                for ln in result[key]["summary"]:
                    print("  " + ln)
    return 0


def cmd_gate(a):
    root = Path.cwd()
    fdir = _resolve_feature_dir(root, a.feature)
    if not fdir.is_dir():
        print(f"GATE FAIL ({a.phase}): feature folder not found: {fdir}")
        return 1

    errors: list[str] = []
    approved_re = re.compile(r"(?im)^[-*]?\s*\*?\*?status\*?\*?\s*:\s*approved\b")

    if a.phase == "spec":
        spec = fdir / "spec.md"
        if not spec.exists():
            errors.append("spec.md is missing")
        else:
            txt = spec.read_text(encoding="utf-8")
            if "[NEEDS CLARIFICATION" in txt:
                errors.append("spec.md still contains [NEEDS CLARIFICATION] markers")
            if not re.search(r"\bAC-\d+\.\d+\b", txt):
                errors.append("spec.md has no numbered acceptance criteria (AC-n.m)")
            if not approved_re.search(txt):
                errors.append("spec.md is not marked 'Status: Approved'")

    elif a.phase == "plan":
        plan = fdir / "plan.md"
        if not plan.exists():
            errors.append("plan.md is missing")
        else:
            txt = plan.read_text(encoding="utf-8")
            if not approved_re.search(txt):
                errors.append("plan.md is not marked 'Status: Approved'")
            if not re.search(r"(?im)^#+\s*files to change\b", txt):
                errors.append("plan.md is missing a 'Files to change' section")
        fit = skill_script(root, "architecture-fit/scripts/fitness.py")
        if fit and (root / STATE_DIR / "architecture.json").exists():
            rc, out = _run_py(fit, ["check"], root)
            if rc != 0:
                errors.append(f"fitness.py check failed:\n{out}")

    elif a.phase == "verify":
        sv = skill_script(root, "spec-verify/scripts/spec_verify.py")
        if not sv:
            errors.append("spec-verify/scripts/spec_verify.py not installed")
        else:
            rc, out = _run_py(sv, [str(fdir)], root)
            if out:
                print(out)
            if rc != 0:
                errors.append("spec_verify.py reported GAPS or unplanned changes")

    if errors:
        print(f"GATE FAIL ({a.phase}) for {fdir.name}:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"GATE PASS ({a.phase}) for {fdir.name}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="skillforge", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="install Skillforge into this repo")
    p.add_argument("--tools", default="claude,copilot")
    p.add_argument("--profiles", default="auto", help="auto (detect), none, or e.g. java,python,angular")
    p.add_argument("--skills-location", default="github", choices=["auto", "claude", "github"],
                   help="where skills live (default: github -> .github/skills)")
    p.add_argument("--mcp", default="none",
                   help="opt-in MCP servers: none (default), all, or comma list e.g. github,atlassian")
    p.add_argument("--graphify", action="store_true",
                   help="also install Graphify, connect it and add git refresh hooks")
    p.add_argument("--features-dir", default=FEATURES_DIR, help=f"where feature folders live (default {FEATURES_DIR})")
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

    for cmd in ("new-feature", "new-spec"):
        p = sub.add_parser(cmd, help="start a spec-driven feature: <features>/NNN-<slug>/"
                           + (" (alias of new-feature)" if cmd == "new-spec" else ""))
        p.add_argument("title")
        p.add_argument("--source", action="append", help="issue/ticket URL (repeatable)")
        p.set_defaults(fn=cmd_new_feature)

    p = sub.add_parser("graphify", help="install Graphify, connect it to Copilot/Claude, build the "
                                        "code graph, keep it fresh with git hooks")
    p.add_argument("action", choices=["setup", "build", "hooks", "status"],
                   help="setup = install + connect + hooks; build = code graph (no model); "
                        "hooks = (re)install refresh hooks; status = graph and feature-doc freshness")
    p.add_argument("path", nargs="?", default=".", help="folder to build (build only)")
    p.add_argument("--no-hooks", action="store_true", help="setup without git hooks")
    p.add_argument("--no-checkout", action="store_true", help="hooks: skip rebuild on branch switch")
    p.add_argument("--remove", action="store_true", help="hooks: remove them")
    p.add_argument("--clean", action="store_true", help="build: delete graphify-out/ first (full rebuild)")
    p.set_defaults(fn=cmd_graphify)

    p = sub.add_parser("migrate-layout", help="move specs/ and per-feature docs into <features>/NNN-<slug>/")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_migrate_layout)

    p = sub.add_parser("preflight", help="run stack, impact, and fitness checks in one compact call")
    p.add_argument("--feature", help="feature slug (e.g. 001-reject-duplicate-orders) or path")
    p.add_argument("--base", help="git base ref for diff/fitness checks (e.g. origin/main)")
    p.add_argument("--json", action="store_true", help="emit compact JSON for AI agents")
    p.set_defaults(fn=cmd_preflight)

    p = sub.add_parser("gate", help="deterministically verify an SDD phase gate (CI-ready exit code)")
    p.add_argument("action", choices=["check"])
    p.add_argument("phase", choices=["spec", "plan", "verify"])
    p.add_argument("feature", help="feature slug (e.g. 001-reject-duplicate-orders) or path")
    p.set_defaults(fn=cmd_gate)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
