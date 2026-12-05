#!/usr/bin/env bash
# H1 trail ablation batch — 2026-01-01..2026-06-06
set -euo pipefail
ROOT="."
cd "$ROOT"
export PYTHONPATH=.
LOGDIR="logs/trail_ablation"
DATA="data/historical/BTCUSDT_1m_2026.csv"
START="2026-01-01"
END="2026-06-06"

run_arm() {
  local arm="$1"
  local cfg="$2"
  echo "=== Running $arm ==="
  python3 tests/test_180day_backtest.py \
    --start-date "$START" --end-date "$END" \
    --data-file "$DATA" \
    --config "$cfg" \
    --log-file "${LOGDIR}/${arm}_h1.json" \
    --export-csv 2>&1 | tail -25
}

run_arm "t0_baseline" "experiments/configs/trail_ablation_t0_baseline.yaml"
run_arm "t0_bt_off_only" "experiments/configs/trail_ablation_t0_bt_off_only.yaml"
run_arm "t1_regime_matrix" "experiments/configs/trail_ablation_t1_regime_matrix.yaml"
run_arm "t2_bear_trend_off" "experiments/configs/trail_ablation_t2_bear_trend_off.yaml"
run_arm "t3_all_trail_off" "experiments/configs/trail_ablation_t3_all_trail_off.yaml"
run_arm "t4_lv_only_trail" "experiments/configs/trail_ablation_t4_lv_only_trail.yaml"
run_arm "t5_bc_bt_off" "experiments/configs/trail_ablation_t5_bc_bt_off.yaml"
run_arm "t6_global_off" "experiments/configs/trail_ablation_t6_global_off.yaml"

echo "=== All arms complete ==="