#!/usr/bin/env bash
# Fail-closed soak qualification — must exit 0 before starting live soak.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

CHAMPION_CFG="experiments/configs/paper_stoch_minimal_v1_testnet.yaml"

echo "=== Phase B: unit + integration gates ==="
python3 -m pytest \
  tests/test_soak_e2e_gates.py \
  tests/test_soak_persistence.py \
  tests/test_status_snapshot.py \
  tests/test_harness_exit_path.py \
  tests/test_harness_equity_drift.py \
  tests/test_live_signal_freshness.py \
  tests/test_soak_restart_integrity.py \
  tests/test_reconcile_ledger.py \
  tests/test_soak_metrics_dedupe.py \
  tests/test_live_regime_entry_guards.py \
  tests/test_soak_behavior_audit.py \
  tests/test_micro_confirmation.py \
  tests/test_watchdog_behavior_gate.py \
  -q

echo "=== Phase C1: fresh champion ledger (discard spoiled state) ==="
python3 scripts/reset_champion_soak_fresh.py

echo "=== Phase C2: pre-soak audit (empty ledger) ==="
python3 scripts/audit_soak_integrity.py --arm champion --pre-soak

echo "=== Phase C3: replay isolation smoke ==="
LEDGER="$ROOT/logs/paper_status/ledger/champion_closed_trades.jsonl"
BEFORE_COUNT=0
if [[ -f "$LEDGER" ]]; then
  BEFORE_COUNT=$(wc -l < "$LEDGER" | tr -d ' ')
fi
PAPER_SOAK_REPLAY=1 python3 scripts/run_harness_signal_replay.py \
  --config "$CHAMPION_CFG" \
  --paper --max-signals 15 \
  --out "$ROOT/logs/simplification/qualification_replay_smoke.json" \
  >/dev/null
AFTER_COUNT=0
if [[ -f "$LEDGER" ]]; then
  AFTER_COUNT=$(wc -l < "$LEDGER" | tr -d ' ')
fi
if [[ "$BEFORE_COUNT" != "$AFTER_COUNT" ]]; then
  echo "FAIL: replay modified live ledger ($BEFORE_COUNT -> $AFTER_COUNT rows)"
  exit 1
fi
echo "OK: replay isolation ($BEFORE_COUNT rows unchanged)"

echo "=== Phase C4: harness parity (offline, no ledger) ==="
python3 scripts/run_harness_signal_replay.py \
  --config "$CHAMPION_CFG" \
  --out "$ROOT/logs/simplification/qualification_harness_parity.json" \
  >/dev/null
TRADES=$(python3 -c "
import json
d=json.load(open('$ROOT/logs/simplification/qualification_harness_parity.json'))
print(d.get('trades_closed', 0))
")
echo "Harness trades: $TRADES (expect ~164-171)"

TS=$(date -u +%Y%m%dT%H%M%SZ)
QUAL="$ROOT/logs/paper_status/audit/qualification_${TS}.json"
python3 -c "
import json
from datetime import datetime, timezone
from pathlib import Path
Path('$QUAL').parent.mkdir(parents=True, exist_ok=True)
json.dump({
    'qualified_at': datetime.now(timezone.utc).isoformat(),
    'replay_isolation': 'PASS',
    'pre_soak_audit': 'PASS',
    'pytest_gates': 'PASS',
    'harness_trades': int('$TRADES'),
}, open('$QUAL','w'), indent=2)
"
echo "QUALIFIED — wrote $QUAL"
echo "Start soak: bash scripts/launch_d1_soak.sh --champion-only"