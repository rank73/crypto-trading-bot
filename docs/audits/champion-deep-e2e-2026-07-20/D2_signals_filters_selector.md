# D2 — Signal path, filters, micro-confirmation, selector, funnel fallacies

**Agent:** D2  
**Campaign:** `docs/audits/champion-deep-e2e-2026-07-20/`  
**Mode:** READ-ONLY  
**Repo:** `.`  
**Live snapshot:** `logs/paper_status/champion_status.json` (`written_at` ≈ `2026-07-20T16:47:42Z`)  
**Config:** `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`  
**Arm:** `champion_bc72h_progress_dynamic` · preset `stoch_rsi_ens`

---

## Verdict

| Dimension | Verdict |
|-----------|---------|
| **Primary 15m path honesty** | **Mostly sound** — closed-bar drop + `current_bar_only` + bar-open timestamps |
| **Selector / RSI weight** | **As designed for bear_trend** — Stochastic-only; RSI weight 0 is correct under selector, not a leak |
| **Funnel metrics** | **Degraded / misleading** — `rejection_rate_pct` and poll ratios are not conversion rates |
| **Filter stack** | **Order coherent but asymmetric accounting** — emit-once silent; stale poll-counted; harness entry skips silent |
| **Micro 1m** | **Code matches dual-timescale design**; grace window is tight (120s); status undercounts some vetoes |
| **Session economic funnel** | **Broken at entry boundary** — 4 unique longs survived filters and were attempted; **0 opened**; no rejection reason for the gap |

**Overall D2:** Signal *generation* and *filter labeling* are largely understandable; **measurement of the funnel is not honest**, and **attempted entries silently failing to open** is the session’s material P0/P1 at the signal→execution handoff (shared with D4).

---

## Live funnel truth (session)

| Stage | Value | Meaning |
|------:|------:|---------|
| Wall / poll loop | ~`market_data_interval_s=60` | Engine tick rate |
| `signals_batches` | **1189** | Polls where strategy returned a non-empty signal list **before** pre-exec filters |
| `signals_unique_15m` / `signals_in` | **4** | Unique `(symbol, side, 15m bar)` fingerprints that **survived all pre-exec filters** |
| `poll_to_unique_ratio` | **297.25** | Expected under re-poll + staleness (not a bug by itself) |
| `entries_attempted` | **4** | All 4 survivors reached harness attempt |
| `entries_opened` | **0** | **Silent post-filter failure** (not explained by `rejection_reason_counts`) |
| `rejections_total` | **600** | Mostly poll-level noise |
| `stale_signal` | **589** | Dominant |
| `short_trading_disabled` | **10** | Unique-ish short bars (spot) |
| `grc_defensive_rotation` | **1** | Real long veto |
| `rejection_rate_pct` | **15000.0** | `100 × 600 / 4` — **not a usable conversion metric** |
| Rich signals file | 4 lines in `logs/paper_rich/.../paper_signals_20260720.jsonl` | Matches unique=4 (post-filter observability) |
| Selector | `bear_trend` · enabled `Stochastic` · weights `Stochastic:1.0, RSI:0.0` | Matches seed |
| Open book | 1 long `:32` (entry 2026-07-19 12:15, bear_trend) | Restored; not from this session’s 4 attempts |

### Funnel narrative (honest)

```
15m stoch crossover (current closed bar)
  → re-emitted every ~60s while condition / cache holds
  → signals_batches++ per non-empty raw batch
  → freshness (age ≤ 22.5m from bar open)  → else stale_signal++ (every late poll)
  → emit-once (first fresh fingerprint only; re-emits silent)
  → blacklist / cooldown / conf / anti-chase / GRC / micro / short ban / entry guards
  → survivors: record_signals_emitted (unique_15m)
  → entries_attempted
  → harness process_execute_trades_signal
  → [OFTEN SILENT SKIP: fill integrity / rails / stale bridge df]
  → entries_opened (session: 0)
```

