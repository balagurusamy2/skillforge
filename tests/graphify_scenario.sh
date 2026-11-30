#!/bin/bash
# skillforge graphify setup/build/hooks/status, with fake `uv` and `graphify` commands (no network).
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONPATH="$HERE/src"
SF="python3 -m skillforge.cli"
R="${TMPDIR:-/tmp}/skillforge-graphify"; rm -rf "$R"; mkdir -p "$R/bin" "$R/uvbin"
LOG="$R/calls.log"
# fake graphify: logs its arguments, writes a hook and a graph like the real one
cat > "$R/graphify.fake" <<EOF
#!/bin/bash
echo "graphify \$*" >> "$LOG"
case "\$1 \$2" in
  "vscode install") printf '\n## graphify\n\nUse graphify query first.\n' >> .github/copilot-instructions.md ;;
  "hook install") printf '#!/bin/sh\n# graphify-hook-start\ngraphify update . --code-only\n# graphify-hook-end\n' > .git/hooks/post-commit; chmod +x .git/hooks/post-commit ;;
  "extract "*) mkdir -p graphify-out && echo '{}' > graphify-out/graph.json && echo "# report" > graphify-out/GRAPH_REPORT.md ;;
esac
EOF
# fake uv: `uv tool install graphifyy` puts graphify on PATH
cat > "$R/uvbin/uv" <<EOF
#!/bin/bash
echo "uv \$*" >> "$LOG"
[ "\$1 \$2 \$3" = "tool install graphifyy" ] && cp "$R/graphify.fake" "$R/bin/graphify" && chmod +x "$R/bin/graphify"
exit 0
EOF
chmod +x "$R/uvbin/uv"
export PATH="$R/bin:$R/uvbin:$PATH"

mkdir "$R/app" && cd "$R/app" && git init -q
mkdir -p src/app && echo "x = 1" > src/app/__init__.py
echo "== init --graphify (installs, connects, hooks)"
$SF init --tools claude,copilot --profiles python --graphify | sed -n '/Graphify:/,$p'
echo; echo "== calls"; cat "$LOG"
grep -q "graphify-out/" .gitignore && echo ".gitignore has graphify-out/"
grep -c "skillforge" .git/hooks/post-merge >/dev/null && echo "post-merge hook installed"

$SF status | tail -1
test -f .graphifyignore && echo ".graphifyignore written" && grep -c "skills" .graphifyignore
grep -q "## Code graph" AGENTS.md && echo "AGENTS.md has Code graph rules"
echo; echo "== build (code only)"; $SF graphify build --clean | tail -2
echo; echo "== status"; $SF new-feature "Login" >/dev/null; sleep 1; touch .github/features/001-login/spec.md; $SF graphify status
echo; echo "== setup again is idempotent"; $SF graphify setup --no-hooks | grep -E "found|next"
