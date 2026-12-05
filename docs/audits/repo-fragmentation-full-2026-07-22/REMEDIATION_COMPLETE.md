# Remediation + re-audit — 2026-07-22

| Field | Value |
|-------|--------|
| **Campaign** | `docs/audits/repo-fragmentation-full-2026-07-22/` |
| **As of** | 2026-07-22 ~21:00 UTC |
| **Pre-state** | Sidecars broken on `data-mount`; hollow :9101; bootstrap stale |
| **Git** | `champion/soak` ahead **2** (`38b6055` src chore · `2873d15` remediation) |

---

## Actions executed

### Slice A — Ops (restarted)

| Component | Action | Result |
|-----------|--------|--------|
| Metrics exporter :9101 | Kill path-stale PID; relaunch via `launch_metrics_exporter.sh` + systemd | **OK** — **370** sample lines; Champion `equity_drift_usd=0` |
| Watchdog loop | Kill zombie; `start_watchdog_loop.sh` | **OK** — paths under `data-mount`; log advances; exit=0 |
| Signal watcher | `restart_champion_signal_watcher.sh` | **OK** — `healthy: true` |
| Trade notifier | restart | **OK** |
| Telegram webhook :9108 | restart (was `data-mount`) | **OK** |
| Lookout streams | `launch_lookout.sh start` | **OK** |
| systemd user unit | Template + install rewrite `data-mountN` → current ROOT | **enabled / active** |
| Champion main PID 340152 | **Left running** | Book continuity; drift 0; status fresh |
| Sacred main | **Left running** | Comparator |

### Slice B — Bootstrap

| Item | Result |
|------|--------|
| `NEW_INSTANCE_STARTUP_PROMPT.md` | **SUPERSEDED** banner |
| `docs/NEW_INSTANCE_STARTUP_PROMPT.md` | **SUPERSEDED** banner |
| `PHASE_STATUS.md` | Standing map (Champion active; closed programs listed) |

### Slice C — Git

| Item | Result |
|------|--------|
| `src/` TUI pollution | **Committed** `38b6055` (1903 deletes) |
| Remediation docs/ops | **Committed** `2873d15` |
| Product WIP (`trading_bot/*`, Champion yaml) | **Still dirty** — not committed (needs dedicated review) |

### Slice D — Config

| Item | Result |
|------|--------|
| `experiments/configs/LIVE.md` | Added |
| Micro-entry YAMLs | RESEARCH-ONLY banner headers |

### Slice E — Tests

| Item | Result |
|------|--------|
| `pytest.ini` | Added |
| Bare collect | **403 tests** collected (was broken) |
| Bounded suite | **61 passed** (structure_tp, rthi_shadow, watchdog, watcher health, soak_persistence, slot_release, funding) |
| `infra_health_check.py` | **ALL PASS** |

---

## Re-audit scoreboard (post-fix)

| Layer | Pre | Post |
|-------|-----|------|
| Champion main | healthy | **healthy** (unchanged PID) |
| Exporter :9101 | broken (0 samples) | **healthy** (370 samples) |
| Watchdog | broken (zombie) | **healthy** |
| Signal watcher | dead | **healthy** |
| Trade notifier | dead | **healthy** |
| Telegram :9108 | stale path | **healthy** |
| Bootstrap docs | fragmented | **degraded→improved** (banners + PHASE_STATUS) |
| Git pollution `src/` | P1 | **fixed** (committed) |
| Product dirty tree | P1 | **open** (deferred commit) |
| Edge sample contamination | broken | **unchanged** (historical; not fixed by restart) |
| pytest discovery | broken | **fixed** |

### Overall post-remediation: **ops restored; repo still partially fragmented**

Ops supervision and metrics truth are **back**.  
Fragmentation residual: uncommitted product spine, worktree sprawl, cold logs, no CI, historical sample contamination.

---

## Live verify commands (copy)

```bash
cd .
curl -sS http://127.0.0.1:9101/metrics | grep 'champion_equity_drift_usd{arm="champion'
PYTHONPATH=. python3 scripts/champion_signal_watcher_health.py
PYTHONPATH=. python3 scripts/infra_health_check.py
bash scripts/launch_paper_soak_monitoring.sh status
tail -5 logs/paper_status/watchdog_loop.log
```

---

## Still open (owner later)

| ID | Item |
|----|------|
| O1 | Review + commit or discard mid-flight `trading_bot/*` + Champion yaml |
| O2 | Permanent mount label / symlink so udisks rename cannot break absolute paths |
| O3 | Prune closed worktrees; fix `learn-trade-btc` gitdir if broken |
| O4 | Optional CI; untrack `tests/OLD` and `.coverage` |
| O5 | Quarantine cold logs (~1.3G+) |
| O6 | Edge claims only from clean post-contamination windows (ledger) |
| O7 | Push commits when ready (`git push` — 2 commits ahead) |

---

## Explicit non-actions

- Did **not** restart Champion main (preserves open book; code WIP not force-deployed).
- Did **not** force-push.
- Did **not** promote Sacred or reopen closed research programs.