**Do not read** `rejections_total / signals_in` as “edge blocked by filters.”  
**Do read** unique_15m → attempted → opened as the only conversion chain that matters for edge sample size.

---

## Control-flow map (code → live)

```
engine loop
  signal_processor.get_strategy_signals
    StrategyManager.generate_all_signals
      closed-bar drop (measurement_integrity.drop_incomplete_bars)
      for strategy in strategies:
        _should_invoke_strategy (selector weight > 0)
        Stochastic/RSI generate_signals (current_bar_only=True)
      aggregate_signals_with_weights
        live HMM regime → apply_live_selector
        filter_signals_for_selector
        weighted vote → Weighted_Vote(...)
  engine: soak_metrics.signals_batches += 1  (if non-empty raw list)
  apply_live_pre_execution_filters (parity ON)
  record_signals_emitted (post-filter unique)
  apply_allow_short_trading_filter (again)
  execution.execute_signals → harness path
```

### Filter order (`apply_live_pre_execution_filters`)

1. **freshness** (`stale_signal` / `missing_timestamp`) — **counts rejections**  
2. **emit-once** — **silent** drop of same bar fingerprint  
3. research entry context  
4. regime strategy blacklist  
5. cooldown  
6. confidence (`SIGNAL_FILTERING.confidence_thresholds`)  
7. SMC (disabled live)  
8. anti-chase (reentry ceiling + extension guard)  
9. GRC structure (off) + defensive rotation (on, hybrid)  
10. micro confirmation (1m / grace)  
11. `allow_short_trading`  
12. live entry guards (caps / scale-in / ensemble vote / cooldowns)

Evidence: `trading_bot/live_signal_filters.py` `apply_live_pre_execution_filters` (~764–985).

---

## Findings

### F-D2-001 — Funnel fallacy: `rejection_rate_pct` and stale inflation

- **Severity:** P1  
- **Class:** measurement_lie | fallacy  
- **Claim:** Session `rejection_rate_pct=15000` and `rejections_total=600` vs `signals_unique_15m=4` are dominated by **per-poll `stale_signal` re-counts**, not unique decision rejections.  
- **Evidence:**
  - Live: `metrics.rejection_reason_counts.stale_signal=589`, `rejections_other=600`, `signals_in=4`.
  - Freshness: age > `bar_minutes * 1.5` (22.5m for 15m) → `record_rejection("stale_signal")` every poll (`live_signal_filters.py` 103–128).
  - Emit-once only runs **after** freshness and is silent (`133–157`).
  - `rejection_rate_pct = 100 * total_rej / max(signals_in,1)` (`soak_metrics.py` 198).
  - `signals_batches` counts raw non-empty batches **before** filters (`engine.py` 363–365).  
- **Impact:** Grafana/status “rejection rate” looks catastrophic; ops may chase non-problems; unique conversion looks worse than reality.  
- **Recommended action:** (do not execute)  
  - Report **unique-bar rejection reasons** separately from poll rejections.  
  - Or run emit-once before freshness and only count first stale once per fingerprint.  
  - Dashboard: primary conversion = `unique → attempted → opened`; demote `rejection_rate_pct`.

---

### F-D2-002 — `signals_unique_15m` is post-filter, not raw unique emits

- **Severity:** P1  
- **Class:** measurement_lie  
- **Claim:** Name implies bar-level strategy decisions; counter is **unique fingerprints that survived the entire pre-exec stack**.  
- **Evidence:** `engine.py` 381–398 — `record_signals_emitted(signals)` only after `apply_live_pre_execution_filters`.  
- **Impact:** Unique signals killed by GRC/micro/short/guards never appear in `signals_unique_15m`, so funnel understates opportunity and overstates “filter pass rate” when using unique as denominator.  
- **Recommended action:** Split metrics: `signals_unique_raw` (pre-filter emit-once) vs `signals_unique_actionable` (post-filter).

---

### F-D2-003 — Session: 4 filter survivors, 0 opens — silent harness/fill gap

