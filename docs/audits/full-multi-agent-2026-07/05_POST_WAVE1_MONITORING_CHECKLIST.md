# Post–Wave 1 Monitoring Checklist (Champion-Only)

**Status:** STANDBY — activate when user pings merge SHAs + Champion restart + soak start  
**Mode:** Read-only monitoring / advisory (orchestrator does not change code)  
**Hierarchy (binding):**

> **Champion Soak = single source of truth for live economics** (promotion/edge).  
> **H1 harness = offline gold** to beat/explain.  
> **Sacred = comparator only** (multi-market, different regimes, known issues) — never peer, never gate.  
> Other arms (GRC, micro, RTHI, …) = exploratory only.

| Primary config | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| Ledger | `logs/paper_status/ledger/champion_*.jsonl` |
| Status | `logs/paper_status/champion_status.json` |

---

## 0. Intake (user provides)

Record exactly:

| Field | Value (fill on ping) |
|-------|----------------------|
| Merge SHAs / stack tip | |
| Champion restart UTC | |
| Controlled soak start UTC | |
| `trailing_stop.enabled` | must be **false** |
| `strategy_preset` | must be **stoch_rsi_ens** |
| `enable_funding_accrual` | must be **true** |

**T0** = controlled soak start (prefer this over restart if they differ).  
**Pre-T0 ledger rows** = archaeology / contaminated for *new* validity; do not mix into post-fix edge claims.

---

## 1. Immediate health (T0 + 10–30 min)

Read-only checks only.

### 1.1 Process & identity

- [ ] Champion process running; PID matches `champion_status.process_pid` / pidfile  
- [ ] `config_path` ends with champion dynamic_guards yaml  
- [ ] `signal_identity` / `strategy_preset` / banner reflects **stoch_rsi_ens** (if PR6 landed)  
- [ ] `harness_execution_path` / exec helpers parity **true**  
- [ ] Kill switch **OFF**; equity drift **≈ $0**  
- [ ] Mode **paper**

### 1.2 Config confirmation (status or process cmdline)

- [ ] Trail off  
- [ ] Funding accrual on  
- [ ] IL off (still expected)

### 1.3 Wave 1 regression sentinels (hard fail if violated)

| Sentinel | Pass | Fail |
|----------|------|------|
| **Trail-off** | No **new** `exit_reason=trailing_stop` with `closed_at >= T0` | Any post-T0 trailing_stop |
| **Equity identity** | `equity_drift_usd == 0`, ledger realized ≈ status | Drift or ledger/status disagree |
| **Session counters (R1)** | `session_closed_trades` coherent with post-session ledger policy | Zeroed with stale session stamp / wild mismatch |
| **Freeze on opens** | Open ledger trades have SL/TP and `trailing_params.enabled == false` (sample) | Missing freeze; trail active on restored legs |

**On hard fail:** advisory halt recommendation — do not promote; request re-check of PR1/PR2 before continuing soak as evidence.

### 1.4 Soft notes (not automatic fail)

- [ ] `stale_restored_purge` at restart — expected ops noise if max age applies  
- [ ] `funding_paid == 0` on short holds — OK (PR4 path wired ≠ every trade funds)  
- [ ] Cap / same-side rejections — expected under guards  

**Sacred:** optional glance that process still up — **never** compare PnL/WR for pass/fail.

---

## 2. First post-fix status report (orchestrator delivers)

**Trigger:** user ping + soak has run a **reasonable period** (default targets below).

| Horizon | When to report | Purpose |
|---------|----------------|---------|
| **R0** | T0 + 30–60 min | Health only (sentinels) |
| **R1** | T0 + **24h** (or first ping if later) | First full post-fix status |
| **R2** | T0 + **72h** | Exit-mix / ops stability |
| **R3** | T0 + **7d** or n≥30 post-T0 closes | Early economic (still not promotion) |

If user pings after multi-day run, collapse R0+R1 into one report.

### Report template (Champion-only)

