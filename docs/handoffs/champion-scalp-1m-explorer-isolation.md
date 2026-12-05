# Champion Scalp 1m — Explorer Isolation Handoff

**Explorer report** · 2026-07-08  
**Project:** `.`  
**Sacred constraint:** Do **not** disturb live champion soak  
**Scope:** Verify champion process health; map arm/ledger/status namespaces; define zero-impact launch pattern for `champion_scalp_1m`

---

## Executive Summary

The live champion soak is **healthy and verified**. Running a parallel 1m scalp experiment on main **without code fixes will corrupt champion artifacts** — three persistence functions collapse custom arms into the `champion` namespace. Isolation requires a **git worktree**, **PR-1 ledger/status fixes**, and a **dedicated launcher** that never touches `launch_d1_soak.sh` or the champion watchdog restart path.

---

## Champion PID Verification (2026-07-08)

| Check | Result |
|-------|--------|
| PID file | `logs/paper_status/champion.pid` → **3066213** |
| Process alive | `ps -p 3066213` → **running** |
| Command line | `python3 main.py --config experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| Arm (config) | `champion_bc72h_progress_dynamic` |
| Primary TF | 15m + micro_confirmation on 1m |
| Status file | `logs/paper_status/champion_status.json` |
| Metrics port | `:9101` (champion + sacred exporter) |
| D2 gate | ~92h cumulative (>168h time gate passed) |

**Verification commands:**

```bash
cat logs/paper_status/champion.pid
# → 3066213

ps -p 3066213 -o pid,cmd
# → python3 main.py --config experiments/configs/...soak_dynamic_guards.yaml

ls -la logs/paper_status/champion_status.json
ls -la logs/paper_status/ledger/champion_*
```

**Preflight rule:** Any worktree soak launch must confirm champion PID is running and **not** the worktree PID before starting.

---

## Worktree Norms

Follows precedent from `docs/worktrees/GRC_BEAR_SPOT_WORKTREE.md` and `AGENTS.md` verification culture.

| Item | Value |
|------|-------|
| **Branch** | `experiment/champion-scalp-1m` |
| **Path** | `../worktrees/champion-scalp-1m` |
| **Bootstrap script** | `scripts/setup_champion_scalp_1m_worktree.sh` (new) |
| **Charter** | `docs/worktrees/CHAMPION_SCALP_1M_CHARTER.md` (new) |
| **Main-repo pointer** | `docs/worktrees/CHAMPION_SCALP_1M_POINTER.md` (new) |
| **Merge policy** | No merge to main until Phase 3 evidence; cherry-pick isolation fixes only if promoted |

### Worktree rules

1. **All code changes** for the experiment happen in the worktree branch — not on main while champion soak runs.
2. **Never** call `scripts/launch_d1_soak.sh` for the scalp arm — champion-only launcher.
3. **Never** add `champion_scalp_1m` to `paper_soak_watchdog.py` restart list.
4. **Never** edit champion config yaml or restart champion from worktree scripts.
5. Phase 0: worktree may exist; **zero** new soak processes until Phase 1 harness passes.

### Bootstrap (template)

```bash
./scripts/setup_champion_scalp_1m_worktree.sh

