#!/usr/bin/env bash
# Set up Skillforge in a project (macOS, Linux, WSL, Git Bash). Windows PowerShell: init-project.ps1
#
#   ./scripts/init-project.sh --path ~/projects/demo --create --git-init --profiles java
#   ./scripts/init-project.sh --path . --tools copilot --skills-location github --commit
#   ./scripts/init-project.sh --path ../legacy-app --fitness
#   ./scripts/init-project.sh --path . --graphify      # install Graphify, connect it, hooks, code graph
set -euo pipefail

PROJECT="." TOOLS="claude,copilot" PROFILES="auto" LOCATION="auto"
CREATE=0 GITINIT=0 COMMIT=0 FITNESS=0 GRAPHIFY=0 FORCE=0 DRY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --path) PROJECT="$2"; shift 2 ;;
    --tools) TOOLS="$2"; shift 2 ;;
    --profiles) PROFILES="$2"; shift 2 ;;
    --skills-location) LOCATION="$2"; shift 2 ;;
    --create) CREATE=1; shift ;;
    --git-init) GITINIT=1; shift ;;
    --commit) COMMIT=1; shift ;;
    --fitness) FITNESS=1; shift ;;
    --graphify) GRAPHIFY=1; shift ;;
    --force) FORCE=1; shift ;;
    --dry-run) DRY=1; shift ;;
    -h|--help) sed -n '2,7p' "$0"; exit 0 ;;
    *) echo "unknown option: $1"; exit 2 ;;
  esac
done
step() { printf '\n== %s\n' "$1"; }
ok()   { printf '  OK  %s\n' "$1"; }
warn() { printf '  !!  %s\n' "$1"; }
die()  { printf '  XX  %s\n' "$1"; exit 1; }
clone="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ -f "$clone/pyproject.toml" ] || clone=""

# 1) installed CLI  2) this clone with plain Python (no build, offline)  3) uv run from the clone
sf() {
  if command -v skillforge >/dev/null 2>&1; then skillforge "$@"
  elif [ -n "$clone" ] && python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>/dev/null; then
    PYTHONPATH="$clone/src${PYTHONPATH:+:$PYTHONPATH}" python3 -m skillforge.cli "$@"
  elif [ -n "$clone" ] && command -v uv >/dev/null 2>&1; then uv run --project "$clone" skillforge "$@"
  else die "skillforge not found: run scripts/install.sh first"; fi
}

step "Project folder"
if [ ! -d "$PROJECT" ]; then
  [ "$CREATE" = 1 ] && mkdir -p "$PROJECT" || die "$PROJECT does not exist (add --create)"
fi
cd "$PROJECT"; ok "$(pwd)"

is_repo=0
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then is_repo=1
elif [ "$GITINIT" = 1 ]; then
  git init -q -b main 2>/dev/null || { git init -q && git checkout -q -b main; }
  ok "git repository created (branch main)"; is_repo=1
else warn "not a git repository (add --git-init); impact analysis and spec-verify need git"; fi

step "skillforge init"
args=(init --tools "$TOOLS" --profiles "$PROFILES" --skills-location "$LOCATION")
[ "$FORCE" = 1 ] && args+=(--force)
[ "$DRY" = 1 ] && args+=(--dry-run)
sf "${args[@]}"
[ "$DRY" = 1 ] && { ok "dry run only"; exit 0; }

if ! grep -qx 'graphify-out/' .gitignore 2>/dev/null; then
  printf '\n# Skillforge / Graphify local cache\ngraphify-out/\n' >> .gitignore
  ok ".gitignore: added graphify-out/"
fi

if [ "$FITNESS" = 1 ]; then
  step "Architecture fitness rules"
  if find . -path ./node_modules -prune -o \( -name '*.java' -o -name '*.py' -o -name '*.ts' -o -name '*.kt' \) -print 2>/dev/null \
       | grep -v -E '/(\.skillforge|\.claude|\.github|target|build|dist|\.venv)/' | head -1 | grep -q .; then
    sf run architecture-fit/fitness.py init
    sf run architecture-fit/fitness.py baseline
    ok "review .skillforge/architecture.json: it should describe the architecture you WANT"
  else warn "no source code yet: run again with --fitness after the first feature"; fi
fi

step "Status"
if [ "$GRAPHIFY" = 1 ]; then
  step "Graphify (code knowledge graph)"
  if [ -d .git ]; then sf graphify setup; else sf graphify setup --no-hooks; warn "not a git repo: no refresh hooks"; fi
  sf graphify build
fi

sf status

if [ "$COMMIT" = 1 ] && [ "$is_repo" = 1 ]; then
  step "Commit"
  paths=(); for p in AGENTS.md CLAUDE.md .github .claude .skillforge .mcp.json .vscode/mcp.json .gitignore; do [ -e "$p" ] && paths+=("$p"); done
  git add -- "${paths[@]}"
  git commit -qm "chore: add Skillforge AI setup" && ok "committed" || warn "nothing to commit (or git user not set)"
fi

step "Next"
echo '  Open the folder in VS Code (Copilot) or run `claude` here.'
echo '  Start a feature:  skillforge new-feature "My feature" --source <issue URL>   then  /spec /plan /tasks /implement-task /spec-verify'
