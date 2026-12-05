# Runbook — Infrastructure Hardening Ops (2026-07)

**Mission:** Process & infrastructure hardening after H-1001 kill.  
**Scope:** Logging, startup transparency, config schema, resilience helpers, observability truthfulness.  
**Forbidden:** Strategy, signals, risk knobs, edge claims, multi-strat expansion.

---

## One-command health check

```bash
cd .
PYTHONPATH=. python scripts/infra_health_check.py
PYTHONPATH=. python scripts/infra_health_check.py --config experiments/configs/H-1001_integrity_frozen_stoch_minimal.yaml
PYTHONPATH=. python scripts/infra_health_check.py --json
```

Exit `0` = all infra checks pass; `1` = one or more failed.

---

## Startup transparency (what to grep)

On every `python main.py` boot you should see three banners (stdout + logs):

| Banner | Grep | Purpose |
|--------|------|---------|
| Config schema | `[CONFIG SCHEMA]` | Fingerprint + schema version + fill/trail/closed-bar |
| Process identity | `[STARTUP DIAGNOSTICS]` | PID, git SHA, dirty flag, hostname, Python, argv |
| Integrity freeze | `[INTEGRITY FREEZE]` | Full measurement parameter dump |

Artifacts:

| Path | Content |
|------|---------|
| `logs/startup_events.jsonl` | One JSON line per process start |
| `logs/config_snapshots/config_snapshot_<fp>.json` | Fingerprint payload (no secrets) |
| `logs/trading_bot.log` | Human rotating text log |
| `logs/trading_bot.jsonl` | Structured JSONL (same events) |

---

## Structured logging

`trading_bot.logger.setup_logging(..., enable_json_log=True)` (default):

- Text: `logs/trading_bot.log` (RotatingFileHandler)
- JSONL: `logs/trading_bot.jsonl` with `ts`, `level`, `logger`, `message`, `pid`, plus optional static fields (`git_sha_short`, `config_path`, `mode`)

Console remains WARNING+ by default (less noise for paper soaks).

---

## Config schema contract

Module: `trading_bot/config_schema.py`  
Version stamp: `CONFIG_SCHEMA_VERSION` (currently `2026.07.infra.1`)

Validated integrity field shapes (not strategy values):

- `BACKTEST_FILL_MODE` ∈ {`open`, `close`}
- `CLOSED_BAR_SIGNALS_ONLY` bool
- `TRAILING_STOP_ENABLED` bool
- Timeframe enum membership
- Fee non-negative

Fingerprint: SHA-256 of canonical non-secret subset, shortened to 12 hex chars.

---

## Safe ops wrappers

Module: `trading_bot/safe_ops.py`

```python
from trading_bot.safe_ops import non_fatal, run_non_fatal

@non_fatal(label="telegram_notify", default=False)
def send(...):
    ...

run_non_fatal(lambda: side_effect(), label="status_write", default=None)
```

Use only for side-channels (notify, status, metrics). Never for entry/exit decisions.

---

## Prometheus ledger gauges (A7-002 note)

Names like `champion_trades_closed_total` are **gauges of JSONL ledger state**, not process counters.  
`format_prometheus_text` now emits `# HELP` explaining this. Prefer `last_over_time` over `rate()` for these series.

---

## Tests

```bash
PYTHONPATH=. pytest tests/test_infra_hardening.py -q
```

---

## Integrity freeze reminder

Measurement contract remains in force (`docs/decisions/INTEGRITY_FREEZE.md`):

- Trailing default OFF
- Closed-bar signals only
- Next-open fills for economic claims
- Startup log of effective params

Do not relax these while doing infra work.