```markdown
# Post–Wave 1 Status — {date} (R#)

## Intake
- SHAs: ...
- Restart / T0: ...
- Config confirm: trail off / stoch_rsi_ens / funding on

## Health
- Process, drift, kill, DD
- Sentinel table (trail / equity / counters / freeze)

## Post-T0 closed trades only
- n, WR, sum/mean/median PnL
- exit_reason mix (SL/TP/max_hold/trail/purge/slot/manual)
- regime mix, side mix
- funding_paid sum / non-zero count
- PnL concentration (top-3 share)

## Vs H1 (descriptive only — not pass/fail yet)
- Exit mix gap (target direction: more SL/TP/max_hold, trail≈0)
- Regime gap (low_vol_ranging presence)

## Sacred (optional one line)
- Process up/down only — no economic ranking

## Verdict
- Wave 1 engineering: HOLD / REGRESSION / NEEDS EYES
- Evidence readiness for Wave 2: YES / NOT YET
- Blockers for v0.2 deep dives (if any)
```

### Trusted sources

| Trusted | Suspect |
|---------|---------|
| Champion closed JSONL with `closed_at >= T0` | Session counters alone |
| `equity_drift_usd`, ledger summary | Grafana gauges / rejection_rate_pct >100% |
| `exit_reason_counts` if present on status | Pre-T0 trail incident rows for *new* edge |

---

## 3. Ongoing daily habit (user or orchestrator on request)

```bash
# From repo root — read-only
python3 -c "
import json
from collections import Counter
from datetime import datetime, timezone
T0 = 'FILL_ISO_UTC'  # controlled soak start
st=json.load(open('logs/paper_status/champion_status.json'))
print('written', st.get('written_at'), 'pid', st.get('process_pid'))
print('pnl', st.get('realized_pnl'), 'open', st.get('open_positions'), 'drift', st.get('equity_drift_usd'))
print('exit_reason_counts', st.get('exit_reason_counts'))
rows=[]
for line in open('logs/paper_status/ledger/champion_closed_trades.jsonl'):
    if line.strip(): rows.append(json.loads(line))
post=[r for r in rows if str(r.get('closed_at') or r.get('exit_timestamp') or '') >= T0]
print('post_T0_n', len(post), 'trail', sum(1 for r in post if r.get('exit_reason')=='trailing_stop'))
print('reasons', Counter(r.get('exit_reason') for r in post))
"
```

Optional: `bash scripts/paper_soak_daily_cron.sh` if already in ops habit — still Champion-primary interpretation.

---

## 4. Graduation criteria (when to start Wave 2 / v0.2 deep work)

Wave 1 engineering **stable** if for post-T0 window:

1. **Zero** config-violating `trailing_stop` exits  
2. Equity drift remains **0** (or explained transient < threshold)  
3. Session/ops counters not contradicting ledger under R1  
4. Open freeze sample OK  
5. At least **several days** uptime or **≥10–15** post-T0 closes (whichever comes first for R1 narrative; Wave 2 wants more)

**Not required for Wave 1 pass:** positive PnL, H1 exit-mix match, n≥100, Sacred parity.

**Promotion / edge still blocked** until Wave 2+ bar (n≥100–150 clean, costs, WF).

---

## 5. Escalation

| Severity | Example | Advisory action |
|----------|---------|-----------------|
| P0-class | Trail exits with trail off; equity drift material | Recommend pause evidence soak; re-verify PR1/PR2 |
| P1 | Ledger/status diverge; harness desync after purge | Investigate before trusting n |
| P2 | Funding still always 0 after multi-day holds | Note for PR4 follow-up; not auto-fail trail work |
| INFO | Purge/slot/manual mix | Track; Wave 2 exit-fidelity |

---

## 6. Explicit non-goals of monitoring phase

- No strategy parameter tuning  
- No Sacred A/B promotion gates  
- No H1 re-baseline (Decision A)  
- No code changes by orchestrator unless user re-opens implement mode  