cd ../worktrees/champion-scalp-1m
git branch  # → experiment/champion-scalp-1m
```

---

## Launch Patterns

### Sacred — Champion (main repo, DO NOT TOUCH)

```bash
# scripts/launch_d1_soak.sh
start_one champion python3 main.py --config "$CHAMPION_CFG"
# CHAMPION_CFG = experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml
# PID → logs/paper_status/champion.pid
# Watchdog loop → paper_soak_watchdog.py --champion-only
```

### Sacred — Sacred volume arm (parallel, main repo)

```bash
start_one sacred env PAPER_SOAK_ARM=sacred python3 main.py --config "$SACRED_CFG"
# SACRED_CFG = experiments/configs/max_volume.yaml
# PID → logs/paper_status/sacred.pid
```

### Experiment — Scalp 1m (worktree only, Phase 2+)

```bash
# scripts/launch_champion_scalp_1m_soak.sh (new — NOT wired to watchdog)
PAPER_SOAK_ARM=champion_scalp_1m \
PAPER_STATUS_FILE=logs/paper_status/champion_scalp_1m_status.json \
python3 main.py --config experiments/configs/paper_stoch_minimal_v1_scalp_1m.yaml
# PID → logs/paper_status/champion_scalp_1m.pid
```

### Hard excludes

| Script / path | Reason |
|---------------|--------|
| `scripts/launch_d1_soak.sh` | Restarts champion; shares watchdog |
| `scripts/paper_soak_watchdog.py` (champion restart) | Would conflate arms |
| `scripts/post_burnin_restart.sh` | Champion burn-in paths |
| `scripts/restart_d1_after_halt.py` | Champion halt recovery |

---

## Arm Paths — Namespace Map

### Champion (live, sacred)

| Artifact | Path | Notes |
|----------|------|-------|
| Arm name (config) | `champion_bc72h_progress_dynamic` | Display/rich log subdirectory |
| Ledger prefix (collapsed) | `champion` | `resolve_soak_arm()` returns `"champion"` |
| Status | `logs/paper_status/champion_status.json` | Default for `paper_stoch_minimal*` configs |
| PID | `logs/paper_status/champion.pid` | ~3066213 |
| Rich signals | `logs/paper_rich/champion_bc72h_progress_dynamic/` | Arm-specific rich dir |
| Ledger closed trades | `logs/paper_status/ledger/champion_closed_trades.jsonl` | Collapsed prefix |
| Ledger ops counters | `logs/paper_status/ledger/champion_ops_counters.json` | Cumulative counters |
| Soak log | `logs/paper_status/champion_soak.log` | |
| Metrics | `:9101` | `scripts/champion_prometheus_exporter.py` |

### Scalp experiment (proposed, isolated)

| Artifact | Path | Notes |
|----------|------|-------|
| Arm name | `champion_scalp_1m` | Explicit in yaml + env |
| Ledger prefix | `champion_scalp_1m` | **After PR-1** — verbatim passthrough |
| Status | `logs/paper_status/champion_scalp_1m_status.json` | Explicit `paper_status_file` |
| PID | `logs/paper_status/champion_scalp_1m.pid` | **Not** `champion.pid` |
| Rich signals | `logs/paper_rich/champion_scalp_1m/` | After PR-1 rich path fix |
| Ledger closed trades | `logs/paper_status/ledger/champion_scalp_1m_closed_trades.jsonl` | |
| Ledger ops counters | `logs/paper_status/ledger/champion_scalp_1m_ops_counters.json` | |
| Soak log | `logs/paper_status/champion_scalp_1m_soak.log` | |
| Metrics | `:9103` | **Separate sidecar** — do not repoint `:9101` |

---

## P0 Risk — `resolve_soak_arm()` Ledger Collision

**This is the highest-priority isolation bug.** Without PR-1, launching `champion_scalp_1m` on main will write to champion ledger files.

### Current behavior

```49:64:trading_bot/soak_persistence.py
def resolve_soak_arm(config: Any = None) -> str:
    arm = (
        os.environ.get("PAPER_SOAK_ARM")
        or (getattr(config, "PAPER_SOAK_ARM", None) if config else None)
        or (getattr(config, "paper_soak_arm", None) if config else None)
    )
    if arm in {"champion", "sacred"}:
        return str(arm)
    config_path = str(...)
    if "max_volume" in config_path:
        return "sacred"
    return "champion"  # ← champion_scalp_1m becomes "champion" ledger prefix
```

**Impact:** `champion_scalp_1m` closed trades append to `ledger/champion_closed_trades.jsonl` — **corrupts champion audit trail**.

### Related collision paths

#### `resolve_status_path()` — status file routing

```27:50:trading_bot/status_snapshot.py
def resolve_status_path(config: Any) -> Path:
    override = os.environ.get("PAPER_STATUS_FILE") or ...
    if override:
        return Path(override)
    ...
    if "paper_stoch_minimal" in config_path or "minimal" in config_path:
        return DEFAULT_CHAMPION_STATUS  # ← scalp yaml would hit champion_status.json
```

**Mitigation (immediate):** Set explicit `paper_status_file` + `PAPER_STATUS_FILE` env at launch even before PR-1 merges.

#### `ledger_arm_from_status()` — rich log routing

```31:38:trading_bot/soak_event_scanner.py
def ledger_arm_from_status(arm: str) -> str:
    lowered = str(arm or "").lower()
    if lowered.startswith("champion") or lowered == "champion":
        return "champion"  # ← champion_scalp_1m collapses to champion
