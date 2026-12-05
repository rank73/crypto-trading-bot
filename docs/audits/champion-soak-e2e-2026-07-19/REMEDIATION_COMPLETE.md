# Remediation complete — 2026-07-19

## What shipped

| Fix | Files | Validation |
|-----|-------|------------|
| **P0 watcher day-rollover** | `scripts/watch_champion_human.py`, `tests/test_watch_champion_human_rollover.py` | Health healthy; meta = today `paper_signals_20260719.jsonl` |
| **P1 RSI / zero-weight skip** | `trading_bot/strategy_manager.py`, `trading_bot/risk_manager.py`, `tests/test_selector_strategy_skip.py` | Post-restart loop: Stochastic only; no new `Error in RSI` |
| **Ops** | `scripts/restart_champion_signal_watcher.sh`, runbook | Lookout 12/12 alive; exporter metrics green |

## Restarts performed

1. `bash scripts/restart_champion_soak.sh` (loads strategy_manager + risk_manager)  
2. Signal watcher (via soak restart script)  
3. Trade notifier  
4. `bash scripts/launch_lookout.sh --restart`

## Post-state (≈13:39 UTC)

| Item | Value |
|------|-------|
| Champion PID | 2198671 |
| Open positions | **1** (`BTC/USDT:32`) |
| Closed trades | 35 |
| Realized PnL | ~+$37.75 |
| Equity drift | **$0** |
| Signal watcher | **healthy** |
| `champion_signal_watcher_healthy` | **1** |
| Lookout streams | **12/12** alive |
| Selector weights | Stochastic 1.0, RSI 0.0 |

## Side effect (owner-visible)

Restart applied **stale restored purge** (age > 48h) to legs `:28` and `:30`:

| position_id | exit_reason | net_pnl |
|-------------|-------------|---------|
| BTC/USDT:28 | stale_restored_purge | +$9.38 |
| BTC/USDT:30 | stale_restored_purge | −$1.42 |

This increases purge contamination in the lifetime sample. Edge claims remain **ops-only** until a clean post-T0 SL/TP/max_hold window accumulates.

## Tests

```text
pytest tests/test_watch_champion_human_rollover.py \
       tests/test_selector_strategy_skip.py \
       tests/test_champion_signal_watcher_health.py
# 19 passed
```

## Grafana expectations now

- Signal watcher panel: **green / healthy**  
- Lookout alive: **~12**  
- Champion equity drift: **~0**  
- Sacred drift still red (comparator accounting; unchanged)  
- Exit mix pie still historical trail/purge heavy (ledger not rewritten)
