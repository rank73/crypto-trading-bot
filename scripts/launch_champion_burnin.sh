#!/usr/bin/env bash
# Champion 48h burn-in: qualification → fresh reset → launch without auto-restart.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
STATUS="$ROOT/logs/paper_status"

echo "=== Step 1: Soak qualification (fail-closed) ==="
bash "$ROOT/scripts/run_soak_qualification.sh"

echo "=== Step 2: Arm burn-in mode (48h, Gate D frozen) ==="
python3 "$ROOT/scripts/set_champion_burn_in.py"

echo "=== Step 3: Launch champion (burn-in — no auto-restart) ==="
bash "$ROOT/scripts/launch_d1_soak.sh" --champion-only --burn-in

echo "=== Burn-in active ==="
echo "Monitor: tail -f $STATUS/watchdog_loop.log"
echo "Audit:   python3 scripts/audit_soak_integrity.py --arm champion"
echo "Pass gates:"
echo "  - champion_burn_in_integrity_passed_at: 48h zero HALTs (Gate D uptime unfreezes)"
echo "  - champion_burn_in_passed_at: integrity + promotion_ready (soak_behavior_audit)"