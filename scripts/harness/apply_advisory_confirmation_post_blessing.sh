#!/bin/bash
# Post-Blessing Application Wrapper for Advisory Confirmation Skeleton
# Generated autonomously 2026-06-01 by Orchestration Leader
# Run this only after explicit Guardian blessing on Review Package v1 + Evidence Addendum + Skeleton.

set -euo pipefail
cd "$(dirname "$0")/../.."

echo "=============================================================="
echo "POST-BLESSING EXECUTION — Advisory Confirmation Conversion"
echo "=============================================================="
echo ""
echo "This script assumes the Guardian has blessed the package."
echo "It will guide you through the minimal steps."
echo ""
echo "Key artifacts:"
echo "  - Patch: memory/advisory-confirmation-skeleton-20260601.patch"
echo "  - Kit:   memory/POST_BLESSING_EXECUTION_KIT_20260601.md"
echo "  - Lift numbers from 17k data: ~49% of good hostile bars at 0.75 threshold"
echo ""
read -p "Have you received explicit Guardian blessing? (yes/no) " answer
if [[ "$answer" != "yes" ]]; then
    echo "Aborting. Wait for blessing."
    exit 1
fi

echo ""
echo "Step 1: Apply patch (surgical, default-off)"
git apply memory/advisory-confirmation-skeleton-20260601.patch || echo "Patch may already be applied or conflict — check manually."

echo ""
echo "Step 2: Add config flag (exact minimal snippets below — copy/paste)"
echo ""
echo "In trading_bot/config.py (StrategyConfig dataclass, after retracement_min_swing_pct):"
echo ""
echo "    retracement_min_swing_pct: float = 2.0"
echo ""
echo "    # Philosophy Shift advisory layer (confirmation gate conversion; default OFF)"
echo "    # When True, StateNativeCore/Ranging confirmation hard gates become continuous"
echo "    # 0.6-1.4 multipliers (via get_confirmation_multiplier) into base_conf."
echo "    # Zero behavior change when False/omitted (bit-identical hard logic + returns)."
echo "    use_advisory_confirmation: bool = False"
echo ""
echo "In config.yaml (near per_candle_* / shadow comments):"
echo ""
echo "    # use_advisory_confirmation: true"
echo "    #   (Philosophy Shift - BASELINE-003 / confirmation as #1 remaining hard gate)"
echo "    #   When true, replaces the hard \`if not confirmed: return []\` (EMA in Core ~342;"
echo "    #   range-pos + liq in Ranging ~154) with a continuous score (0.6-1.4) that multiplies"
echo "    #   base_conf. Reuses/extends confirmation_quality() + keeps trajectory leniency + liq"
echo "    #   bonus as soft inputs. Default false (or omitted) = 100% original hard-gate behavior."
echo "    #   Diagnostic/replay-first. See trading_bot/strategies/state_native*.py + advisory_scoring_examples.py."

echo ""
echo "Step 3: Verify helper"
python -c "
from trading_bot.strategies.state_native import get_confirmation_multiplier
print('Helper loaded successfully')
print('Example score:', get_confirmation_multiplier('bear_chop', 'long', 66800, 66700, 0.35, {'liquidity': 0.5}, None, 0.55))
"

echo ""
echo "Step 4: Run diagnostic on 17k data (quick validation)"
python scripts/harness/diagnose_advisory_lift_17k.py

echo ""
echo "Step 5: Execute primary 17k Arm A with advisory enabled"
echo "See scripts/harness/run_baseline_003.sh for the exact command (search for 'advisory-confirmation')."
echo ""
echo "After the run: analyze, populate hard metric tables, sync all living docs."
echo ""
echo "=============================================================="
echo "Kit complete. Measure, report, iterate."
echo "=============================================================="