- **Severity:** P0  
- **Class:** bug | measurement_lie  
- **Claim:** Four long signals fully cleared filters (rich jsonl + `entries_attempted=4`) but **none opened**, with **no** matching rejection reason (no `regime_*_cap`, no `extension_guard`, no `micro_veto`, no `low_confidence`).  
- **Evidence:**
  - `paper_signals_20260720.jsonl`: 4 longs @ 06:15, 07:00, 07:15, 07:30 UTC — `Weighted_Vote(long=1.0)`, conf 0.69–0.95, `bear_trend`.
  - Status: `entries_attempted=4`, `entries_opened=0`, rejection mix only stale/short/grc.
  - Harness path increments attempted then calls `process_harness_signal_dict` (`execution.py` 828–845).
  - `process_execute_trades_signal` can **return without open** on:
    - safety rails (DEBUG only),
    - **`apply_fill_mode_to_signal` → `None`** (`no_next_bar`, etc.) with DEBUG only (`vectorized_backtester.py` 756–767),
    - without calling `record_rejection`.
  - **Stale OHLCV on bridge:** `_ensure_harness_bridge(df)` **ignores** new `df` once bridge exists (`execution.py` 516–520); `HarnessExecutionBridge.process_signal` always uses `self.df` from init (`harness_execution_bridge.py` 89–95). Fresh fetch in `_execute_signals_harness` is discarded after first bridge create.  
- **Impact:** Economic sample starved; funnel claims “attempted” while market never gets a position; hard to audit without DEBUG logs.  
- **Recommended action:**  
  1. Always `bridge.df = df` (or rebuild) on each harness entry.  
  2. `record_rejection("fill_no_next_bar" | "safety_rails_*")` on silent skips.  
  3. Sync open book into harness before entry (`sync_open_positions_from_engine` is used on MTM/close, not clearly on every entry path).

---

### F-D2-004 — Selector + preset identity: `stoch_rsi_ens` loads RSI but live is Stochastic-only

- **Severity:** P2 (info for bear_trend; P1 if operators believe Champion yaml alloc is live)  
- **Class:** design_risk | measurement_lie  
- **Claim:** Factory loads Stochastic+RSI for `stoch_rsi_ens`, but **regime selector overwrites allocation from selected research YAML**. Live bear_trend → `research_bt_promoted_v1.yaml` → stoch-only → RSI weight 0. Champion yaml `bear_chop` RSI 0.35 is **not** the live source when selector is on.  
- **Evidence:**
  - Status: `selector_last_config=experiments/configs/research/research_bt_promoted_v1.yaml`, `selector_enabled_strategies=["Stochastic"]`, `selector_active_weights.RSI=0.0`.
  - `apply_live_selector` loads preset alloc, zeros non-enabled (`selector_runtime.py` 167–204).
  - `_should_invoke_strategy` skips weight≤0 (`strategy_manager.py` 179–210).
  - `research_bt_promoted_v1.yaml` all regimes: `enabled_strategies: [stochastic]`.
  - bear_chop selector cell points at `research_phaseb_opt_bc_v3_rap.yaml` which **does** enable `rsi_mean_reversion` 0.35 for bear_chop — so RSI is not always dead, only under current regime cell.  
- **Impact:** Comments/status `strategy_preset=stoch_rsi_ens` overstate ensemble activity in bear_trend; ops may expect RSI veto/vote that never runs.  
- **Recommended action:** Status field `effective_enabled_strategies` (already partially present) should be primary identity; document that Champion yaml `regime_strategy_allocation` is **shadowed** by selector preset when `enable_regime_selector: true`.

---

### F-D2-005 — RSI zero-weight: not costing on live path after selector apply; historical ERROR noise when invoked

