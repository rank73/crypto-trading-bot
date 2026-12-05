#!/usr/bin/env bash
# O2 — Scoreboard / mining refresh (measurement only; does not touch soak).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH=.

echo "=== Champion decision mining refresh $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
echo "--- P1 scoreboard ---"
python3 scripts/champion_decision_mining_p1_scoreboard.py
echo "--- P2 chop graph ---"
python3 scripts/champion_decision_mining_p2_chop_graph.py
echo "--- P3 birth audit ---"
python3 scripts/champion_decision_mining_p3_birth_audit.py
echo "--- P4 path labels ---"
python3 scripts/champion_decision_mining_p4_path_labels.py
echo "=== done ==="
echo "Edge claims: canonical exits only (take_profit/stop_loss/max_hold) in clean windows."
echo "Artifacts: logs/champion_decision_mining/"
