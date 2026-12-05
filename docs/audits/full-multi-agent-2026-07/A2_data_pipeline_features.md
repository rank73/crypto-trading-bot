# A2 — Data Pipeline & Feature Integrity Audit (v0.1)


> **Hierarchy amendment (2026-07-14):** Champion Soak is the **single source of truth for live economics** (promotion/edge). Sacred = secondary comparator only (not peer/gold). Other soaks = exploratory. H1 harness = offline gold standard to beat/explain. See `03_STANDING_RULES_FOR_AGENTS.md`.

**Agent:** A2 (Data Pipeline & Feature Integrity)  
**Date:** 2026-07-14  
**Repo:** `.`  
**Primary scope:** Live champion BTC 15m paper path  
**Config:** `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`  
**Secondary:** H1 harness / historical DataLoader / rich-state / empirical tables (label **research-only**)

---

## Executive summary

The live champion path is **operationally wired** for public Binance OHLCV, 15m stoch, LiveRegimeService (HMM on), freshness + emit-once filters, micro-confirmation, and `ohlcv_cache_ttl_seconds: 0`. Several integrity gaps remain:

1. **Invariant #1 is not enforced in code** — `BACKTEST_FILL_MODE=open` is config/docs only; fills use signal close.
2. **Live signals evaluate the incomplete (forming) 15m bar** — no closed-bar gate before Stoch / HMM.
3. **Micro “bar close” alignment is wrong for Binance open-time stamps** — always true at `delta=0`.
4. **HMM 4h resample includes partial last bucket** on live windows.
5. **Missing `ohlcv_time.py` source** (only `.pyc`) breaks micro path if bytecode invalid.
6. **MockConnector OHLCV cache ignores TTL** (secondary if champion uses BinanceConnector).

H1 economic claims should treat **same-bar close fills** as a known optimistic bias vs true next-open; live may trade **mid-bar** on partial OHLCV unless mitigated by poll timing luck.

---

## Pipeline map (champion live)

```
Binance USDT-M klines REST (fapi)
  └─ BinanceConnector.fetch_ohlcv (TTL=0 → no hit cache; retries; circuit breaker)
       └─ StrategyManager.generate_all_signals
            ├─ default fetch limit=100 → if HMM need ≥200 bars → deep fetch limit=1000
            ├─ StochasticStrategy.generate_signals(current_bar_only=True)
            │     └─ run_stochastic_strategy_vectorized → price=close[i], ts=bar open_time
            ├─ LiveRegimeService.refresh (enable_live_hmm_regime: true)
            │     └─ HMM predict_regime_per_candle (15m→4h resample → map back)
            └─ aggregate_signals_with_weights + selector
       └─ live_signal_filters: freshness → emit-once → cooldown/conf → micro_confirmation
       └─ ExecutionEngine: market/limit + apply_entry_slippage
WebSocket: ticker only (MTM / micro spread) — not primary bar source
```

**Harness H1 (research):** `DataLoader` CSV → optional auto-sync → resample 1m→15m → `run_all_strategies_vectorized` + HMM per candle → `execute_trades` fill at `signal["price"]` (= close).

---

## Findings

### A2-001 — `BACKTEST_FILL_MODE` / next-open invariant not implemented

