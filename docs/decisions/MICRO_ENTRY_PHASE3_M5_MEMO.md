# M5 Expectancy Skeptic Memo — Micro Entry Phase 3

| Field | Value |
|-------|--------|
| **Date** | 2026-07-16 |
| **Role** | M5 Quant Analyst & Expectancy Skeptic |
| **Program** | Micro Entry Research |
| **Confidence** | **High** on multi-window fragility claim · **Medium** on root cause (side/regime non-stationarity under swing exits) |

---

## Verdict

**PARK entry-only playbook adoption for soak.**  
Do **not** promote knob2/3/4 to paper arm. Do **not** claim multi-window fee-adjusted edge from regime entry filters alone on the champion swing-exit stack.

**S2 status (honest reading):**

| Gate | Same-window 60d best cell | Multi-window (60d+90d) |
|------|---------------------------|-------------------------|
| fee-adj net ≥ $0 | knob2_fixed **+$0.84** (bare pass) | **FAIL** — no cell green on both |
| mean net/trade ≥ −0.05% notional | pass on green cells | **FAIL** on red windows |
| pct_tech_win ≥ 30% | all cells ~46–50% | pass (quality rate ≠ $ expectancy) |

Kill criteria not fully tripped (best 60d not &lt; −$50; tech-win not &lt; 20%), but **scientific proceed for soak requires multi-window** — veto Phase 4.

---

## Entry families tested (≥3)

| # | Family | Mechanism | 60d net | 90d net | Note |
|---|--------|-----------|--------:|--------:|------|
| F1 | Soft size / conf | max_exposure + conf thresh | −6.04 (=C0) | — | **Inert** (conf already high) |
| F2 | bear_trend hard cut | `regime_strategy_blacklist` all strats | **+0.84** | **−17.77** | BT leak fixed via HMM-aware blacklist |
| F3 | low_vol SHORT veto | `regime_side_blacklist` | **−181.41** | **+184.11** | Classic window inversion |
| F4 | F2+F3 combined | both blacklists | **−174.22** | **+134.85** | Same inversion; 90d strong, 60d ruin |

**C0 reference (same calendar end as research runs):** 60d **−$6.04** · 90d **+$0.04**  
(Historical phase1 +$207 baseline is a **different end date** — not comparable.)

---

## Key evidence

1. **Path quality ≠ realized swing PnL.** Atlas showed high P(BE/tech) @60m for many buckets; champion exits (wide SL/TP, long hold) dominate $ outcome.
2. **Side edge flips across windows.**  
   - 90d C0: low_vol SHORT **−$54** (stoch SHORT −$71), LONG **+$59**  
   - 60d C0: low_vol LONG **−$76**, SHORT **+$87**  
   Vetoing shorts is 90d gold / 60d poison.
3. **Capacity substitution.** Killing bear_trend on 90d increased low_vol n (62→81) and low_vol SHORT damage (−54→−91) under F2 before F3.
4. **Blacklist leak (fixed).** Trade regime labeled from HMM; signal.regime often wrong/default for atr_squeeze → residual BT trades. Fixed in `filter_signals_by_regime_strategy_blacklist` via HMM resolution. Residual BT n=0 after fix.

---

## What not to do

- Soak any micro_entry arm on these knobs.
- Cherry-pick 90d F3 (+$184) without stating 60d −$181.
- Treat pct_tech_win ~50% as proof of micro edge (swing geometry).
- Merge blacklist/HMM filter changes to champion soak as “economic upgrade” without multi-window green.

---

## Recommended next research (not soak)

| Priority | Action | Why |
|----------|--------|-----|
| 1 | **Exit track** (S4): BE-lock / soft protect on C0 geometry — path labels say MFE clears 0.20–0.40% often; capture may need exit change not entry veto | Entry-only families exhausted for simple regime keys |
| 2 | **Path-conditioned entry** at signal time: use forward-labeller features (prior, dist_high, adverse) as *soft* scores with purged multi-window CV | Coarse regime×side is non-stationary |
| 3 | Keep tooling (labeller, buckets, side blacklist, HMM blacklist fix) as infrastructure | Valuable independent of promotion |
| 4 | Re-baseline C0 on locked calendar windows (start/end dates) for all future A/B | End-date drift destroyed comparability to phase1 +$207 |

---

## Artifacts

| Item | Path |
|------|------|
| Atlas | `logs/micro_entry_research/regime_entry_atlas.md` |
| Harness cells | `logs/micro_entry_research/harness/*.json` |
| Configs | `experiments/configs/paper_stoch_minimal_v1_micro_entry_playbook_v1_knob{2,3,4}.yaml` |
| HMM blacklist fix | `trading_bot/execution_helpers.py` (`_resolve_signal_regime_key_for_blacklist`) |
| Side blacklist | `trading_bot/execution_helpers.py` + `vectorized_backtester.py` + `config.py` |

---

## One-line north star update

> **Regime entry filters alone on swing champion exits are window-fragile; path atlas supports fee-clearance opportunity, but expectancy needs multi-window-stable selection or exit redesign — park soak.**