- **Severity:** P2  
- **Class:** ops | design_risk  
- **Claim:** With RSI weight 0, strategy loop skips RSI (no signal leak into vote). When RSI **was** invoked (prior sessions / pre-skip), undersize raised **ERROR** (not RiskError), flooding error sweep.  
- **Evidence:**
  - Skip path: `_should_invoke_strategy` (`strategy_manager.py` 202–208).
  - `champion_errors.jsonl` (prior session): `Error in RSI: Size 0.00098… below minimum 0.001` spammed.
  - Exception path: non-`RiskError` → `logger.error` (`strategy_manager.py` 513–518).  
- **Impact:** No live vote contamination under current selector; residual risk if selector fails open (`selector_active=False` runs all strategies).  
- **Recommended action:** Treat undersize as RiskError/debug; ensure selector failure mode does not re-enable zero-intent strategies silently.

---

### F-D2-006 — Micro confirmation: 15m primary vs 1m overlay is honest in code; grace + status gaps

- **Severity:** P2  
- **Class:** design_risk  
- **Claim:** Micro does **not** generate primary signals; it veto/resizes at close. `require_close_alignment` uses bar_open+15m + grace (A2-003 fix). Early return `not_at_primary_close` **does not** increment `st.vetoes` in status snapshot, though `micro_veto` rejection can still be recorded when evaluate is called after emit-once.  
- **Evidence:**
  - Module docstring + `evaluate_signal` (`micro_confirmation.py` 1–9, 309–322, 461–497).
  - Config: `close_grace_seconds: 120`, `mode: filter_at_close`, `micro_interval: 1m`.
  - Live micro counts: pass=14, veto=0, last reasons `micro_confirmed` — consistent with only post-emit-once evaluations inside grace.  
- **Impact:** First poll must land within ~2 minutes after 15m close or micro vetoes; later fresh polls are emit-once silenced (never reach micro). Tight race with 60s poll.  
- **Recommended action:** Align loop to bar close + grace, or widen grace modestly; always count `not_at_primary_close` in micro status counters.

---

### F-D2-007 — Short ban triple-checked; label mis-tags as LiveEntryGuards

- **Severity:** P2  
- **Class:** fallacy | ops  
- **Claim:** Shorts correctly blocked (`allow_short_trading: false`); counted via `_record_guard_rejection` which logs **`[LiveEntryGuards]`** even for short filter. Engine may re-apply short filter; harness path has a third check.  
- **Evidence:**
  - Config `allow_short_trading: false`.
  - Live: 10× log `LiveEntryGuards] Reject … short_trading_disabled` (e.g. 09:30–17:45 local log lines).
  - Code: `apply_allow_short_trading_filter` → `_record_guard_rejection` (`live_signal_filters.py` 260–276, 352–367); engine re-apply (`engine.py` 433–438); harness (`execution.py` 821–827).  
- **Impact:** Log taxonomy confuses short policy with regime caps; double-count risk is low if first stage drops, but harness path could still count if shorts leak past pre-filter.  
- **Recommended action:** Dedicated log prefix `[ShortPolicy]`; only count once per unique bar.

---

### F-D2-008 — Weighted vote confidence is strongest-leg, not weight-averaged; size path multi-stage

- **Severity:** P2  
- **Class:** design_risk  
- **Claim:** Aggregated signal copies `confidence` from the highest-weight leg, not a weighted blend. Size is recomputed later in helpers/Kelly/harness; strategy-level size can be overwritten.  
- **Evidence:** `aggregate_signals_with_weights` builds `Signal(..., confidence=strongest_signal.confidence)` (`strategy_manager.py` 884–897). Live open `:32` conf 0.748 vs strategy confs often 0.95.  
- **Impact:** With stoch-only immaterial; with future multi-leg ens, conf can misrepresent vote strength.  
- **Recommended action:** Optional `confidence = Σ(w_i·c_i)/Σw_i` for multi-leg; document strongest-leg rule.

---

### F-D2-009 — Dual confidence thresholds (aggregate vol/trend vs live yaml regime keys)