| Field | Value |
|-------|--------|
| **ID** | A2-001 |
| **Severity** | **P1** |
| **Scope** | **both** (H1 research + live parity claims) |
| **Component** | `vectorized_backtester.py` / `execution_helpers.py` / `docs/backtester-invariants.md` |
| **Claim** | Invariant #1 and config `backtest_realism.fill_mode: "open"` assert entries fill at **next candle open**. Runtime fill path uses `signal["price"]`, which stoch sets to **signal-bar close**. `BACKTEST_FILL_MODE` is loaded and printed by harness but **never read** in fill logic. |
| **Evidence** | `docs/backtester-invariants.md` §1; `config.yaml` / champion-adjacent configs `fill_mode: "open"`; `trading_bot/config.py` `BACKTEST_FILL_MODE`; `strategies/helpers/strategy_runners.py` stoch `'price': float(df['close'].iloc[i])`; `vectorized_backtester.py` `base_price = signal["price"]` → `fill_price = base_price * (1±slip)`; repo-wide grep: no consumer of `BACKTEST_FILL_MODE` outside config print. |
| **Impact on edge validity** | H1 (+$316 / 171t) is measured under **same-bar close fill**, not next-open. Mildly optimistic vs realistic post-close entry; **doc/code contradiction** undermines verification discipline. Live fills at post-decision market price (closer to next-open if decision is at close; worse if mid-bar). |
| **Hypothesis / recommendation** | Implement fill remapping: signal on bar `i` → entry at `open[i+1]` when `fill_mode=open`; drop last-bar signals; re-run H1 and report delta. Or update invariants if close-fill is intentional. |
| **Confidence** | **high** |
| **Cross-refs** | A5 (execution realism), A6 (H1 significance under corrected fills) |

---

### A2-002 — Live OHLCV includes incomplete forming 15m bar; Stoch uses it

| Field | Value |
|-------|--------|
| **ID** | A2-002 |
| **Severity** | **P1** |
| **Scope** | **live-champion** |
| **Component** | `connector.py` `fetch_ohlcv`, `strategy_manager.py`, `strategies/stochastic.py` |
| **Claim** | Binance klines always return the **current incomplete** candle as last row. No code drops/freezes last bar before signal generation. `StochasticStrategy` calls vectorized runner with `current_bar_only=True`, so decisions use forming bar H/L/C/V. |
| **Evidence** | `stochastic.py` L90–99 `current_bar_only=True`; `strategy_runners.py` L1177–1184 only emits when `i == len(df)-1`; connector builds candles from raw klines without closed-only filter; poll interval `strategy_signal_interval: 10` can fire mid-bar. |
| **Impact on edge validity** | Intra-bar Stoch crosses can fire and fill before bar close — **not** the closed-bar semantics of historical CSVs / H1. Increases soak vs H1 divergence risk (exit mix already differs per Jul 9 diagnostic). |
| **Hypothesis / recommendation** | Drop last kline unless `now >= open_time + bar_duration`, or only emit when wall-clock is within grace after bar close. Align micro + freshness to closed bar open_time. |
| **Confidence** | **high** |
| **Cross-refs** | A2-003, A3 (signal quality), A6 (soak≠H1) |

---

### A2-003 — Micro confirmation “primary bar close” check is incorrect for open-time timestamps

| Field | Value |
|-------|--------|
| **ID** | A2-003 |
| **Severity** | **P1** |
| **Scope** | **live-champion** |
| **Component** | `micro_confirmation.py` `is_on_primary_bar_close` |
| **Claim** | Function treats a signal as “at bar close” if `signal_ts` is within `grace_seconds` of its **floor-to-bar-open**. Binance / pipeline timestamps are **bar open times**, so `delta_s ≈ 0` always → check always passes. When it “fails”, micro **passes** with `not_at_primary_close_skip_micro` rather than vetoing. |
| **Evidence** | `micro_confirmation.py` L55–75, L296–306; champion yaml `require_close_alignment: true`, `close_grace_seconds: 120`; signal timestamps from OHLCV open_time path in strategy_manager. |
| **Impact on edge validity** | Micro overlay does **not** enforce decision-at-close. Config suggests a safety gate that is a no-op for open-time stamps; mid-bar entries not blocked. |
| **Hypothesis / recommendation** | Compare wall-clock to `signal_ts + bar_minutes`; require `0 ≤ now - bar_close ≤ grace`. Fail closed (veto/skip entry) when misaligned, not skip micro. |
| **Confidence** | **high** |
| **Cross-refs** | A2-002 |

---

### A2-004 — LiveRegimeService HMM vs `detect_regime` taxonomy (startup residual risk)

