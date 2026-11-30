#!/usr/bin/env bash
# Install or upgrade the Skillforge CLI (macOS, Linux, WSL, Git Bash). Windows PowerShell: install.ps1
#
#   ./scripts/install.sh                                   # from this clone
#   ./scripts/install.sh --repo <org>/skillforge --ref v0.3.0
#   ./scripts/install.sh --source git+https://github.com/<org>/skillforge@main
#   curl -LsSf https://raw.githubusercontent.com/<org>/skillforge/main/scripts/install.sh | bash -s -- --repo <org>/skillforge
set -euo pipefail

SOURCE="" REPO="${SKILLFORGE_REPO:-}" REF="${SKILLFORGE_REF:-}" YES=0
while [ $# -gt 0 ]; do
  case "$1" in
    --source) SOURCE="$2"; shift 2 ;;
    --repo)   REPO="$2"; shift 2 ;;
    --ref)    REF="$2"; shift 2 ;;
    -y|--yes) YES=1; shift ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) echo "unknown option: $1"; exit 2 ;;
  esac
done
step() { printf '\n== %s\n' "$1"; }
ok()   { printf '  OK  %s\n' "$1"; }
warn() { printf '  !!  %s\n' "$1"; }
die()  { printf '  XX  %s\n' "$1"; exit 1; }
here="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"

step "Skillforge source"
if [ -z "$SOURCE" ]; then
  if [ -n "$REPO" ]; then SOURCE="git+https://github.com/$REPO${REF:+@$REF}"
  elif [ -n "$here" ] && [ -f "$here/../pyproject.toml" ]; then SOURCE="$(cd "$here/.." && pwd)"
  else die "no source: use --repo <org>/skillforge, --source <path|git+url>, or run from a clone"; fi
fi
ok "installing from: $SOURCE"

step "uv"
if ! command -v uv >/dev/null 2>&1; then
  warn "uv is not installed"
  if [ "$YES" = 1 ] || { read -r -p "Install uv now? [y/N] " a && [[ "$a" =~ ^[Yy] ]]; }; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
  else die "uv is required (https://docs.astral.sh/uv/)"; fi
fi
ok "$(uv --version)"

step "git"
if command -v git >/dev/null 2>&1; then ok "$(git --version)"
elif [[ "$SOURCE" == git+* ]]; then die "git is required to install from a git URL"
else warn "git not found: skillforge add, impact analysis and spec-verify need it"; fi

step "Install Skillforge"
uv tool install --force --reinstall "$SOURCE" || die "uv tool install failed (proxy? set HTTPS_PROXY, and UV_SYSTEM_CERTS=1 for company certificates)"
uv tool update-shell >/dev/null 2>&1 || true
bin="$(uv tool dir --bin 2>/dev/null || echo "$HOME/.local/bin")"
case ":$PATH:" in *":$bin:"*) ;; *) export PATH="$bin:$PATH" ;; esac

step "Verify"
command -v skillforge >/dev/null 2>&1 || die "skillforge not on PATH: open a new shell and run skillforge --version"
ok "skillforge $(skillforge --version)"
if python3 -c 'import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)' >/dev/null 2>&1; then ok "python3 works (skill scripts)"
else warn "python3 not usable: run skill scripts with 'skillforge run <skill>/<script>.py'"; fi

step "Done"
echo "  Next, in a project:  skillforge init    (or scripts/init-project.sh --path <dir> --git-init)"
