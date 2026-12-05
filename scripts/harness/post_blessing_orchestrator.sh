#!/bin/bash
# Post-Blessing Execution Orchestrator
# Generated 2026-06-01 by Orchestration Leader (light prep while awaiting Guardian blessing)
# Purpose: One easy entry point to run the key flows from the pre-staged worktree using the advisory confirmation conversion.

set -euo pipefail

WORKTREE="../worktrees/phi-shift-confirmation-ready"
KIT="memory/POST_BLESSING_EXECUTION_KIT_20260601.md"
FEB="memory/FEB_CONTRAST_READY_20260601.md"
DASHBOARD="memory/FULL_BASELINE_003_READINESS_DASHBOARD_20260601.md"

echo "=============================================================="
echo "POST-BLESSING EXECUTION ORCHESTRATOR"
echo "=============================================================="
echo ""
echo "Pre-staged worktree: $WORKTREE"
echo "Dashboard: $DASHBOARD"
echo ""
echo "This script assumes the Guardian has blessed the package."
echo "It will guide you through the primary flows."
echo ""

read -p "Guardian blessing received? (yes/no) " blessing
if [[ "$blessing" != "yes" ]]; then
    echo "Aborting until blessing."
    exit 1
fi

echo ""
echo "1) Switch to pre-staged worktree and verify"
cd "$WORKTREE"
git status
python -c "
from trading_bot.strategies.state_native import get_confirmation_multiplier
print('Helper OK')
print('Example (bear_chop good bar):', get_confirmation_multiplier('bear_chop', 'long', 66800, 66700, None, {'liquidity':0.5}, None, 0.55))
"

echo ""
echo "2) Primary 17k Arm A (advisory confirmation active)"
echo "See $KIT for the exact command (search for 'advisory-confirmation-every5-primary17k')"
echo "Recommended: run it now, then analyze with diagnose_advisory_lift_17k.py or analyze_per_candle_pivot_value.py"

echo ""
echo "3) Feb Contrast (same worktree + flag)"
echo "See $FEB for the exact every-5 command"
echo "Compare directly to historical legacy 3 losing trades in bear_chop at low mq"

echo ""
echo "4) 90d+ Mixed Tracking"
echo "Use the standardized harness from the main tree (or copy the command):"
echo "python tests/test_180day_backtest.py --days 90 --interval 15m --export-csv --log-file logs/baseline003_90d_mixed_$(date +%Y%m%d).json"
echo "(Enable the flag via StrategyConfig or yaml in this run)"

echo ""
echo "5) Post-run hygiene (mandatory)"
echo "- todo_write update"
echo "- 00_index.md Key Finding refresh with results"
echo "- guardian log append with hard metric tables + Philosophy Coherence"
echo "- Full /analyze-export slices"

echo ""
echo "All artifacts ready. Measure, report, iterate."
echo "Dashboard for overview: $DASHBOARD"
echo "=============================================================="

# ============================================
# BLESSING MODE — ACTIVATION INSTRUCTIONS
# ============================================
# When the Guardian explicitly blesses the package:
# 1. Confirm blessing in the guardian log + todo_write.
# 2. Run this script from the main tree (it will guide you into the pre-staged worktree).
# 3. The system will enter full execution mode for 17k + Feb + 90d.
#
# This file is the single trigger point.
