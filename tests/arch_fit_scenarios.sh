#!/bin/bash
# architecture-fit: profile + automatic L0..L3 decisions + provisional questions + plan-derived metrics.
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"
SK="$HERE/src/skillforge/templates/skills"
T="${TMPDIR:-/tmp}/skillforge-arch"; rm -rf "$T"; mkdir -p "$T/skills"
cp -r "$SK/architecture-fit" "$SK/impact-analysis" "$T/skills/"
S="$T/skills/architecture-fit/scripts"
python3 "$HERE/tests/make_arch_fixture.py" "$T/repo" >/dev/null; cd "$T/repo"
python3 $S/fitness.py init >/dev/null
python3 $S/arch_profile.py --out docs/architecture/profile.md >/dev/null

ans() {  # name host drivers-json metrics-json
  printf '{"change":"%s","host_module":"%s","drivers":%s,"metrics":%s}\n' "$1" "$2" "$3" "$4" > "fit-$1.json"
}
D() { python3 - "$@" <<'EOF'
import json,sys
keys=["new_capability","own_data","different_nfr","independent_release","different_tech","isolation_boundary","mostly_reuses_existing","new_external_integration"]
vals=dict(zip(keys,[None if v=="?" else v=="y" for v in sys.argv[1:]]))
print(json.dumps({k:{"value":v,"evidence":"test"} for k,v in vals.items()}))
EOF
}
run() { python3 $S/arch_fit.py --answers "fit-$1.json" --profile docs/architecture/profile.json "${@:2}" | grep -E "Recommendation|Why|^- .*\? If yes|host module" ; }

#           cap own nfr rel tech iso reuse ext
ans small   order "$(D n n n n n n y n)" '{"files_to_change":2,"new_files":0,"modules_touched":1}'
ans comp    order "$(D n n n n n n y n)" '{"files_to_change":5,"new_files":3,"modules_touched":1}'
ans returns order "$(D y n n n n n n n)" '{"files_to_change":9,"new_files":7,"modules_touched":1}'
ans telemetry parts "$(D y y y y n n n y)" '{"files_to_change":20,"new_files":20,"modules_touched":0}'
ans unsure  order "$(D y ? ? y n n n n)" '{"files_to_change":9,"new_files":6,"modules_touched":1}'
ans tech    order "$(D n n n n y n y n)" '{"files_to_change":4,"new_files":2,"modules_touched":1}'

echo "== A small fix (expect L0)";            run small
echo "== B new classes (expect L1)";          run comp
echo "== C returns capability (expect L2)";   run returns
echo "== D telemetry ingestion (expect L3)";  run telemetry
echo "== E unknown drivers (expect PROVISIONAL + questions)"; run unsure
echo "== F needs other tech, not a capability (expect L2)"; run tech

echo "== G metrics from plan.md"
mkdir -p specs/001-x && cat > specs/001-x/plan.md <<'EOF'
## Files to change
- `src/main/java/com/acme/order/service/OrderService.java`: AC-1.1 (modify)
- `src/main/java/com/acme/billing/service/InvoiceService.java`: AC-1.2 (modify)
- `src/main/java/com/acme/parts/service/PartService.java`: AC-1.2 (modify)
- `src/main/java/com/acme/order/service/ReturnPolicy.java`: AC-1.3 (new)
- `src/test/java/com/acme/order/service/ReturnPolicyTest.java`: AC-1.3 (new)
## Contracts
EOF
python3 $S/arch_fit.py --answers fit-small.json --profile docs/architecture/profile.json --plan specs/001-x/plan.md | grep -E "Recommendation|Metrics|spreads|cycle"