| Field | Value |
|-------|--------|
| **ID** | A2-004 |
| **Severity** | **P2** (mitigated when HMM healthy) / residual **P1** if HMM fails open |
| **Scope** | **live-champion** (research H1 already HMM-native) |
| **Component** | `regime_service.py`, `regime.py`, `strategy_manager.py` |
| **Claim** | Champion has `enable_live_hmm_regime: true` → primary path is 4-state HMM (`bear_chop` / `bear_trend` / `high_vol_chaos` / `low_vol_ranging`) via `map_hmm_label_to_regime`. Legacy `detect_regime` still emits composites (`medium_ranging`, `sideways_down` market_state). Fallback on hard HMM failure: last regime or default label 3 (`low_vol_ranging`), not always `detect_regime`. Exception path in aggregation can still call `detect_regime`. Dual defaults: `map_hmm_label_to_regime(NaN)=low_vol_ranging` vs `_map_hmm_label_to_regime_key(None)=bear_trend`. |
| **Evidence** | Champion yaml L32–33; `regime_service.py` L1–8, L51–70, L240–245; `regime.py` L96–118; `regime_utils.py` L35–36 vs L74–75; `NEW_INSTANCE_STARTUP_PROMPT.md` open issue on `sideways_down` logs. |
| **Impact on edge validity** | When HMM works: sizing/exits/selector align with H1 taxonomy. On fallback or legacy labels: wrong Kelly mult / conf thresholds / selector bucket; silent 1.0 mult if key unknown (invariant #4 risk). |
| **Hypothesis / recommendation** | Log `source` + regime on every entry; never attach `detect_regime` composites to signals when HMM flag on; unify NaN default to one canonical regime; alert if `source != hmm_live` for N consecutive cycles. |
| **Confidence** | **high** |
| **Cross-refs** | invariants §4–5; A4 (Kelly), A3 (selector) |

---

### A2-005 — HMM live window: incomplete last 4h bar + finite history

| Field | Value |
|-------|--------|
| **ID** | A2-005 |
| **Severity** | **P2** |
| **Scope** | **both** (live stronger; research CSV ends on closed bars) |
| **Component** | `regime_hmm.py` `resample_to_4h` / `predict_regime_per_candle`, `regime_service.py` |
| **Claim** | Live feeds ~1000×15m into HMM; `resample('4h')` includes **partial final 4h bucket** (current incomplete macro bar). Features (vol, ADX, range) use that partial OHLC. `merge_asof(backward)` maps 4h labels onto 15m without future 4h bars (good), but last incomplete 4h is still used. Live also uses **last label only** with optional stability; backtest uses full per-candle series. |
| **Evidence** | `regime_hmm.py` L42–49, L415–475, L523–528; `regime_service.py` L215–223 `labels.iloc[-1]`; `LIVE_HMM_REFRESH_BARS` / champion `live_hmm_refresh_bars: 1000`. |
| **Impact on edge validity** | Live regime can flip on partial 4h data vs closed-bar H1 labeling → different RAP / SL-TP / conf buckets for same calendar time. |
| **Hypothesis / recommendation** | Exclude incomplete 4h bucket (or hold previous label until 4h close). Compare live `champion_status` regime series to offline HMM on closed history for same window. |
| **Confidence** | **med-high** |
| **Cross-refs** | A2-004 |

---

### A2-006 — Freshness filter present but generous; no gap/staleness hard-stop on OHLCV stream

| Field | Value |
|-------|--------|
| **ID** | A2-006 |
| **Severity** | **P2** |
| **Scope** | **live-champion** |
| **Component** | `live_signal_filters.py`, `connector.py` |
| **Claim** | Freshness rejects signals older than `1.5 × bar_minutes` (22.5m on 15m) — good against multi-day replay bars. Does **not** verify that last OHLCV open_time is within one bar of wall clock. On fetch failure, connectors return **stale cache** or empty list; signals may skip or use old windows without a HALT. BinanceConnector respects `ohlcv_cache_ttl_seconds: 0` (no warm cache hit). MockConnector **always** cache-hits non-empty entries (no TTL) — dangerous if mock arm used. |
| **Evidence** | `live_signal_filters.py` L88–130; champion `ohlcv_cache_ttl_seconds: 0`; `connector.py` Binance L634–641 vs Mock L1205–1210, L1280–1287; `cache.py` has **no** TTL/expiry. |
| **Impact on edge validity** | Rare stale-window trades under outage; mock path can freeze features across polls. |
| **Hypothesis / recommendation** | Gate: last bar age > 2× interval → skip cycle + metric. MockConnector honor TTL like Binance. |
| **Confidence** | **high** |
| **Cross-refs** | A7 (resilience), A5 (connector) |

---

### A2-007 — Missing `ohlcv_time.py` source (bytecode-only)

| Field | Value |
|-------|--------|
| **ID** | A2-007 |
| **Severity** | **P2** |
| **Scope** | **live-champion** (micro confirmation / 1m overlay) |
| **Component** | `trading_bot/ohlcv_time.py` (missing), `micro_confirmation.py` |
| **Claim** | `micro_confirmation` imports `trading_bot.ohlcv_time.parse_ohlcv_timestamps`. Source file is **absent** from tree; only `ohlcv_time.cpython-313.pyc` and pytest cache nodeids for `test_ohlcv_freshness.py` (also missing source). Works only if matching CPython 3.13 bytecode remains. |
| **Evidence** | Import sites `micro_confirmation.py` L227–229, L330–332; directory listing: `.pyc` present, `.py` read fails; tests source missing. |
| **Impact on edge validity** | Micro 1m path can hard-fail or silently degrade after clean deploy / Python upgrade → different entry filter outcomes. |
| **Hypothesis / recommendation** | Restore `ohlcv_time.py` + `test_ohlcv_freshness.py` from VCS/history; add CI file-presence check. |
| **Confidence** | **high** |
| **Cross-refs** | A1 (code integrity), A7 |

---

### A2-008 — WebSocket is ticker-only; disconnect stops after max reconnects

| Field | Value |
|-------|--------|
| **ID** | A2-008 |
| **Severity** | **P3** |
| **Scope** | **live-champion** |
| **Component** | `websocket.py`, `connector.BinanceTickerWebSocket` |
| **Claim** | Primary candles are REST, not WS klines. WS feeds ticker for MTM/micro spread. On disconnect, exponential backoff then **stop permanently** after `max_reconnect_attempts` (10). Engine does not appear to respawn WS for the process lifetime. |
| **Evidence** | `connector.py` L1324–1398; `websocket.py` thin wrapper; champion `use_websocket: true`. |
| **Impact on edge validity** | Signals continue via REST; micro spread/momentum quality degrades; MTM may lag (ops/equity display), not core H1 edge path. |
| **Hypothesis / recommendation** | Infinite reconnect with cap delay; health metric `ws_connected`. |
| **Confidence** | **high** |
| **Cross-refs** | A7 |

---

### A2-009 — Historical DataLoader: NaN drop + resample, no gap fill; timestamps timezone-naive

| Field | Value |
|-------|--------|
| **ID** | A2-009 |
| **Severity** | **P2** research / **P3** live |
| **Scope** | **research-only** (primary H1); live uses exchange REST |
| **Component** | `data_loader.py`, `historical_data_sync.py` |
| **Claim** | Load path: CSV ms/s timestamps → sort → optional 1m→15m resample (`open first, high max, low min, close last, volume sum`) → drop all-NaN rows. **No** gap detection / reindex to regular grid. Timestamps are **naive** (UTC-intended but not `tz='UTC'`). `historical_data_sync` can gap-fill from futures API if `BACKTEST_AUTO_SYNC_DATA` on and staleness >6h — good for recency, not mid-series holes. Backtest also drops OHLCV NaN/Inf rows. |
| **Evidence** | `data_loader.py` L96–101, L193–236, L267–277; `vectorized_backtester.py` L96–110; `historical_data_sync.py` L1–30, L48–64. |
| **Impact on edge validity** | Missing bars silently stitch adjacent candles → distorted Stoch/ATR/HMM features around outages. TZ-naive compares can confuse freshness if mixed with tz-aware live stamps. |
| **Hypothesis / recommendation** | Assert max gap ≤ 1 bar on H1 window; `tz_localize('UTC')` at load; report gap count in harness JSON. |
| **Confidence** | **med-high** |
| **Cross-refs** | A6 (data quality) |

---

### A2-010 — SMC order-block uses `shift(-1)` (look-ahead) — research path

| Field | Value |
|-------|--------|
| **ID** | A2-010 |
| **Severity** | **P2** if SMC on; **INFO** for current champion |
| **Scope** | **research-only** (champion `smc_filters.enabled: false`) |
| **Component** | `execution_helpers.py` order block helper |
| **Claim** | Bullish/bearish OB flags use `shift(-1)` on impulse candles — classic look-ahead when used as a contemporaneous filter. |
| **Evidence** | `execution_helpers.py` L1968–1969; champion yaml `smc_filters` / `smc_confluence` disabled. |
| **Impact on edge validity** | Inflates filtered-signal quality in SMC-on research; not on current soak. |
| **Hypothesis / recommendation** | Redefine OB with causal lag only; regression-test SMC-on H1. |
| **Confidence** | **high** |
| **Cross-refs** | A3 |

---

### A2-011 — Rich-state parquet / IL / empirical tables not on live champion

| Field | Value |
|-------|--------|
| **ID** | A2-011 |
| **Severity** | **INFO** |
| **Scope** | **research-only** |
| **Component** | `intelligence_layer.py`, `rich_state_lookup.py`, harness IL block |
| **Claim** | Champion `intelligence_layer.enabled: false`. H1 harness can still apply IL/rich parquet when config enables it. Live champion features are pure OHLCV Stoch + HMM regime — **no** dense-state leak into soak. Risk is **research** misattribution if rich timestamps misaligned to signal bars. |
| **Evidence** | Champion yaml L93–97; `harness_signal_pipeline.py` L133–148; `vectorized_backtester.py` IL block L1078–1097. |
| **Impact on edge validity** | Positive for champion integrity isolation; research must keep IL off when claiming champion-equivalent H1. |
| **Hypothesis / recommendation** | Any promotion backtest must pin `intelligence_layer.enabled: false` matching soak. |
| **Confidence** | **high** |
| **Cross-refs** | A6, ablation memo |

---

### A2-012 — Dual HMM default mapping inconsistency

| Field | Value |
|-------|--------|
| **ID** | A2-012 |
| **Severity** | **P3** (sporadic) / **P2** if NaN regimes common |
| **Scope** | **both** |
| **Component** | `regime_utils.py` |
| **Claim** | `map_hmm_label_to_regime` defaults unknown/NaN → `low_vol_ranging`; `_map_hmm_label_to_regime_key` defaults None → `bear_trend`. Warmup NaNs early in series / live fallback can size/exit under different regimes depending on call site. |
| **Evidence** | `regime_utils.py` L35–50 vs L74–85; invariants §5 single source of truth partially violated in spirit. |
| **Impact on edge validity** | Edge cases mis-sized; can bias early-window research metrics. |
| **Hypothesis / recommendation** | Single default (prefer dominant `bear_trend` **or** safe `low_vol_ranging` with explicit policy); delete dual helpers or wrap one. |
| **Confidence** | **high** |
| **Cross-refs** | invariants §4–5 |

---

### A2-013 — Emit-once + freshness are real strengths for live bar alignment

| Field | Value |
|-------|--------|
| **ID** | A2-013 |
| **Severity** | **INFO** (strength) |
| **Scope** | **live-champion** |
| **Component** | `live_signal_filters.py` |
| **Claim** | With `enable_execution_helpers_parity: true`, stack applies freshness, per-bar emit-once fingerprint, blacklist, cooldown, confidence — reduces 10s poll spam into one decision per (symbol, side, bar). |
| **Evidence** | Champion yaml L35; `live_signal_filters.py` L133–157, L764–800; tests under `test_live_signal_filter_observability.py` (bytecode present). |
| **Impact on edge validity** | Prevents duplicate entries from poll re-emits; necessary for paper/H1 structural parity. |
| **Hypothesis / recommendation** | Keep; extend fingerprint to closed-bar id only after A2-002 fix. |
| **Confidence** | **high** |
| **Cross-refs** | D2.2 harness≡paper claim |

---

### A2-014 — Invariants checklist vs champion path (summary)

| Invariant | Champion / H1 status |
|-----------|----------------------|
| 1 Next-open fill | **FAIL** — A2-001 |
| 2 ATR before position | Out of A2 depth; not re-audited |
| 3 Position size floor last | Out of A2 depth (A4) |
| 4 Normalize regime keys | **Partial** — HMM path ok; legacy aliases incomplete for all `vol_trend` composites; A2-012 defaults |
| 5 Single HMM mapper | **Partial** — dual functions + dual defaults |
| 6 Unrealized EOP separate | Research harness; not live soak |
| 7 Verification discipline | Docs claim fill_mode open without code enforcement |

---

## Strengths

1. **Public futures klines** for paper OHLCV (venue-consistent with historical dumps / sync).
2. **Champion TTL=0** on BinanceConnector avoids warm-cache feature freeze.
3. **LiveRegimeService** with circuit breaker, stability bars, deep OHLCV for min bars — intentional H1 taxonomy alignment when model loads.
4. **Parity filter stack** (freshness + emit-once + execution_helpers) reduces live spam.
5. **Historical auto-sync** + soak bar recorder improve offline data recency for harness.
6. **IL/SMC/rich-state off** on champion — reduces research leak into soak.
7. **Explicit 15m primary + 1m micro overlay design** (intent correct even if close-gate buggy).

---

## Handoffs

| To | Items |
|----|--------|
| **A1 Architecture** | Missing `ohlcv_time.py` / test sources; Mock vs Binance connector dual path; cache without TTL abstraction |
| **A3 Strategy** | Incomplete-bar Stoch; `current_bar_only` live semantics vs vectorized full-history H1 |
| **A4 Risk** | Regime key defaults / normalize gaps affecting Kelly & SL/TP |
| **A5 Execution** | Fill mode unimplemented; live market fill timing vs next-open; slippage applied on top of close-based signal price |
| **A6 Stats** | Re-estimate H1 under next-open fills; quantify mid-bar live entries from soak ledgers (entry_ts vs bar_close) |
| **A7 Ops** | WS permanent stop; stale OHLCV metrics; regime `source` in status snapshot |

---

## Suggested verification (not run in this v0.1 pass)

```bash
# Confirm BACKTEST_FILL_MODE unused
rg -n "BACKTEST_FILL_MODE|fill_mode" trading_bot --glob '*.py'

# Confirm stoch price = close
rg -n "price.*close\.iloc" trading_bot/strategies/helpers/strategy_runners.py

# Closed-bar vs entry timestamps in soak ledger
# (entry_ts mod 15m should cluster at open if mid-bar; compare to bar close)
```

---

## Finding count

| Severity | Count |
|----------|-------|
| P0 | 0 |
| P1 | 3 (A2-001, A2-002, A2-003) |
| P2 | 6 (A2-004 residual, A2-005–007, A2-009–010) |
| P3 | 2 (A2-008, A2-012) |
| INFO | 2 (A2-011, A2-013) |

**Total: 14 findings** (A2-001 … A2-014 checklist row counts as doc mapping, not a separate defect ID beyond table).

---

*End A2 v0.1 — read-only audit; no code changes.*
