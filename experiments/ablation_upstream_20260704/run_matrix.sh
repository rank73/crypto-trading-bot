#!/usr/bin/env bash
# Champion upstream ablation: baseline + conf048 + stoch3070 + combined (60d + 90d each)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$ROOT/experiments/ablation_upstream_20260704"
mkdir -p "$OUT/logs"

run_one() {
  local label="$1" config="$2" days="$3"
  local logfile="abl_upstream_${label}_${days}d.json"
  echo "=== RUN $label ${days}d ==="
  cd "$ROOT"
  python3 tests/test_180day_backtest.py \
    --days "$days" \
    --interval 15m \
    --export-csv \
    --config "$config" \
    --log-file "$logfile" 2>&1 | tee "$OUT/logs/${label}_${days}d.stdout"
  mv "$ROOT/tests/logs/$logfile" "$OUT/$logfile" 2>/dev/null || true
  # CSV lands in tests/logs with matching stem
  local csv="backtest_log_${logfile%.json}.csv"
  if [ -f "$ROOT/tests/logs/$csv" ]; then mv "$ROOT/tests/logs/$csv" "$OUT/$csv"; fi
  # harness may name csv from log stem
  for f in "$ROOT/tests/logs/"*"$label"*"$days"*.csv "$ROOT/tests/logs/"*"${logfile%.json}"*.csv; do
    [ -f "$f" ] && mv "$f" "$OUT/" || true
  done
}

CONFIGS=(
  "baseline|experiments/configs/paper_stoch_minimal_v1_testnet.yaml"
  "conf048|experiments/configs/ablation_upstream_conf048.yaml"
  "stoch3070|experiments/configs/ablation_upstream_stoch3070.yaml"
  "combined|experiments/configs/ablation_upstream_conf048_stoch3070.yaml"
)

for entry in "${CONFIGS[@]}"; do
  IFS='|' read -r label cfg <<< "$entry"
  run_one "$label" "$cfg" 60
  run_one "$label" "$cfg" 90
done

python3 "$OUT/summarize_matrix.py"
echo "Matrix complete: $OUT/MATRIX.md"