- **Severity:** P2  
- **Class:** design_risk  
- **Claim:** Aggregate applies `REGIME_CONFIDENCE_*` keyed by vol/trend; live filter uses `signal_filtering.confidence_thresholds` with `bear_trend: 0.25`. Engine `min_signal_confidence` is set to `REGIME_CONFIDENCE_HIGH_VOL_STRONG_TREND` loaded from yaml key **`trending_high_vol`** (absent → **0.35 default**), not `bear_trend`.  
- **Evidence:**
  - Champion yaml thresholds: bear_trend 0.25, default 0.20; no `trending_high_vol`.
  - `config.py` maps `trending_high_vol` → `REGIME_CONFIDENCE_HIGH_VOL_STRONG_TREND` (default 0.35).
  - `engine.py` 129: `min_signal_confidence=REGIME_CONFIDENCE_HIGH_VOL_STRONG_TREND`.
  - Live filter uses yaml regime keys (`apply_live_regime_confidence_filter`).  
- **Impact:** Three gates with different keys; usually all pass for conf≥0.69 this session, but a signal at 0.30 could pass live bear_trend gate and fail engine min, or reverse depending on path.  
- **Recommended action:** Single SOT for live confidence — prefer yaml regime keys everywhere.

---

### F-D2-010 — High-vol + strong_trend aggregate can **disable Stochastic**

- **Severity:** P1 (conditional)  
- **Class:** design_risk | bug  
- **Claim:** Inside aggregation, if `vol_state=='high'` and `trend_state=='strong_trend'`, `disabled_strategies` includes `"Stochastic"` — contradictory to selector enabling Stochastic for that HMM regime.  
- **Evidence:** `strategy_manager.py` 829–834. Live currently `vol_state=medium` so **not active**.  
- **Impact:** If HMM/vol labeling flips to high+strong, Champion becomes signal-dark despite selector stoch-only.  
- **Recommended action:** Remove legacy disable list when regime selector is active, or align with selector enabled set.

---

### F-D2-011 — GRC defensive rotation is live and can veto longs (session n=1)

- **Severity:** info / P2  
- **Class:** design_risk  
- **Claim:** `grc_research.enabled: true`, structure_gate off, defensive_rotation hybrid (RSI≥50 + resistance + bear structure). One session rejection recorded.  
- **Evidence:** Champion yaml `grc_research`; `apply_grc_defensive_rotation` (`grc_research_filters.py` 91–150); live count `grc_defensive_rotation: 1`.  
- **Impact:** Real sample hygiene filter; correctly counted once if emit-once already applied.  
- **Recommended action:** Keep; ensure dashboards show GRC as intentional research gate, not “error.”

---

### F-D2-012 — Emit-once and metrics fingerprints are 15m-hardcoded

- **Severity:** info  
- **Class:** design_risk  
- **Claim:** `_signal_fingerprint` / `_bar_open_timestamp` use hardcoded 15m buckets (`soak_metrics.py` 10–54), matching Champion primary TF but not generic.  
- **Evidence:** `_PRIMARY_BAR_MINUTES = 15`.  
- **Impact:** Correct for this soak; wrong if primary TF changes without code change.  
- **Recommended action:** Derive bar minutes from config (same as freshness).

---

## Selector deep read (live)

| Field | Live | Source |
|-------|------|--------|
| HMM | label 1 → `bear_trend` | paper signals regime block |
| Selector config | `research_bt_promoted_v1.yaml` | `regime_to_best_cell.yaml` bear_trend.stochastic |
| Enabled | Stochastic only | preset alloc |
| RSI weight | 0.0 | zeroed non-enabled |
| Stoch params | hot-reloaded from selected preset | `_apply_stochastic_params` |
| Champion yaml alloc | **shadowed** | only used if selector off / empty |

RSI weight 0 is **expected**, not a bug, for current regime.

---

## Micro 1m vs 15m honesty checklist

