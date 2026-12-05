# Champion Deep E2E Audit — Consolidated Report

**Campaign:** `docs/audits/champion-deep-e2e-2026-07-20/`  
**As of:** 2026-07-20 (~16:00–17:55 UTC)  
**Root:** `.`  
**Branch:** `champion/soak` @ `aade5c1`  
**Method:** Multi-agent team D1–D6 (read-only code + live state)  
**Rules:** AGENTS.md · Champion Program Spine  

---

## Executive verdict

| Layer | Verdict | One-line |
|-------|---------|----------|
| **Process / ops liveness** | **healthy** | PID alive, status fresh, equity drift $0, kill OFF, watcher healthy |
| **Architecture honesty** | **degraded** | Coherent loop; names and “harness parity” overclaim |
| **Signal → entry handoff** | **broken** | Session: 4 filter survivors → **0 opens** (silent post-filter skip) |
| **Exit-path fidelity** | **degraded / sample broken** | Canonical SL/TP/max_hold ≈ **8.6%** of closes |
| **Accounting (realized)** | **healthy** | Status ≡ ledger ≡ harness realized |
| **Accounting (costs)** | **degraded** | Funding $0; fee field labels; fill optimism |
| **Regime / dual-path** | **degraded** | Labels map OK; live ≠ offline H1 / research_bt birth path |
| **Observability truth** | **degraded** | Rejection rate / session counters lie; watchdog false ALERTs |

**Headline:** The Champion soak is **alive and accounting-clean on realized equity**, but it is **not a trustworthy economic vessel** right now: entries that pass filters can die silently at harness fill; restarts purge books before max_hold; lifetime exit mix is ops-dominated; funnel metrics and watchdog rules invent crises that are not process failures.

---

## Live snapshot (audit window)

| Item | Value |
|------|------:|
| PID | 14524 |
| Balance | ~$10,042 |
| Realized / uPnL | +$37.75 / ~+$4 |
| Equity drift | **$0** |
| Open | **1** long `BTC/USDT:32` (~28h, bear_trend) |
| Closed (ledger) | 35 |
| Session unique_15m | **4** |
| Session entries_opened | **0** |
| Session exits | **0** |
| Selector | bear_trend · Stochastic only |
| Canonical exit share | **~8.6%** |

---

## Critical fallacies (do not believe these)

| Fallacy | Reality |
|---------|---------|
| “YAML is `stoch_minimal` so pure stoch” | Live preset **`stoch_rsi_ens`** + regime selector cell YAML |
| “Harness path = full offline parity” | **Execution** harness only; signal birth differs (no live per-candle HMM on stoch) |
| “rejection_rate 15000% = broken filters” | Poll re-drops of same decision ÷ unique survivors |
| “max_hold 336h is the hold limit” | Restart **48h stale purge** kills books first |
| “+37 realized = clean edge” | Trail/purge/slot/manual dominate; **3 TP, 0 SL, 0 max_hold** |
| “Funding ON means costs included” | **$0** funding paid on 35 closes + multi-day open |
| “4 signals means 4 opportunities ignored by caps” | They reached harness; **opens silently failed** |
| “Restart clears rejection ALERTs” | Restarts **worsen** purge contamination |

---

## Ranked backlog

### P0 — fix / acknowledge before economic claims

| ID | Finding | Agents | Recommended action |
|----|---------|--------|-------------------|
| **P0-1** | **Silent entry death:** filter survivors (session n=4) reach harness; **0 opens**; fill/rails skips often **not** `record_rejection` | D2, D4 | Instrument skip reasons; fix stale bridge OHLCV refresh; never claim “no signals” when unique_15m>0 & entries=0 |
| **P0-2** | **48h stale restore purge vs 336h max_hold** — purges dominate; max_hold effectively dead under reboots | D3, D6 | Align purge age with max_hold **or** document max_hold as fiction under restarts; raise purge threshold |
| **P0-3** | **Canonical exit share ~9%** — sample is ops/contamination, not SL/TP vessel | D3, D6 | Edge claims only on filtered post-fix, post-purge-free windows |
| **P0-4** | **Live stoch signal birth lacks per-candle HMM** that offline/harness research path uses | D5 | Wire closed-bar HMM into live stoch **or** stop claiming H1/research_bt parity |

### P1 — high (bugs, lies, edge destruction)