```

**Impact:** Prometheus event scanner and rich log paths misroute `champion_scalp_1m` signals.

#### `_sync_arm_pidfile()` — PID file scope

```57:61:trading_bot/status_snapshot.py
def _sync_arm_pidfile(status_path: Path, pid: int) -> None:
    arm = status_path.stem.removesuffix("_status")
    if arm not in ("champion", "sacred"):
        return  # ← custom arms don't get pid files synced
```

**Impact:** `champion_scalp_1m.pid` won't auto-sync without PR-1 extension.

### PR-1 fix pattern

| Legacy arm | Ledger prefix | Behavior |
|------------|---------------|----------|
| `champion` | `champion` | Unchanged |
| `sacred` | `sacred` | Unchanged |
| `champion_bc72h_progress_dynamic` | `champion` | **Preserve** existing mapping |
| `champion_scalp_1m` | `champion_scalp_1m` | **Verbatim passthrough** |
| Any new `paper_soak_arm` | same as arm name | Explicit namespace |

---

## Metrics — Port :9103 (Experiment Sidecar)

Champion and sacred share `:9101` via `scripts/champion_prometheus_exporter.py`.

| Port | Arms | Rule |
|------|------|------|
| `:9101` | `champion`, `sacred` | **Sacred — do not repoint** |
| `:9103` | `champion_scalp_1m` | New sidecar instance (PR-8 optional) |

**Launch pattern (Phase 2+):**

```bash
METRICS_PORT=9103 \
CHAMPION_ARM=champion_scalp_1m \
CHAMPION_STATUS_FILE=logs/paper_status/champion_scalp_1m_status.json \
python3 scripts/champion_prometheus_exporter.py &
```

**Grafana:** Add `$champion_arm` variable value `champion_scalp_1m`; do not modify default champion dashboard targets.

---

## Zero-Impact Checklist

Run before **any** worktree soak launch or PR merge that touches persistence:

### Process isolation

- [ ] Champion PID 3066213 running (`ps -p $(cat logs/paper_status/champion.pid)`)
- [ ] Champion cmd line matches `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`
- [ ] Worktree soak PID **≠** champion PID
- [ ] No second process writing `champion_status.json`

### File namespace isolation

- [ ] `paper_soak_arm: champion_scalp_1m` in experiment config
- [ ] `paper_status_file: logs/paper_status/champion_scalp_1m_status.json` explicit
- [ ] PID file: `champion_scalp_1m.pid` (not `champion.pid`)
- [ ] Ledger files: `champion_scalp_1m_*` (not `champion_*`) — requires PR-1
- [ ] Rich logs: `logs/paper_rich/champion_scalp_1m/` (not `champion_bc72h_progress_dynamic/`)

### Launcher isolation

- [ ] Using `launch_champion_scalp_1m_soak.sh` (worktree)
- [ ] **Not** using `launch_d1_soak.sh`
- [ ] Watchdog restart list does **not** include `champion_scalp_1m`
- [ ] `champion_soak_guard.sh` preflight passes (champion healthy, no ledger collision)

### Metrics isolation

- [ ] Experiment exporter on `:9103`
- [ ] `:9101` unchanged (champion + sacred)
- [ ] No env var overrides affecting main exporter

### Config isolation

- [ ] Champion yaml **unmodified** on main
- [ ] Experiment yaml only in worktree (until promotion)
- [ ] No edits to `scripts/launch_d1_soak.sh` champion paths

### Post-launch verification

```bash
# Champion untouched
stat logs/paper_status/champion_status.json  # mtime should not jump on scalp launch
ls -la logs/paper_status/ledger/champion_closed_trades.jsonl  # no concurrent writes from scalp

# Scalp isolated
ls -la logs/paper_status/champion_scalp_1m_status.json
ls -la logs/paper_status/ledger/champion_scalp_1m_*
curl -s http://127.0.0.1:9103/metrics | head
```

---

## Launch Script Pattern (PR-5 Template)

```bash
#!/usr/bin/env bash
# scripts/launch_champion_scalp_1m_soak.sh
# Detached soak launcher — champion_scalp_1m ONLY. Never call from champion watchdog.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
STATUS="$ROOT/logs/paper_status"
mkdir -p "$STATUS" "$STATUS/ledger" "$ROOT/logs/paper_rich/champion_scalp_1m"