| Claim | Code reality |
|-------|----------------|
| Primary thesis on 15m | Yes — strategies use `TIMEFRAME`/`BACKTEST_INTERVAL` 15m OHLCV; closed bar drop |
| 1m does not redefine 15m grid | Yes — micro docstring + filter_at_close only |
| Unfinished 15m bars not traded as finished | Yes — `CLOSED_BAR_SIGNALS_ONLY` default True |
| Micro can veto/reduce at close | Yes — `evaluate_signal` + size multiplier |
| Intrabar monitor does not early-enter | Yes — `refresh_intrabar` health only |
| Status always shows micro vetoes | **Partial** — early `not_at_primary_close` skips pass/veto counters |

---

## Zero-weight / double-count summary

| Concern | Result |
|---------|--------|
| RSI cost while weight 0 | Skipped after selector applied; no vote |
| RSI leak into Weighted_Vote | Blocked by `filter_signals_for_selector` + weights |
| Double rejection of same short | Unlikely if pre-filter drops first; triple check exists |
| Stale double-count | **Yes by design** — every late poll |
| Emit-once silent | Yes — intentional; not in rejection mix |
| Attempted without open | **Yes** — silent harness/fill (F-D2-003) |

---

## Ranked backlog (D2-owned / shared)

| ID | Sev | Title |
|----|-----|-------|
| F-D2-003 | **P0** | Silent entry skip after filter pass (stale bridge df + uncounted fill/rails) |
| F-D2-001 | **P1** | Stale poll inflation of rejection_rate |
| F-D2-002 | **P1** | unique_15m is post-filter only |
| F-D2-010 | **P1** | Aggregate may disable Stochastic under high+strong |
| F-D2-004 | **P2** | stoch_rsi_ens identity vs selector stoch-only |
| F-D2-006 | **P2** | Micro grace race + status undercount |
| F-D2-007 | **P2** | Short filter log taxonomy |
| F-D2-008 | **P2** | Confidence not weight-averaged |
| F-D2-009 | **P2** | Dual/triple confidence key spaces |
| F-D2-005 | **P2** | RSI undersize ERROR when invoked |
| F-D2-011 | info | GRC defensive rotation live |
| F-D2-012 | info | 15m fingerprint hardcode |

---

## Reproduction / evidence commands

```bash
# Live funnel
python3 -c "import json; m=json.load(open('logs/paper_status/champion_status.json')); print(m['metrics']); print(m.get('selector_last_regime'), m.get('selector_enabled_strategies'), m.get('selector_active_weights'))"

# Unique post-filter signals today
wc -l logs/paper_rich/champion_bc72h_progress_dynamic/paper_signals_20260720.jsonl
cat logs/paper_rich/champion_bc72h_progress_dynamic/paper_signals_20260720.jsonl

# Short / guard logs (session)
rg -n "short_trading_disabled|stale_signal|GRC|fill integrity|no_next_bar|AntiChase" logs/paper_status/champion_soak.log | tail -50

# Code anchors
rg -n "record_signals_emitted|signals_batches|stale_signal|apply_fill_mode_to_signal|_ensure_harness_bridge" trading_bot/
```

---

## Cross-links

| Agent | Overlap |
|-------|---------|
| **D1** | Control flow main→engine→strategy |
| **D3** | Entry guards, caps, slot release (downstream of filters) |
| **D4** | Harness fill, silent no_next_bar, ledger open sync — **owns fix for F-D2-003 mechanics** |
| **D5** | HMM vol/trend labels vs high+strong Stochastic disable |
| **D6** | Grafana rejection_rate panels, watcher signal file lag (`last_line_ts` 07:30 while soak continues) |

---

## Bottom line

1. **Funnel truth:** ~1189 poll re-emits → **4 unique filter survivors** → **4 attempts** → **0 opens**.  
2. **stale_signal ~589 is poll noise**, not “589 unique bad signals.”  
3. **RSI weight 0 under bear_trend selector is correct**; ensemble identity is mostly branding while selector is on.  
4. **Primary integrity risk is not strategy generation** — it is **silent failure after a green filter path** (harness df / next-open fill / uncounted rails), which starves the economic sample while status still looks “alive.”

*End D2 — read-only.*