| ID | Finding | Agents |
|----|---------|--------|
| **P1-1** | Confidence dual-stack: named `bear_trend: 0.25` overridden by hard floor `REGIME_CONFIDENCE_HIGH_VOL_STRONG_TREND` / `trending_high_vol` default **0.35** | D1, D2, D5 |
| **P1-2** | Selector is **partial graft** (weights + stoch params only); exits/micro/guards stay on Champion base YAML | D1, D5 |
| **P1-3** | Selector applied **after** signal gen → one-poll lag on regime flip | D5 |
| **P1-4** | Slot release truncates small winners (~0.4–0.7%) before 4% TP | D3 |
| **P1-5** | Funding accrual broken/zero despite flag ON | D4 |
| **P1-6** | Fee fields often `gross_pnl == pnl` while fees_paid > 0 (label honesty) | D4 |
| **P1-7** | Fill model: adverse slip OK; SL/TP at exact level; dense MTM vs bar backtest | D4 |
| **P1-8** | Funnel: `stale_signal` inflation; `signals_unique_15m` is **post-filter**; rejection_rate absurd | D2, D6 |
| **P1-9** | `session_closed_trades` dual-write: ops `or` treats ledger **0** as missing → false session closes | D6 |
| **P1-10** | Watchdog “poll inflation → restart” is **false prescription** | D6 |
| **P1-11** | `execution_dry_run` not fully enforced on all `place_order` paths (connector apiKey noise) | D4 |

### P2 — medium

| ID | Finding | Agents |
|----|---------|--------|
| **P2-1** | MockConnector banner vs Binance dry-run reality | D1 |
| **P2-2** | Residual `update_trailing_stop` ignores trail-off flag (return discarded — zombie) | D3 |
| **P2-3** | Engine-only exit poll omits max_hold kwargs (latent if harness path off) | D3 |
| **P2-4** | Silent 10% TP fallback if regime missing from exit map | D3 |
| **P2-5** | Micro 120s grace race with 60s poll; status may undercount micro vetoes | D2 |
| **P2-6** | Viterbi full-window redecode + incomplete 4h features vs offline labeling | D5 |
| **P2-7** | Weighted_Vote identity loses original strategy attribution | D1 |
| **P2-8** | Historical double-close / weak dedup residual risk | D4 |

### Info / green controls

- Equity drift $0; realized triple-agree  
- Kill switch OFF; harness_execution_path True  
- Trail-off sentinel for **new** trail closes post-session  
- Watcher healthy; lookout 12/12  
- RSI zero-weight skip working (no ERROR spam)  
- Closed-bar honesty on 15m primary path  
- Dual-TF micro intentional per spine  

---

## System map (one iteration, simplified)

```text
main.py (paper)
  → TradeEngine loop (~10s)
      → StrategyManager.generate_all_signals
           · selector weights (from prior aggregate)
           · class Stoch/RSI strategies (vectorized runners)
           · aggregate + apply_live_selector (AFTER gen)
      → live_signal_filters (stale, emit-once, conf, anti-chase, GRC, micro, shorts, guards)
      → harness execution bridge (entry/exit)
           · fill rails / next-bar / size  ← SILENT FAILS (P0-1)
      → status_snapshot + ledger + soak_metrics
  → exporter :9101 / Grafana / watcher / lookout
```

**Offline research path** (vectorized backtester / H1): different signal birth, often no micro/guards/GRC/slot/purge — **not** live Champion.

---

## Agent index

| File | Domain | Verdict |
|------|--------|---------|
| [D1_architecture_control_flow.md](./D1_architecture_control_flow.md) | Architecture | degraded |
| [D2_signals_filters_selector.md](./D2_signals_filters_selector.md) | Signals/filters | broken handoff / degraded metrics |
| [D3_risk_exits_slots.md](./D3_risk_exits_slots.md) | Risk/exits | degraded sample |
| [D4_execution_accounting.md](./D4_execution_accounting.md) | Execution/accounting | realized healthy / costs degraded |
| [D5_regime_dual_path.md](./D5_regime_dual_path.md) | Regime dual-path | degraded |
| [D6_live_integrity.md](./D6_live_integrity.md) | Live integrity | degraded |
| This file | Consolidation | **overall degraded** (entry path **broken**) |

---

## Suggested owner sequence (no code executed)

1. **Instrument + fix silent harness entry skips** (P0-1) — highest economic truth impact today.  
2. **Align restart purge age with max_hold** (P0-2) — or stop rebooting without exemption.  
3. **Unify confidence keys / floors** (P1-1).  
4. **Fix funnel metrics + watchdog ALERTs** (P1-8, P1-10) — stop false “restart now”.  
5. **Funding path repair** (P1-5) if costs matter for paper realism.  
6. **Live HMM birth vs offline** (P0-4) before any H1-parity language.  
7. **Do not** claim edge from all-time +$37 or trail/purge mix (P0-3).

---

## Explicit non-actions

- No soak restarts during this audit  
- No strategy redesign  
- No Sacred promotion  
- No H-1001 revival  

**Campaign status:** COMPLETE (audit phase). Remediation requires separate owner charter.
