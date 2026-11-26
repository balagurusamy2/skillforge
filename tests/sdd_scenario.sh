#!/bin/bash
# End-to-end spec-driven flow: init -> new-feature -> spec/plan/tasks -> partial build (gaps) -> complete (PASS).
# Simulates what the agent writes at each step. Run from the repo root: bash tests/sdd_scenario.sh
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONPATH="$HERE/src"
SF="python3 -m skillforge.cli"
R="${TMPDIR:-/tmp}/skillforge-sdd"; rm -rf "$R"; python3 "$HERE/tests/make_fixture.py" "$R" >/dev/null; cd "$R"
$SF init --tools claude,copilot --profiles java >/dev/null && git add -A && git commit -qm "skillforge setup"
BASE=$(git rev-parse --abbrev-ref HEAD); git checkout -q -b feature/dup-orders

echo "== new-feature numbering + catalog"
$SF new-feature "Reject duplicate orders" --source https://github.com/acme/backlog/issues/12
$SF new-spec "Order export" >/dev/null && ls .github/features
S=.github/features/001-reject-duplicate-orders
ls $S; grep -E "^\| 00" .github/features/README.md; grep -c "Proposed" .github/features/README.md
grep "Source" $S/feature.md
V="python3 .claude/skills/spec-verify/scripts/spec_verify.py $S --base $BASE"

# ---- step 1: spec (as the spec skill would write it), one clarification still open
cat > $S/spec.md <<'EOF'
# Spec: Reject duplicate orders
| Field | Value |
| --- | --- |
| Spec ID | 001-reject-duplicate-orders |
| Status | Draft |

## User stories and acceptance criteria
### US-1 Prevent duplicate orders (P1)
**AC-1.1** first order accepted
**AC-1.2** same order within 5 minutes rejected with 409
**AC-1.3** [NEEDS CLARIFICATION: is a different quantity a duplicate?]
~~**AC-1.4** email the customer~~ (removed 2026-11-26: out of scope)

## Non-functional requirements
| ID | Requirement | Measure |
| --- | --- | --- |
| NFR-1 | duplicate check latency | p95 < 20 ms |
EOF
cat > $S/plan.md <<'EOF'
# Plan: Reject duplicate orders
| Field | Value |
| --- | --- |
| Status | Draft |

## Files to change
- `src/main/java/com/acme/order/OrderService.java`: AC-1.1, AC-1.2 (modify)
- `src/main/java/com/acme/order/DuplicateGuard.java`: AC-1.2, NFR-1 (new)
- `src/test/java/com/acme/order/DuplicateGuardTest.java`: AC-1.1, AC-1.2 (test)

## Test approach
| Requirement | Level | Test |
| --- | --- | --- |
EOF
cat > $S/tasks.md <<'EOF'
# Tasks: Reject duplicate orders
Status: Draft
- [x] T001 Write failing tests for duplicates (AC-1.1, AC-1.2)
- [x] T002 Implement DuplicateGuard (AC-1.2)
- [ ] T003 Wire guard into OrderService (AC-1.1, AC-1.2)
- [ ] T004 Latency check (NFR-1, AC-9.9)
EOF
# ---- partial build: guard + one test, plus an unplanned edit
mkdir -p src/test/java/com/acme/order
printf 'package com.acme.order;\npublic class DuplicateGuard { boolean seen(String k){ return false; } }\n' > src/main/java/com/acme/order/DuplicateGuard.java
printf 'package com.acme.order;\nclass DuplicateGuardTest {\n  @org.junit.jupiter.api.DisplayName("AC-1.2 rejects duplicate within 5 minutes") void dup() {}\n}\n' > src/test/java/com/acme/order/DuplicateGuardTest.java
echo "// touched" >> src/main/java/com/acme/parts/Part.java

echo; echo "== spec-verify: work in progress (expect GAPS)"
$V || true
echo "strict exit code: $($V --strict >/dev/null; echo $?)"

# ---- finish: clarification answered (AC-1.3 now defined), plan/spec approved, tasks done, tests, revert unplanned edit
sed -i 's/\*\*AC-1.3\*\* \[NEEDS CLARIFICATION: is a different quantity a duplicate?\]/**AC-1.3** different quantity is NOT a duplicate/' $S/spec.md
sed -i 's/| Status | Draft |/| Status | Approved |/' $S/spec.md $S/plan.md
sed -i 's/- \[ \]/- [x]/; s/Status: Draft/Status: Done/; s/, AC-9.9//' $S/tasks.md
sed -i 's/- \[ \]/- [x]/' $S/tasks.md
sed -i 's/(AC-1.1, AC-1.2)$/(AC-1.1, AC-1.2, AC-1.3)/' $S/tasks.md
cat >> src/test/java/com/acme/order/DuplicateGuardTest.java <<'EOF'
class DuplicateGuardMoreTest {
  void ac1_1_firstOrderAccepted() {}
  void ac1_3_differentQuantityAccepted() {}
  void nfr1_latencyUnder20ms() {}
}
EOF
echo "// uses DuplicateGuard" >> src/main/java/com/acme/order/OrderService.java
git checkout -q -- src/main/java/com/acme/parts/Part.java

echo; echo "== spec-verify: complete (expect PASS)"
$V --strict && echo "strict exit code: 0"

echo; echo "== changes.py: which features plan the changed files"
python3 .claude/skills/impact-analysis/scripts/changes.py --base $BASE | sed -n '/== Features/,/^$/p'

