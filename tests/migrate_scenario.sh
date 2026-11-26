#!/bin/bash
# migrate-layout: old specs/ + scattered docs -> one folder per feature under .github/features/, links rewritten.
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONPATH="$HERE/src"
SF="python3 -m skillforge.cli"
R="${TMPDIR:-/tmp}/skillforge-migrate"; rm -rf "$R"; mkdir -p "$R"; cd "$R"; git init -q
$SF init --tools claude,copilot --profiles none >/dev/null
mkdir -p specs/001-project-foundation .github/Features docs/impact docs/architecture
echo "# Spec" > specs/001-project-foundation/spec.md
printf '# Plan\nSpec: [spec](spec.md). Impact: [report](../../docs/impact/project-foundation.md)\n' > specs/001-project-foundation/plan.md
echo "# Tasks" > specs/001-project-foundation/tasks.md
printf '# Foundation\nCanonical: [spec](../../specs/001-project-foundation/spec.md) and [catalog](../project_changelog.md)\n' > .github/Features/project-foundation.md
printf '# Changelog\n| [Foundation](Features/project-foundation.md) | [spec](../specs/001-project-foundation/spec.md) |\n' > .github/project_changelog.md
printf '# Impact\nSee `specs/001-project-foundation/plan.md` and [fit](../architecture/fit-project-foundation.md)\n' > docs/impact/project-foundation.md
echo "# Fit" > docs/architecture/fit-project-foundation.md
echo "# Profile" > docs/architecture/profile.md
printf '# Readme\nFeatures: [spec](specs/001-project-foundation/spec.md), pages in `.github/Features/`, specs in `specs/`\n' > README.md

echo "== dry run"; $SF migrate-layout --dry-run
echo; echo "== migrate"; $SF migrate-layout >/dev/null
find .github/features docs specs .github/Features -type f 2>/dev/null | sort
echo; F=.github/features/001-project-foundation
for f in $F/feature.md $F/plan.md $F/impact.md .github/features/README.md README.md; do echo "--- $f"; cat $f; done
echo; echo "== link check"
python3 - <<'EOF'
import re, pathlib
bad = 0
for p in pathlib.Path(".").rglob("*.md"):
    if ".claude" in p.parts or "skills" in p.parts: continue
    for href in re.findall(r"\]\(([^)#\s]+)", p.read_text()):
        if not href.startswith("http") and not (p.parent / href).exists():
            print("BROKEN", p, href); bad += 1
print("broken links:", bad)
EOF
echo; echo "== second run is a no-op"; $SF migrate-layout

echo; echo "== case clash (.github/Features vs .github/features)"
R2="${TMPDIR:-/tmp}/skillforge-case"; rm -rf "$R2"; mkdir -p "$R2"; cd "$R2"; git init -q
$SF init --tools copilot --profiles none >/dev/null
mkdir -p .github/Features && echo "# Login" > .github/Features/login.md
mkdir -p specs/002-login && echo "# Spec" > specs/002-login/spec.md
$SF new-feature "Other" 2>&1 | tail -1 || true
$SF migrate-layout | grep -E "case|move"
ls .github; ls .github/features .github/features/002-login
