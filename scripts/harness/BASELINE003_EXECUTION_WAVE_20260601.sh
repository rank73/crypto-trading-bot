#!/bin/bash
# BASELINE-003 Execution Wave — Primary 17k + Feb Contrast
# Generated 2026-06-01 immediately after Guardian blessing
# Run this from the main project root. It will guide you into the pre-staged worktree.

set -euo pipefail

WORKTREE="../worktrees/phi-shift-confirmation-ready"

echo "=============================================================="
echo "BASELINE-003 EXECUTION WAVE — POST BLESSING"
echo "=============================================================="
echo ""
echo "Pre-staged worktree: $WORKTREE"
echo "Advisory confirmation conversion is active (flag enabled in this worktree)."
echo ""

echo "Step 1: Enter the pre-staged worktree and verify advisory mode"
cd "$WORKTREE"
git status
python -c "
from trading_bot.strategies.state_native import get_confirmation_multiplier
from trading_bot.config import StrategyConfig
print('Helper OK')
cfg = StrategyConfig()
print('Default flag in this worktree:', getattr(cfg, 'use_advisory_confirmation', 'not set (will use getattr fallback)'))
print('Example multiplier (bear_chop good bar):', get_confirmation_multiplier('bear_chop', 'long', 66800, 66700, None, {'liquidity':0.5}, None, 0.55))
"

echo ""
echo "Step 2: Run Primary 17k Arm A (advisory confirmation + full regime override)"
echo "This is the main run for the bear-heavy window."

python scripts/per_candle_replay.py \
  --data data/historical/BTCUSDT_1m.parquet \
  --start 2026-03-01 --end 2026-04-30 \
  --sample-every 5 \
  --state-native-only --state-native-mode both \
  --conviction-leniency 1.0 --hyp-rr-leniency 1.0 \
  --favorable-regimes-override "bull_trend,strong_trend,accumulation,bull_chop,bear_chop,low_vol_ranging" \
  --run-strategies --simulate-trades \
  --run-id-suffix baseline003-state-native-advisory-confirmation-every5-primary17k \
  2>&1 | tee logs/baseline003_primary17k_armA_$(date +%Y%m%d_%H%M).log

echo ""
echo "Step 3: Analyze primary run"
python scripts/analyze_per_candle_pivot_value.py \
  --replay-dir data/per_candle_replays/20260301_to_20260430_every5_baseline003-state-native-advisory-confirmation-every5-primary17k

echo ""
echo "Step 4: Feb Contrast (high-signal window)"
python scripts/per_candle_replay.py \
  --data data/historical/BTCUSDT_1m.parquet \
  --start 2026-02-04 --end 2026-02-28 \
  --sample-every 5 \
  --state-native-only --state-native-mode both \
  --conviction-leniency 1.0 --hyp-rr-leniency 1.0 \
  --favorable-regimes-override "bull_trend,strong_trend,accumulation,bull_chop,bear_chop,low_vol_ranging" \
  --run-strategies --simulate-trades \
  --run-id-suffix baseline003-feb-contrast-advisory-every5 \
  2>&1 | tee logs/baseline003_feb_contrast_$(date +%Y%m%d_%H%M).log

echo ""
echo "Step 5: Analyze Feb contrast"
python scripts/analyze_per_candle_pivot_value.py \
  --replay-dir data/per_candle_replays/20260204_to_20260228_every5_baseline003-feb-contrast-advisory-every5

echo ""
echo "Step 6: Hygiene (do this after each major run)"
echo "- Update todo_write with results"
echo "- Refresh 00_index.md Key Finding with hard metric tables"
echo "- Append to philosophy-guardian-log.md (include Philosophy Coherence + 4.6 Gap)"
echo "- Run full /analyze-export slices on rich artifacts"

echo ""
echo "=============================================================="
echo "Execution Wave started. Rich artifacts + hard metrics required."
echo "Next: 90d mixed tracking (see 90D_MIXED_TRACKING_READY_20260601.md)"
echo "Parallel: Backtester wiring prep continues in its worktree."
echo "=============================================================="
