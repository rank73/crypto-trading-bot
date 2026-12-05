#!/usr/bin/env bash
# Post burn-in: merge remediation, qualify, behavior-audit, restart champion with guards.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
STATUS="$ROOT/logs/paper_status"

echo "=== Pre-flight: behavior audit on current soak (expect promotion_ready=false pre-restart) ==="
python3 "$ROOT/scripts/soak_behavior_audit.py" --arm champion || true

echo ""
echo "=== Step 1: Soak qualification (fail-closed) ==="
bash "$ROOT/scripts/run_soak_qualification.sh"

echo ""
echo "=== Step 2: Fresh champion ledger (optional — uncomment to reset book) ==="
# python3 "$ROOT/scripts/reset_champion_soak_fresh.py"

echo ""
echo "=== Step 3: Pre-soak integrity audit ==="
python3 "$ROOT/scripts/audit_soak_integrity.py" --arm champion --pre-soak

echo ""
echo "=== Step 4: Launch champion (deploys live_entry_guards + signal_funnel dedupe) ==="
bash "$ROOT/scripts/launch_d1_soak.sh" --champion-only --skip-qualification

echo ""
echo "=== Step 5: Watchdog verify ==="
sleep 15
python3 "$ROOT/scripts/paper_soak_watchdog.py" --expect-running --max-age-seconds 180 --champion-only

echo ""
echo "=== Step 6: Funnel + behavior baseline (post-restart) ==="
python3 "$ROOT/scripts/soak_funnel_report.py" --arm champion
python3 "$ROOT/scripts/soak_behavior_audit.py" --arm champion || true

echo ""
echo "Post-restart soak active."
echo "Monitor: tail -f $STATUS/watchdog_loop.log"
echo "Daily:   python3 scripts/soak_behavior_audit.py && python3 scripts/soak_funnel_report.py"
echo "Gate:    champion_burn_in_passed requires promotion_ready (watchdog_state.json)"