CFG="${CFG:-experiments/configs/paper_stoch_minimal_v1_scalp_1m.yaml}"
ARM="champion_scalp_1m"
LOG="$STATUS/${ARM}_soak.log"
PIDFILE="$STATUS/${ARM}.pid"
STATUSFILE="$STATUS/${ARM}_status.json"

# ── Champion protection preflight ──
bash "$ROOT/scripts/champion_soak_guard.sh" || {
  echo "REFUSED: champion guard failed — aborting scalp launch" >&2
  exit 1
}

# ── Refuse if already running ──
if [[ -f "$PIDFILE" ]]; then
  old="$(cat "$PIDFILE")"
  if kill -0 "$old" 2>/dev/null; then
    echo "$ARM already running pid=$old"
    exit 0
  fi
fi

# ── Start detached soak ──
nohup env \
  PAPER_SOAK_ARM="$ARM" \
  PAPER_STATUS_FILE="$STATUSFILE" \
  python3 main.py --config "$CFG" \
  >>"$LOG" 2>&1 &

echo $! >"$PIDFILE"
echo "started $ARM pid=$(cat "$PIDFILE") config=$CFG"

# ── Optional metrics sidecar (port 9103) ──
if [[ "${START_METRICS:-1}" == "1" ]]; then
  METRICS_PORT=9103 \
  CHAMPION_ARM="$ARM" \
  CHAMPION_STATUS_FILE="$STATUSFILE" \
  nohup python3 "$ROOT/scripts/champion_prometheus_exporter.py" \
    >>"$STATUS/${ARM}_metrics.log" 2>&1 &
  echo $! >"$STATUS/${ARM}_metrics.pid"
  echo "started metrics sidecar pid=$(cat "$STATUS/${ARM}_metrics.pid") port=9103"
fi
```

### `champion_soak_guard.sh` (PR-5 companion)

```bash
#!/usr/bin/env bash
# Verify champion soak healthy; refuse if ledger collision risk detected.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CHAMPION_PIDFILE="$ROOT/logs/paper_status/champion.pid"

[[ -f "$CHAMPION_PIDFILE" ]] || { echo "MISSING champion.pid"; exit 1; }
CHAMPION_PID="$(cat "$CHAMPION_PIDFILE")"
kill -0 "$CHAMPION_PID" 2>/dev/null || { echo "Champion PID $CHAMPION_PID not running"; exit 1; }

# Cross-check status process_pid
python3 -c "
import json, sys
from pathlib import Path
p = Path('$ROOT/logs/paper_status/champion_status.json')
d = json.loads(p.read_text())
assert d.get('process_pid') == $CHAMPION_PID, 'status PID mismatch'
print('champion guard OK: pid=$CHAMPION_PID')
"
```

**Note:** Guard reads `champion.pid` + status cross-check — **not** hardcoded PID 3066213 (per design review Issue 2).

---

## PR Dependency Map (Isolation)

| PR | Isolation deliverable | Blocker for Phase 2? |
|----|----------------------|---------------------|
| PR-0 | Charter + worktree bootstrap | No (prep) |
| PR-1 | `resolve_soak_arm()`, `resolve_status_path()`, `ledger_arm_from_status()` | **Yes — mandatory** |
| PR-2 | Timeframe-aware soak metrics | Yes (meaningful telemetry) |
| PR-3 | Experiment config scaffold | No (harness can use env overrides) |
| PR-5 | Launcher + champion guard | **Yes — mandatory** |
| PR-8 | Grafana `:9103` template | No (optional) |

---

## References

| Document | Path |
|----------|------|
| Design document | `docs/plans/CHAMPION_SCALP_1M_DESIGN.md` |
| Design review (Issue 1, 2) | `docs/handoffs/champion-scalp-1m-design-review.md` |
| GRC worktree precedent | `docs/worktrees/GRC_BEAR_SPOT_WORKTREE.md` |
| Soak persistence | `trading_bot/soak_persistence.py` |
| Status snapshot | `trading_bot/status_snapshot.py` |
| Soak event scanner | `trading_bot/soak_event_scanner.py` |
| Champion launcher (sacred) | `scripts/launch_d1_soak.sh` |
| Timeframe explorer report | `docs/handoffs/champion-scalp-1m-explorer-timeframe.md` |
| Economics explorer report | `docs/handoffs/champion-scalp-1m-explorer-economics.md` |

---

*Explorer session 2026-07-08. Champion PID 3066213 verified healthy. PR-1 is mandatory before any Phase 2 soak.*