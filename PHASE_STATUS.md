# PHASE_STATUS — Champion Decision Mining

| Field | Value |
|-------|--------|
| **Updated** | 2026-07-23 |
| **Program** | `champion_decision_mining` P1–P5 DONE |
| **Soak** | **RESTARTED** (owner order) PID **972898** |
| **paper_reject_jsonl** | **ARMED** in live process (enabled: true) |

## Live check (post-restart)

| Item | Value |
|------|--------|
| PID | 972898 |
| Open | 4 (`:32`, `:34`, `:36`, `:37`) |
| Realized | 38.8837 |
| Drift | $0 |
| Trail | OFF |
| structure_tp | extended_only |
| Watcher | healthy (972992) |

## Next

1. Confirm first live `paper_rejects_*.jsonl` line on next reject.  
2. Keep O3/O4 blocked.  
3. Periodic: `append_btcusdt_1m_from_binance.py` + `champion_decision_mining_refresh.sh`.

Handoff: `logs/champion_decision_mining/POST_P5_MEASUREMENT_HANDOFF.md`
