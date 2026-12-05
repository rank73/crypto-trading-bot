#!/bin/bash
# BASELINE-003 Execution Harness (drafted autonomously by Orchestration Leader, 2026-06-01)
# Run this only after Guardian approval of the Review Package v1 (see philosophy-guardian-log.md latest section).
# Purpose: Fast iteration on post-whitelist advisory conversion + hybrid legacy + backtester readiness.
# All runs must produce rich artifacts for /analyze-export and hard 60-day metric tracking.

set -euo pipefail
cd "$(dirname "$0")/../.."

# === CONFIG (override via env or edit) ===
PRIMARY_WINDOW_START="2026-03-01"
PRIMARY_WINDOW_END="2026-04-30"
PRIMARY_SAMPLE_EVERY=5
REPLAY_DIR="data/per_candle_replays/20260301_to_20260430_every5_attribution-state-native-only-every5"

FEB_WINDOW_START="2026-02-01"   # high-signal contrast (from prior relaxed experiments)
FEB_SAMPLE_EVERY=5

# Arm tags (update after Guardian decision on advisory conversion)
ADVISORY_TAG="post-advisory-v1"   # e.g. confirmation_quality + hyp_alignment_score enabled
HYBRID_WEAK_LEGACY_TAG="weak-advisory-legacy-v1"

echo "=== BASELINE-003 Harness (Orchestrator-drafted) ==="
echo "Primary window: $PRIMARY_WINDOW_START to $PRIMARY_WINDOW_END every-$PRIMARY_SAMPLE_EVERY"
echo "Review Package v1 must be approved first. See memory/philosophy-guardian-log.md"

# TODO after Guardian blessing:
# 1. Per-candle replay arms (dense state-native + hybrid)
# python scripts/per_candle_replay.py \
#   --data data/historical/BTCUSDT_1m.parquet \
#   --start "$PRIMARY_WINDOW_START" --end "$PRIMARY_WINDOW_END" \
#   --sample-every $PRIMARY_SAMPLE_EVERY \
#   --state-native-mode both \
#   --favorable-regimes-override \
#   --simulate-trades \
#   --run-id-suffix "baseline003-${ADVISORY_TAG}" \
#   > logs/baseline003_state_native_${ADVISORY_TAG}.log 2>&1

# 2. Vectorized / legacy arms via standardized harness (rich export)
# PYTHONPATH=. python tests/test_180day_backtest.py \
#   --days 60 --interval 15m --export-csv \
#   --log-file logs/baseline003_legacy_defensive_$(date +%Y%m%d).json \
#   > logs/baseline003_legacy_defensive.log 2>&1

# 3. Post-run: analyze + /analyze-export slices + hard metric tables
# python scripts/analyze_per_candle_pivot_value.py --replay-dir "$REPLAY_DIR" ...
# Then invoke project /analyze-export skill on the rich CSVs/JSONs.

echo "Harness is a template. Fill in exact commands after Guardian clearance on Review Package v1 + subagent BASELINE-003 proposal."
echo "All outputs must include Philosophy Coherence (4.5) and Quantified Gap (4.6) + 60-day metric blocks."

# === EXTENDED BY ORCHESTRATION LEADER (2026-06-01) from plan subagent BASELINE-003 proposal ===
# Primary 17k bear-heavy window (2026-03-01 to 2026-04-30 every-5, 17,277 bars, 47.2% hostile per DIAG-003)
# All commands assume Guardian Review Package v1 + this proposal have blessing or conditional approval.
# Run from project root. Produce rich artifacts only.

echo "=== BASELINE-003 Primary Window (17k every-5) - Ready-to-run commands (post-blessing) ==="

# Arm A: StateNative post-advisory conversion (use after Guardian approval of advisory scores on confirmation/hyp)
# Leverages existing leniency + favorable-regimes-override for the 17k window
python scripts/per_candle_replay.py \
  --data data/historical/BTCUSDT_1m.parquet \
  --start 2026-03-01 --end 2026-04-30 \
  --sample-every 5 \
  --state-native-only --state-native-mode both \
  --conviction-leniency 1.0 --hyp-rr-leniency 1.0 \
  --favorable-regimes-override "bull_trend,strong_trend,accumulation,bull_chop,bear_chop,low_vol_ranging" \
  --run-strategies --simulate-trades \
  --run-id-suffix baseline003-state-native-post-advisory-every5-primary17k \
  2>&1 | tee logs/baseline003_armA_state_native_$(date +%Y%m%d_%H%M).log

# Arm B: Hybrid weak-advisory legacy (use existing instrumented dir or re-run with weak-advisory flag)
# Existing overnight data highly relevant: 20260301_to_20260430_every60_hybrid-weak-advisory-instrumented/
python scripts/per_candle_replay.py \
  --data data/historical/BTCUSDT_1m.parquet \
  --start 2026-03-01 --end 2026-04-30 \
  --sample-every 60 \
  --run-strategies --simulate-trades \
  --hybrid-legacy-weak-advisory \
  --run-id-suffix baseline003-hybrid-weak-advisory-every60-primary \
  2>&1 | tee logs/baseline003_armB_hybrid_$(date +%Y%m%d_%H%M).log

# Arm C: Defensive PRODUCTION baseline (locked)
# Use standardized harness with rich for diagnosis
python tests/test_180day_backtest.py \
  --days 60 \
  --interval 15m \
  --export-csv \
  --log-file logs/baseline003_armC_prod_baseline_60d_$(date +%Y%m%d_%H%M).json \
  2>&1 | tee logs/baseline003_armC_prod_$(date +%Y%m%d_%H%M).log

echo "Post-run: Run analyze_per_candle_pivot_value.py on the new replay dirs + /analyze-export slices."
echo "Populate hard metric tables from proposal (target: meaningful bear_chop/low_vol participation, SL% <=52%, etc.)."
echo "Sync 00_index, todo_write, guardian log immediately after each arm."

# Fast path note: Start with analysis of existing overnight dirs before new heavy runs.
# Full proposal in docs/experiments/BASELINE-003-execution-proposal-2026-06-01.md

# === HARNESS INTEGRATION (added 2026-06-01 by Orchestrator) ===
# Example usage of the new advisory scoring module in diagnostic Arm A runs
# (for the 17k primary window or any per_candle_replay output).
#
# After a rich replay run that produces per_candle_state + signals, you can
# post-process with these scorers to simulate advisory confirmation / state_edge
# effects without changing the core strategy yet.

# Example (run after a per_candle_replay that saved rich artifacts):
# python -c '
# from scripts.harness.advisory_scoring_examples import state_edge_score, confirmation_quality
# import pandas as pd
# df = pd.read_parquet("data/per_candle_replays/.../per_candle_state.parquet")
# # Then for each good hostile bar, compute advisory scores and see volume lift
# '

echo "Advisory scoring module integrated for BASELINE-003 diagnostic use."
echo "See scripts/harness/advisory_scoring_examples.py for the 3 functions (confirmation_quality is the key lever)."
