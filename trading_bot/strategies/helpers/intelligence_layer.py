"""
Intelligence Layer — Rich Per-Candle State as Dynamic Soft Scorer

Core Philosophy (as directed):
- Legacy multi-strategy core generates the candidate volume ("way too many trades").
- The rich per-candle state (HMM regime + StateNative quality components + trajectory +
  hypothetical RR + entry_context + confirmation signals, etc.) provides the dynamic
  intelligence for soft decisions.
- This layer produces only soft outputs (adjusted confidence, size multiplier,
  preference score, skip probability). It never acts as a hard bouncer.

Design goal:
- Move away from hand-tuned heuristics.
- Use the actual rich labeled data produced by per_candle_replay + simulate-trades
  (or aligned backtest exports) to drive scoring in a data-driven way.

Current status (June 2026):
- This module is the designated integration point for rich per-candle state.
- Supports multi-period empirical tables (e.g. 2026 60d+180d aggregated from H1/H2 rich states
  when enriched volume baselines available; see build_empirical_intelligence_tables.py + merged
  rich at logs/rich_historical/combined_...).
- Basic empirical scorer (reliability-weighted using n_trades + win_rate for soft conf/size
  adjustments) + graceful fallbacks (no tables, low-sample, no rich_state, passthrough).
- When rich_state provided + tables loaded (auto via config or manual), uses data-driven path.
- Regime-Adaptive Ensemble / Dynamic Allocation (top-level addition): thin meta inside apply (after empirical)
  for dynamic soft relative strategy weighting based on current HMM regime + rich features (mq, hyp_rr)
  + 5y empirical tables (favor historically better strats within "bad" regimes). Flag under intelligence_layer.dynamic_ensemble.enabled.
  Always emits dynamic_ensemble_* audit fields + _dyn_ens_* reason tags. 100% soft, reversible, volume-first.
  See compute_dynamic_ensemble_weights + experiments/configs/regime_adaptive_ensemble_rich_60d.yaml + scripts/run_ensemble_verify.py.
"""

from typing import Dict, Any, Optional, Union
from pathlib import Path
import json
import logging

import pandas as pd  # only used for isna checks in helpers

logger = logging.getLogger(__name__)


def apply_intelligence_layer(
    signal: Dict[str, Any],
    rich_state: Optional[Dict[str, Any]] = None,
    config: Optional[Dict[str, Any]] = None,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """
    Soft Intelligence Layer powered by rich per-candle state.

    Args:
        signal: Legacy signal dict (must have at least 'regime', 'strategy', 'confidence').
        rich_state: Optional dict containing the full per-candle rich features for the
                    bar at decision time (from generate_per_candle_state / per_candle_replay).
                    Expected keys (when available):
                      - hmm_regime_label / regime
                      - market_quality_score, hypothetical_rr, trajectory_score, etc.
                      - quality_components (dict)
                      - confirmation signals
                      - entry_context (if not already in signal)
        config: Layer configuration (future: model weights, empirical tables, etc.)

    Returns:
        The (possibly modified) signal dict with soft intelligence outputs:
            - intelligence_adjusted_confidence
            - intelligence_size_multiplier
            - intelligence_reason / intelligence_score
            - (future) intelligence_preference, skip_probability, etc.
    """
    if logger is None:
        logger = globals().get("logger", logging.getLogger(__name__))

    regime = signal.get("regime", "unknown")
    if isinstance(regime, dict):
        regime = regime.get("regime", str(regime))

    strategy = signal.get("strategy") or signal.get("signal_type") or signal.get("strategy_name") or "unknown"
    base_conf = float(signal.get("confidence", 0.5))

    # Default: no change (passthrough until rich data-driven scorer is wired)
    adj_conf = base_conf
    size_mult = 1.0
    reason = "passthrough_no_rich_state"

    # Always init dyn/ensemble + bar fields defensively so they are present in downstream trade records,
    # CSV/JSON exports, and filters even in passthrough (!dyn_enabled), rich=None, or error paths.
    # This is required for the "always attach" audit fields below and for gov/observability on all runs.
    # (Part of ensemble top-level port + polish; keeps passthrough clean 1.0 / neutral.)
    dyn_ens_mult = 1.0
    dyn_ens_reason = "passthrough"
    bar_rescale = False
    bar_reason = ""
    dynamic_ensemble_bar_rescale = False
    dynamic_ensemble_bar_reason = ""

    # Initialize hmm_label from signal (for passthrough/upstream refine) or rich_state (preferred for decision view)
    hmm_label = signal.get("hmm_regime_label")
    if rich_state is not None:
        hmm_label = rich_state.get("hmm_label")

        # Compute quality bucket from real Batch2 market_quality_score if present (for quality-bucketed tables)
        hyp_rr = None
        mq = rich_state.get("market_quality_score")
        qb = None
        if mq is not None and not pd.isna(mq):
            if mq < 0.45:
                qb = "qlow"
            elif mq > 0.55:
                qb = "qhigh"
            else:
                qb = "qmed"

        # Clean multi-period load (from config if present) - graceful
        ensure_empirical_tables_loaded(config)

        # Prefer loaded empirical tables when available (the real data-driven path)
        if _empirical_tables is not None:
            adj_conf, size_mult, reason, p = _score_from_empirical_tables(hmm_label, strategy, base_conf, quality_bucket=qb, rich_state=rich_state)
            # Note: _score now also considers prior/adverse/atr buckets internally when present in rich_state/entry_context (finer keys for trouble stoch etc.)
        else:
            p = 0.5
            # Fallback to the previous rich-state heuristic (still better than pure manual guessing)
            hyp_long = rich_state.get("hypothetical_long", {}) or {}
            hyp_rr = hyp_long.get("rr") if isinstance(hyp_long, dict) else None

            if hmm_label == 3:  # low_vol_ranging
                if strategy in ("rsi", "stochrsi", "bollinger_bands", "retracement"):
                    adj_conf = min(0.95, base_conf * 1.20)
                    size_mult = 1.10
                    reason = "rich_data_low_vol_favor_mr_strategies"
                else:
                    adj_conf = max(0.20, base_conf * 0.80)
                    size_mult = 0.75
                    reason = "rich_data_low_vol_reduce_trend_following"
            elif hmm_label == 0:
                if hyp_rr is not None and hyp_rr >= 1.6:
                    adj_conf = min(0.92, base_conf * 1.05)
                    size_mult = 1.00
                    reason = "rich_data_bear_chop_good_hyp_rr"
                else:
                    adj_conf = max(0.15, base_conf * 0.78)
                    size_mult = 0.72
                    reason = "rich_data_bear_chop_cautious_default"
            elif hmm_label == 1:
                adj_conf = max(0.12, base_conf * 0.68)
                size_mult = 0.60
                reason = "rich_data_bear_trend_conservative"
            else:
                adj_conf = base_conf * 0.90
                size_mult = 0.85
                reason = "rich_data_other_regime_mild_conservative"

        if logger and logger.isEnabledFor(logging.DEBUG):
            logger.debug(f"IntelligenceLayer rich: hmm={hmm_label} hyp_rr={hyp_rr} qb={qb} → {reason}")

    else:
        # No rich state provided → stay neutral (the volume generation path)
        adj_conf = base_conf
        size_mult = 1.0
        reason = "no_rich_state_passthrough"

    # Cycle 2 integration refinement (targeted, experimental): when rich_state is present but we ended in a weak/ passthrough-like path
    # (no exact table hit or default rich handling), and this is stoch in bad regime + poor ctx, apply a conservative default
    # based on historical bad stoch P (~0.40 from prior tables/Phase1). This improves P usage in rich-present but low-match cases
    # without changing the main empirical path or adding hard filters. Soft only, size/conf *= , tagged in reason. Reversible.
    if rich_state is not None and strategy in ("stochastic", "stochrsi") and hmm_label in (0, 3):
        is_poor_ctx = (signal.get("prior_candle_return", 0) <= 0.0005) and bool(signal.get("adverse_momentum", False))
        if is_poor_ctx and size_mult > 0.75:  # only if not already strongly conservative from tables/Phase1
            size_mult = min(size_mult, 0.75)
            adj_conf = max(0.10, adj_conf * 0.90)
            reason = (reason or "") + "_rich_present_passthrough_conservative_bad_stoch_p0.40_cycle2"
            if logger and logger.isEnabledFor(logging.DEBUG):
                logger.debug(f"[Cycle2 integration] rich passthrough conservative for stoch bad poor: size={size_mult:.3f}")

    # Strategy refinement layer applied to upstream stoch v1 findings (post 2026-06 dedicated worktree + merge):
    # Upstream now attaches refinement_reasons tags (upstream_bad_setup_5c, upstream_tight_rng, upstream_vol_expand, mtf:counter_bias_20c_soft)
    # at signal birth for bad regimes (hmm 0/3). This is the "current findings". Layer (the established auto-refine mechanism from recent
    # core-legacy + multi-cycle refinement work) now uses presence of these tags as extra evidence for *additional* mild soft on
    # the already-flagged marginal stoch/stochrsi in bad. Conservative multipliers; soft-only + new tag; reversible. Run 1-2 cycles
    # (per user request) on post-merge data to check for further SL improvement in bad_stoch while preserving volume.
    ref_reasons = signal.get("refinement_reasons") or []
    if isinstance(ref_reasons, str):
        ref_reasons = []
    has_upstream_tag = any("upstream" in str(r) or "mtf:" in str(r) for r in ref_reasons)
    if has_upstream_tag and hmm_label in (0, 3) and strategy in ("stochastic", "stochrsi"):
        size_mult *= 0.90  # Cycle 2: slightly stronger extra layer refine on upstream v1 tagged findings (test for more improvement)
        adj_conf = max(0.10, adj_conf * 0.94)
        reason += "_layer_refine_extra_on_upstream_v1_tag_cycle2"
        print(f"[INTEL LAYER REFINEMENT on upstream v1] extra soft for tagged stoch bad: size now {size_mult:.3f} reason {reason}")

    # --- Thin regime-adaptive ensemble / dynamic allocation meta-layer (top-level addition, 2026-06) ---
    # Pure compute (below) called here if intelligence_layer.dynamic_ensemble.enabled (or equiv keys).
    # Reuses tables (final_5year_refined), _get_table_key, reliability, qb-from-mq logic.
    # Evidence-driven relative mults only (see compute docstring for stoch hmm0 qhigh n44 wr0.23 mean-2.14
    # vs macd hmm3 qhigh wr0.516 +1.27 etc from 5y tables). Rich mod via hyp_rr/mq.
    # 100% soft: *= on size (primary) + mild on adj_conf; appends _dyn_ens_... to reason; sets audit fields.
    # Reversible (flag default false -> passthrough); no hard drops; volume preserved (permissive base).
    # Called per-sig (rich context per bar); see vectorized_backtester post-IL group for shared ts ensemble view.
    # Defensive (post 2026-06 diagnosis): early unconditional hmm=None + local safe hmm = (rich or {}).get inside dyn + hardened try + safe layer attach.
    try:
        ilc = {}
        if hasattr(config, "INTELLIGENCE_LAYER"):
            ilc = getattr(config, "INTELLIGENCE_LAYER") or {}
        elif isinstance(config, dict):
            ilc = config.get("INTELLIGENCE_LAYER") or config.get("intelligence_layer") or {}
        dync = ilc.get("dynamic_ensemble") or ilc.get("regime_ensemble") or ilc.get("REGIME_ENSEMBLE") or {}
        dyn_enabled = bool(dync.get("enabled", False)) if isinstance(dync, dict) else False
        if dyn_enabled:
            # ultra-defensive: local hmm via (rich or {}) before ANY ref; supports rich=None + full Config + dyn flag (scoping exposure from harness/main IL)
            hmm = (rich_state or {}).get("hmm_label")
            if logger and logger.isEnabledFor(logging.DEBUG):
                logger.debug(f"DYN BLOCK ENTERED rich={rich_state is not None} dyn_enabled={dyn_enabled} hmm={hmm}")
            # Pass refinement_reasons (from upstream stoch quality tags, computed above) so dyn allocation
            # can apply extra conservative mod on tagged-weak strats in bad (synergy with prior refine programs).
            ens_w = compute_dynamic_ensemble_weights(hmm, rich_state, tables=_empirical_tables, refinement_reasons=ref_reasons)
            # norm to match table keys (e.g. 'stochastic' not 'stoch'; aligns w/ v2 exits)
            strat_norm = (strategy or "unknown").lower().strip().replace(" ", "_")
            if strat_norm in ("stoch", "stochastic_oscillator"):
                strat_norm = "stochastic"
            elif strat_norm in ("bollinger", "bbands"):
                strat_norm = "bollinger_bands"
            elif strat_norm in ("rsi_mean", "mean_reversion"):
                strat_norm = "rsi_mean_reversion"
            elif strat_norm in ("atr", "atr_squeeze", "squeeze_breakout"):
                strat_norm = "atr_squeeze_breakout"
            dyn_ens_mult = float(ens_w.get(strat_norm, ens_w.get(strategy, 1.0)))
            mq_val = (rich_state or {}).get("market_quality_score") or (rich_state or {}).get("layer_mq")
            mq_str = f"{float(mq_val):.2f}" if mq_val is not None else "na"
            dyn_ens_reason = f"_dyn_ens_hmm{hmm or -1}_mq{mq_str}_mult{dyn_ens_mult:.2f}"
            # mild *= ; size full mult, conf tempered (0.85 base +0.15*mult) to preserve volume
            size_mult = round(size_mult * dyn_ens_mult, 3)
            adj_conf = round(max(0.05, min(0.99, adj_conf * (0.85 + 0.15 * dyn_ens_mult))), 4)
            reason = (reason or "") + dyn_ens_reason
            if logger and logger.isEnabledFor(logging.DEBUG):
                logger.debug(f"IntelligenceLayer dyn_ens: {strat_norm}@{hmm} mult={dyn_ens_mult:.2f} ({dyn_ens_reason})")
    except Exception as e:
        # Graceful: never break volume/scoring on meta-layer issues (data-driven but optional). Harden: force safe 1.0 passthrough.
        dyn_ens_mult = 1.0
        dyn_ens_reason = f"_dyn_ens_error_{type(e).__name__}"
        if logger and logger.isEnabledFor(logging.DEBUG):
            logger.debug(f"[IntelligenceLayer dyn_ens] skipped gracefully: {e}")

    # Always return a copy with the intelligence fields populated
    out = dict(signal)
    out["intelligence_adjusted_confidence"] = round(adj_conf, 4)
    out["intelligence_size_multiplier"] = round(size_mult, 3)
    out["intelligence_reason"] = reason
    out["intelligence_success_prob"] = round(p, 4) if 'p' in locals() else None  # Phase1: historical bucket P(win) for the matched empirical key (used for conservative stoch bad+poor selectivity)

    if rich_state is not None:
        out["intelligence_rich_state_used"] = True
        # Attach decision-time rich info for audit and to align final trade records with what layer actually used.
        # This fixes order-of-operations where runner's per_candle regime/hmm (for signal['regime']) may differ
        # from the rich parquet's (used for empirical bucket lookup + qb). Now trades will carry the decision view.
        if "regime" in rich_state:
            out["layer_regime"] = rich_state.get("regime")
        out["layer_market_quality_score"] = rich_state.get("market_quality_score")
        out["layer_mq"] = rich_state.get("market_quality_score")
        # Future: out["intelligence_features"] = extract_key_features(rich_state)

    # layer_hmm attach made safe (always present; uses expr per spec) to defend even in rich=None paths or attach-before-rich-assign
    out["layer_hmm_label"] = hmm_label if rich_state is not None else None

    # Always attach dyn ensemble audit fields (even if passthrough) for observability/gov when flag considered.
    # Values reflect the meta decision (or neutral) for this signal/strat at its rich context.
    out["dynamic_ensemble_mult"] = round(dyn_ens_mult, 3)
    out["dynamic_ensemble_reason"] = dyn_ens_reason
    # (dynamic_ensemble_enabled derivable from config at call time; reason tag sufficient for per-sig audit)

    if logger.isEnabledFor(logging.DEBUG):
        logger.debug(f"IntelligenceLayer: {strategy}@{regime} "
                     f"conf {base_conf:.3f}→{adj_conf:.3f} size×{size_mult:.2f} ({reason})")

    return out


def batch_apply_intelligence_layer(
    signals: list,
    rich_states: Optional[list] = None,
    config: Optional[Dict[str, Any]] = None,
) -> list:
    """Batch version. If rich_states is provided it must be same length as signals."""
    if rich_states is None:
        rich_states = [None] * len(signals)
    return [
        apply_intelligence_layer(sig, rs, config)
        for sig, rs in zip(signals, rich_states)
    ]


# -----------------------------------------------------------------------------
# Data-Driven Scoring via Empirical Tables (new as of today)
# -----------------------------------------------------------------------------
_empirical_tables: Optional[Dict[str, Dict[str, Any]]] = None
_empirical_tables_path: Optional[str] = None


def load_empirical_tables(tables_path: Union[str, Path]) -> Dict[str, Dict[str, Any]]:
    """Load empirical (hmm_label, strategy) -> stats tables produced by build_empirical_intelligence_tables.py.

    Supports multi-period tables (e.g. 2026_60d_180d_aggregated or future cross-year from
    2025 H1/H2 rich states + volume baselines). Clean entry point for configs.
    """
    global _empirical_tables, _empirical_tables_path
    path = Path(tables_path)
    with open(path, "r") as f:
        _empirical_tables = json.load(f)
    _empirical_tables_path = str(path)
    print(f"[IntelligenceLayer] Loaded empirical tables from {path} ({len(_empirical_tables)} entries)")
    return _empirical_tables


def ensure_empirical_tables_loaded(config: Optional[Dict[str, Any]] = None) -> bool:
    """Clean auto-load for multi-period tables if not already loaded.

    If config (dict or Config obj) has INTELLIGENCE_LAYER / intelligence_layer with
    'empirical_tables_path', loads it. Graceful: returns False on any error (no crash).
    Call early in apply when rich_state present.
    """
    global _empirical_tables
    if _empirical_tables is not None:
        return True
    if config is None:
        return False
    try:
        il_cfg = {}
        if hasattr(config, "INTELLIGENCE_LAYER"):
            il_cfg = getattr(config, "INTELLIGENCE_LAYER") or {}
        elif isinstance(config, dict):
            il_cfg = config.get("INTELLIGENCE_LAYER") or config.get("intelligence_layer") or {}
        path = il_cfg.get("empirical_tables_path") or il_cfg.get("empirical_tables")
        if path:
            load_empirical_tables(path)
            return True
    except Exception as e:
        # Never break scoring on load issues
        print(f"[IntelligenceLayer] ensure load skipped (graceful): {e}")
    return False


def _get_table_key(hmm_label: Optional[int], strategy: str, quality_bucket: Optional[str] = None,
                     prior_sign: Optional[str] = None, adverse_flag: Optional[str] = None, atr_level: Optional[str] = None,
                     persistence_bucket: Optional[str] = None) -> str:
    hmm = int(hmm_label) if hmm_label is not None and not pd.isna(hmm_label) else -1
    base = f"hmm_{hmm}__{strategy}"
    if quality_bucket:
        base = f"{base}__{quality_bucket}"
    if prior_sign:
        base = f"{base}__{prior_sign}"
    if adverse_flag:
        base = f"{base}__{adverse_flag}"
    if atr_level:
        base = f"{base}__{atr_level}"
    if persistence_bucket:
        base = f"{base}__{persistence_bucket}"
    return base


def _score_from_empirical_tables(
    hmm_label: Optional[int],
    strategy: str,
    base_conf: float,
    quality_bucket: Optional[str] = None,
    overall_mean_pnl: float = -3.0,   # fallback if not in table metadata
    rich_state: Optional[Dict[str, Any]] = None,  # for auto_refine rich features
) -> tuple[float, float, str, float]:
    """Basic empirical scorer: uses multi-period tables for soft conf/size adjustments.

    Supports quality-bucketed tables (hmm__strat__qhigh etc) from real Batch2 market_quality_score.
    Tries full qb key first, falls back to base (hmm__strat) for graceful compat with older tables.
    Improvements (June 2026):
    - Incorporates win_rate + n_trades for reliability-weighted blending (classic empirical).
    - Low-sample guard (n<5): milder adjustments + "_lowsample" reason.
    - Graceful: all old fallbacks preserved; never worse than passthrough.
    - Extra soft prune for bad empirical buckets (stoch/macd + low_vol_ranging + qhigh/qmed):
      extra size/conf reduction on top of table (evidence from 2025 H1+May + 60d quality tables).
    """
    global _empirical_tables
    if _empirical_tables is None:
        return base_conf, 1.0, "no_empirical_tables_loaded", 0.5

    # Compute entry ctx buckets from rich_state / entry_context (prior/adverse/ATR + regime_persistence for richer tables)
    prior_sign = None
    adverse_flag = None
    atr_level = None
    persistence_bucket = None
    if rich_state:
        ec = rich_state.get("entry_context") or rich_state
        prior = ec.get("prior_candle_return") if isinstance(ec, dict) else rich_state.get("prior_candle_return")
        adverse = ec.get("adverse_momentum") if isinstance(ec, dict) else rich_state.get("adverse_momentum")
        atrv = ec.get("entry_atr") if isinstance(ec, dict) else rich_state.get("entry_atr") or rich_state.get("atr")
        pers = ec.get("regime_persistence") if isinstance(ec, dict) else rich_state.get("regime_persistence") or rich_state.get("rich_regime_persistence")
        try:
            if prior is not None:
                pv = float(prior)
                prior_sign = "prior_pos" if pv > 0.002 else ("prior_neg" if pv < -0.002 else "prior_flat")
        except: pass
        try:
            if adverse is not None:
                av = float(adverse) if not isinstance(adverse, bool) else (1.0 if adverse else 0.0)
                adverse_flag = "adv_yes" if av > 0.003 or (isinstance(adverse, bool) and adverse) else "adv_no"
        except: pass
        # simple atr level (relative not available here; use presence or let builder have done relative)
        if atrv is not None:
            try:
                atr_level = "atr_present"  # coarse; finer bins in rebuilt tables
            except: pass
        if pers is not None:
            try:
                p = int(pers)
                if p < 30: persistence_bucket = "pers_very_short"
                elif p < 120: persistence_bucket = "pers_short"
                elif p < 480: persistence_bucket = "pers_med"
                else: persistence_bucket = "pers_long"
            except: pass

    # Try finest key first (hmm__strat__qb__prior__adv__atr__pers), then drop pers, drop atr, drop adv etc for graceful
    key = _get_table_key(hmm_label, strategy, quality_bucket, prior_sign, adverse_flag, atr_level, persistence_bucket)
    entry = _empirical_tables.get(key)
    used_key = key
    if entry is None and (prior_sign or adverse_flag or atr_level or persistence_bucket):
        # drop persistence first (newest)
        key = _get_table_key(hmm_label, strategy, quality_bucket, prior_sign, adverse_flag, atr_level)
        entry = _empirical_tables.get(key)
        used_key = key
    if entry is None and (prior_sign or adverse_flag or atr_level):
        key = _get_table_key(hmm_label, strategy, quality_bucket, prior_sign, adverse_flag)
        entry = _empirical_tables.get(key)
        used_key = key

    # Quick forgiving key matching (option 1): tables built on mixed historical often have atr_nan (or low/med/high)
    # even when rich runs provide entry_atr. IL previously always set "atr_present" for present values, so
    # exact poor-ctx + pers rows (e.g. ...__atr_nan__pers_long) were never tried. This explicit variant
    # boosts hit rate on the useful differentiated rows without changing tables or coarsening.
    if entry is None and atr_level == "atr_present":
        key = _get_table_key(hmm_label, strategy, quality_bucket, prior_sign, adverse_flag, "atr_nan", persistence_bucket)
        entry = _empirical_tables.get(key)
        used_key = key
        if entry:
            used_key = key + "_forgiving_atr_nan"

    # Forgiving for missing adverse at rich scoring time (prior+pers are now in rich records; tables have adv_ terms).
    # Try common adv variants (esp adv_yes for poor-ctx bad setups) so we hit the differentiated pers+poor rows
    # and let their soft mults/exits (negative mean_pnl rows) kick in.
    if entry is None and persistence_bucket and not adverse_flag:
        for atry in ["adv_yes", "adv_no"]:
            if entry: break
            # Forgiving for regularised tables (drop-atr or with atr): try without atr first (matches no-atr keys), then atr_nan variant.
            for al in [None, "atr_nan"]:
                if entry: break
                key = _get_table_key(hmm_label, strategy, quality_bucket, prior_sign, atry, al, persistence_bucket)
                entry = _empirical_tables.get(key)
                used_key = key
                if entry:
                    used_key = key + "_forgiving_adv_" + atry + ("_atr_nan" if al else "_noatr")
                    break
    if entry is None and (prior_sign or adverse_flag):
        key = _get_table_key(hmm_label, strategy, quality_bucket, prior_sign)
        entry = _empirical_tables.get(key)
        used_key = key
    if entry is None and quality_bucket:
        key = _get_table_key(hmm_label, strategy, quality_bucket)  # qb only
        entry = _empirical_tables.get(key)
        used_key = key
    if entry is None:
        key = _get_table_key(hmm_label, strategy)
        entry = _empirical_tables.get(key)
        used_key = key
    if entry is None:
        if strategy == "stochastic":
            return base_conf * 0.7, 0.6, f"no_table_for_{used_key}_extra_prune_stoch_bad", 0.5
        return base_conf * 0.85, 0.80, f"no_table_for_{used_key}", 0.5

    mean_pnl = entry.get("mean_pnl", 0.0)
    n = int(entry.get("n_trades", 0))
    win_rate = entry.get("win_rate", 0.5)
    qb_in_entry = entry.get("quality_bucket")

    # Reliability factor (shrink extreme adjustments for small n; min 0.2 for stability)
    reliability = min(1.0, max(0.2, n / 15.0))

    # Low-sample guard: very conservative
    low_sample = n < 5

    if mean_pnl > 0:
        # Positive: mild boost scaled by win_rate and reliability
        boost = 1.0 + (0.10 + (win_rate - 0.5) * 0.20)  # 1.0-1.2 range
        size_mult = 1.0 + reliability * (min(1.4, boost) - 1.0)
        adj_conf = min(0.95, base_conf * (1.0 + reliability * 0.10))
        reason = f"empirical_positive_{used_key}_n{n}_wr{win_rate:.2f}"
    else:
        # Negative: scaled reduction, reliability tempers over-punish
        severity = max(0.5, min(0.9, 1.0 + (mean_pnl / 30.0)))
        size_mult = 1.0 + reliability * (severity - 1.0)
        adj_conf = max(0.15, base_conf * (1.0 + reliability * (severity - 1.0)))
        reason = f"empirical_negative_{used_key}_n{n}_wr{win_rate:.2f}"

    if low_sample:
        # Milder for low n (preserve volume while learning)
        size_mult = 0.5 + 0.5 * size_mult  # pull toward neutral
        adj_conf = 0.7 * base_conf + 0.3 * adj_conf
        reason += "_lowsample"
    if qb_in_entry:
        reason += f"_qb{qb_in_entry}"

    # Min-n threshold fix (from over-trading diagnosis): for buckets with very low sample (n<8),
    # apply stronger conservative size/conf reduction especially for stoch_bad in trouble regimes (hmm0/3).
    # This reins in unreliable empirical while preserving volume-first soft approach.
    if n < 8:
        if strategy == "stochastic" and (hmm_label in (0, 3) or (isinstance(hmm_label, (int, float)) and hmm_label in (0, 3))):
            size_mult = min(size_mult, 0.35)
            adj_conf = max(0.10, adj_conf * 0.75)
            reason += "_minn_strong_conservative"
        else:
            size_mult = min(size_mult, 0.50)
            adj_conf = max(0.20, adj_conf * 0.85)
            reason += "_minn_mild"

    # Consolidated evidence-based soft extra for bad stoch (main SL source in low_vol from all data/tables).
    # - If negative mean: extra
    # - If low wr (<0.4): extra (even positive mean)
    # Apply once, no duplicate tags. Always on top of table/lowsample; soft only.
    stoch_prune_applied = False
    if strategy == "stochastic":
        if mean_pnl < 0 or win_rate < 0.4:
            size_mult *= 0.65
            adj_conf = max(0.10, adj_conf * 0.85)
            reason += "_soft_prune_stoch_bad"
            stoch_prune_applied = True
            print(f"[INTEL LAYER SOFT PRUNE] triggered bad stoch: strategy={strategy} hmm={hmm_label} qb={quality_bucket or qb_in_entry} key={used_key} wr={win_rate} mean_pnl={mean_pnl} size now {size_mult:.3f}")

    # Additional always-extra for stoch (to ensure reduction on low_vol stoch regardless of bucket match in tables).
    # Only if not already pruned above.
    if strategy == "stochastic" and not stoch_prune_applied:
        size_mult *= 0.7
        adj_conf = max(0.15, adj_conf * 0.9)
        reason += "_extra_prune_stoch"
        print(f"[INTEL LAYER] extra prune stoch (always): size now {size_mult:.3f} reason {reason}")

    # Phase 1 refined prototype (2026-06, per user refinement request): more effective at capturing low-P signal
    # within bad+poor for stochastic.
    # - Slightly higher threshold (0.45) to be less brittle to small-n variance in fine buckets.
    # - Smoothing/blending at coarser "bad stoch" level when n small (<8): effective_P = 0.7 * win_rate + 0.3 * 0.40
    #   (0.40 is historical coarse bad-regime stoch P from attribution/3-win data).
    # - Still fully bucket-aware for the actual P used in reason/audit.
    # - Extra factor remains conservative 0.75.
    # - Only for stoch in bad+poor (is_bad from hmm, is_poor from rich/entry_context).
    # Uses existing table win_rate as base P. Soft only, on top of all prior prunes.
    # Attach P (the effective one) for audit.
    if strategy == "stochastic":
        is_bad = False
        if hmm_label is not None:
            try:
                is_bad = int(hmm_label) in (0, 3)
            except:
                pass
        is_poor = False
        if rich_state:
            ec = rich_state.get("entry_context") or rich_state
            prior = ec.get("prior_candle_return") if isinstance(ec, dict) else rich_state.get("prior_candle_return")
            adverse = ec.get("adverse_momentum") if isinstance(ec, dict) else rich_state.get("adverse_momentum")
            try:
                pval = float(prior) if prior is not None else 0.0
                aval = float(adverse) if adverse is not None else (1.0 if bool(adverse) else 0.0)
                is_poor = (pval <= 0.0005) and (aval > 0)
            except:
                pass
        if is_bad and is_poor:
            eff_p = win_rate
            if n < 8:
                eff_p = 0.7 * win_rate + 0.3 * 0.40  # blend to coarse bad-stoch historical P
            if eff_p < 0.45:
                extra = 0.75
                size_mult *= extra
                adj_conf = max(0.10, adj_conf * 0.85)
                reason += f"_phase1_refined_low_p_eff{eff_p:.2f}_wr{win_rate:.2f}"
                print(f"[PHASE1 REFINED] extra down stoch bad+poor: eff_P={eff_p:.3f} (wr={win_rate:.3f}, n={n}<8 blended) factor={extra} size now {size_mult:.3f}")

    # Automatic refinement (work-tree 2026-06 + extension for upstream v1): evidence-based soft from 5y + now also on upstream stoch v1 tags (the current post-worktree findings). Use rich hyp/mq + presence of runner upstream_* / mtf tags for extra layer soft on flagged bad stoch. Soft only. See STRATEGY_REFINEMENT_WORKTREE_PLAN.md "Applying Strategy Refinement Layer to Upstream Stoch v1".
    if hmm_label in (0, 3) and strategy == "stochastic":
        hyp = None
        mq = None
        if rich_state:
            hyp = rich_state.get("hypothetical_rr") or rich_state.get("rich_hyp_rr_long")
            if isinstance(hyp, dict): hyp = hyp.get("rr")
            mq = rich_state.get("market_quality_score") or rich_state.get("rich_market_quality_score")
        # Fallbacks / proxies
        try:
            hyp = float(hyp) if hyp is not None else 2.3
        except:
            hyp = 2.3
        try:
            mq = float(mq) if mq is not None else 0.58
        except:
            mq = 0.58
        if hyp < 2.3 or mq < 0.58:  # evidence-derived thresholds from 5y patterns
            size_mult *= 0.68
            adj_conf = max(0.12, adj_conf * 0.86)
            reason += "_auto_refine_stoch_bad_hyp_mq_5y_evidence"
            print(f"[INTEL LAYER AUTO REFINE] stoch bad evidence: hmm={hmm_label} hyp={hyp:.2f} mq={mq:.2f} size now {size_mult:.3f}")
    elif hmm_label in (0, 3) and strategy in ("macd", "stochrsi"):
        # Mild relative soft boost for better baseline performers in bad (from 5y: lower SL, higher WR)
        hyp = None
        if rich_state:
            hyp = rich_state.get("hypothetical_rr") or rich_state.get("rich_hyp_rr_long")
            if isinstance(hyp, dict): hyp = hyp.get("rr")
        try:
            hyp = float(hyp) if hyp is not None else 2.0
        except:
            hyp = 2.0
        if hyp >= 2.0:
            size_mult = min(1.25, size_mult * 1.12)
            adj_conf = min(0.95, adj_conf * 1.08)
            reason += "_auto_refine_boost_better_in_bad_5y_evidence"

    # Cycle 1: soft for new strats (rsi_mean high volume but high SL in bad per 5y; atr worst SL)
    if hmm_label in (0, 3):
        if strategy == "rsi_mean_reversion":
            hyp = None
            mq = None
            if rich_state:
                hyp = rich_state.get("hypothetical_rr") or rich_state.get("rich_hyp_rr_long")
                if isinstance(hyp, dict): hyp = hyp.get("rr")
                mq = rich_state.get("market_quality_score") or rich_state.get("rich_market_quality_score")
            try: hyp = float(hyp) if hyp is not None else 2.3
            except: hyp = 2.3
            try: mq = float(mq) if mq is not None else 0.58
            except: mq = 0.58
            if hyp < 2.3 or mq < 0.58:
                size_mult *= 0.85  # Cycle2: milder (from cycle1 0.72; small n showed no big lift, keep volume)
                adj_conf = max(0.12, adj_conf * 0.92)
                reason += "_cycle2_refine_rsi_mean_milder_5y"
        elif strategy == "atr_squeeze_breakout":
            # Cycle2: milder for atr
            size_mult *= 0.88
            adj_conf = max(0.12, adj_conf * 0.90)
            reason += "_cycle2_refine_atr_milder_5y_evidence"

    return round(adj_conf, 4), round(size_mult, 3), reason, win_rate


# -----------------------------------------------------------------------------
# Helper for future data-driven implementation
# -----------------------------------------------------------------------------
def extract_rich_features(rich_state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize the rich per-candle record into a flat feature dict that can be
    fed to empirical tables or a lightweight model.
    """
    features = {}

    # HMM / regime
    features["hmm_regime"] = rich_state.get("hmm_regime_label") or rich_state.get("regime")

    # Core quality signals (these are the dynamic ones we want to use)
    for k in ["market_quality_score", "hypothetical_rr", "trajectory_score",
              "confirmation_score", "state_edge"]:
        if k in rich_state:
            features[k] = rich_state[k]

    # Quality components (if present as dict)
    qc = rich_state.get("quality_components", {})
    if isinstance(qc, dict):
        for k, v in qc.items():
            features[f"qc_{k}"] = v

    # Entry context (always useful)
    ec = rich_state.get("entry_context", {})
    if isinstance(ec, dict):
        features.update({f"ec_{k}": v for k, v in ec.items()})

    return features


# -----------------------------------------------------------------------------
# Exits Lever v2: Lookup-Driven Soft SL/TP Adjustments (5y empirical tables + rich)
# Mirrors Intelligence Layer exactly: same load/ensure/_get_table_key, reliability-weighted
# from historical similar (hmm, strategy, qb) trades, modulated by current rich features
# (mq, hyp_rr, adverse, prior etc). Pure soft mults + tagged reasons only. No hards.
# Reuses table stats (wr, mean_pnl, n) as proxy for "exit risk of similar past trades".
# -----------------------------------------------------------------------------

def compute_soft_exit_adjust_from_empirical(
    hmm_label: Optional[int],
    strategy: str,
    rich_state: Optional[Dict[str, Any]] = None,
    base_sl_pct: float = 0.05,
    base_tp_pct: float = 0.10,
    overall_ref_mean_pnl: float = -1.5,  # conservative fallback (from 5y ~ -1 to -2 in bad)
) -> Dict[str, Any]:
    """
    v2 exits: evidence-based soft SL/TP from 5y tables + rich at entry.
    Returns dict with adjusted sl_pct/tp_pct (or mults) + 'exit_intelligence_reason'.
    Always safe: returns neutral (1.0x) or mild on missing data.
    """
    global _empirical_tables
    result = {
        "sl_pct": base_sl_pct,
        "tp_pct": base_tp_pct,
        "sl_mult": 1.0,
        "tp_mult": 1.0,
        "exit_intelligence_reason": "passthrough_no_tables_or_data",
    }

    if _empirical_tables is None:
        return result

    # Compute qb same as Layer (from rich or layer_mq)
    mq = None
    hyp = None
    adverse = None
    prior = None
    if rich_state:
        mq = rich_state.get("market_quality_score") or rich_state.get("layer_market_quality_score") or rich_state.get("rich_market_quality_score")
        hyp = rich_state.get("hypothetical_rr") or rich_state.get("rich_hyp_rr_long")
        if isinstance(hyp, dict):
            hyp = hyp.get("rr")
        # From entry_context / enriched rich
        ec = rich_state.get("entry_context") or rich_state
        adverse = ec.get("adverse_momentum") if isinstance(ec, dict) else rich_state.get("adverse_momentum")
        prior = ec.get("prior_candle_return") if isinstance(ec, dict) else rich_state.get("prior_candle_return")

    qb = None
    if mq is not None and not pd.isna(mq):
        try:
            mq = float(mq)
            if mq < 0.45:
                qb = "qlow"
            elif mq > 0.55:
                qb = "qhigh"
            else:
                qb = "qmed"
        except Exception:
            qb = None

    # Normalize strategy (Layer uses 'strategy' or 'strategy_name')
    strat = (strategy or "unknown").lower().replace(" ", "_")
    if strat in ("stoch", "stochastic_oscillator"):
        strat = "stochastic"

    # Compute ctx buckets (same as Layer scorer) for finer empirical exit lookup; now incl persistence
    prior_sign = adverse_flag = atr_level = persistence_bucket = None
    if rich_state:
        ec = rich_state.get("entry_context") or rich_state
        prior = ec.get("prior_candle_return") if isinstance(ec, dict) else rich_state.get("prior_candle_return")
        adverse = ec.get("adverse_momentum") if isinstance(ec, dict) else rich_state.get("adverse_momentum")
        atrv = ec.get("entry_atr") if isinstance(ec, dict) else rich_state.get("entry_atr") or rich_state.get("atr")
        pers = ec.get("regime_persistence") if isinstance(ec, dict) else rich_state.get("regime_persistence") or rich_state.get("rich_regime_persistence")
        try:
            if prior is not None:
                pv = float(prior)
                prior_sign = "prior_pos" if pv > 0.002 else ("prior_neg" if pv < -0.002 else "prior_flat")
        except: pass
        try:
            if adverse is not None:
                av = float(adverse) if not isinstance(adverse, bool) else (1.0 if adverse else 0.0)
                adverse_flag = "adv_yes" if av > 0.003 or (isinstance(adverse, bool) and adverse) else "adv_no"
        except: pass
        if atrv is not None:
            atr_level = "atr_present"
        if pers is not None:
            try:
                p = int(pers)
                if p < 30: persistence_bucket = "pers_very_short"
                elif p < 120: persistence_bucket = "pers_short"
                elif p < 480: persistence_bucket = "pers_med"
                else: persistence_bucket = "pers_long"
            except: pass

    key = _get_table_key(hmm_label, strat, qb, prior_sign, adverse_flag, atr_level, persistence_bucket)
    entry = _empirical_tables.get(key)
    used_key = key
    if entry is None and (prior_sign or adverse_flag or atr_level or persistence_bucket):
        key = _get_table_key(hmm_label, strat, qb, prior_sign, adverse_flag, atr_level)
        entry = _empirical_tables.get(key)
        used_key = key
    if entry is None and (prior_sign or adverse_flag or atr_level):
        key = _get_table_key(hmm_label, strat, qb, prior_sign, adverse_flag)
        entry = _empirical_tables.get(key)
        used_key = key

    # Quick forgiving key matching (option 1) for v2 exits — same atr_nan mismatch fix as main scorer.
    if entry is None and atr_level == "atr_present":
        key = _get_table_key(hmm_label, strat, qb, prior_sign, adverse_flag, "atr_nan", persistence_bucket)
        entry = _empirical_tables.get(key)
        used_key = key
        if entry:
            used_key = key + "_forgiving_atr_nan"

    # Same forgiving for v2 exit tables when adverse missing at signal time but we have pers/prior.
    if entry is None and persistence_bucket and not adverse_flag:
        for atry in ["adv_yes", "adv_no"]:
            if entry: break
            for al in [None, "atr_nan"]:
                if entry: break
                key = _get_table_key(hmm_label, strat, qb, prior_sign, atry, al, persistence_bucket)
                entry = _empirical_tables.get(key)
                used_key = key
                if entry:
                    used_key = key + "_forgiving_adv_" + atry + ("_atr_nan" if al else "_noatr")
                    break
    if entry is None and (prior_sign or adverse_flag):
        key = _get_table_key(hmm_label, strat, qb, prior_sign)
        entry = _empirical_tables.get(key)
        used_key = key
    if entry is None and qb:
        key = _get_table_key(hmm_label, strat, qb)
        entry = _empirical_tables.get(key)
        used_key = key
    if entry is None:
        key = _get_table_key(hmm_label, strat)
        entry = _empirical_tables.get(key)
        used_key = key
    if entry is None:
        # Graceful for missing qb/base: for known risky stoch in bad (5y evidence dominant SL source), apply mild conservative widen (proxy for "no exact but historical poor")
        if strat == "stochastic" and (hmm_label in (0, 3) or (isinstance(hmm_label, (int, float)) and hmm_label in (0, 3))):
            sl_mult = 1.18
            tp_mult = 1.03
            reason = f"empirical_exit_v2_no_exact_{used_key}_stoch_bad_known_5y_widen"
            adj_sl = base_sl_pct * sl_mult
            adj_tp = base_tp_pct * tp_mult
            result.update({"sl_pct": round(adj_sl, 5), "tp_pct": round(adj_tp, 5), "sl_mult": round(sl_mult, 3), "tp_mult": round(tp_mult, 3), "exit_intelligence_reason": reason})
            return result
        result["exit_intelligence_reason"] = f"no_table_for_{used_key}_v2_fallback"
        return result

    n = int(entry.get("n_trades", 0))
    win_rate = float(entry.get("win_rate", 0.5))
    mean_pnl = float(entry.get("mean_pnl", 0.0))
    reliability = min(1.0, max(0.2, n / 15.0))
    low_sample = n < 5

    # Base widen from historical "poor similar trades" (low wr or neg mean_pnl -> higher exit risk)
    # Severity: higher for worse buckets (inspired by Layer negative logic + re-val 63%+ SL in bad)
    if mean_pnl >= 0 and win_rate >= 0.45:
        # Good historical bucket: neutral or slight favor (conservative for exits)
        sl_mult = 1.0
        tp_mult = 1.02  # slight TP give on good history
        reason = f"empirical_exit_v2_{used_key}_n{n}_wr{win_rate:.2f}_mean{mean_pnl:.2f}_good_hist"
    else:
        # Risky bucket (main case for bad regimes): wider SL
        severity = max(0.15, min(0.55, (0.45 - win_rate) * 1.0 + max(0.0, -mean_pnl / 8.0)))
        base_widen = 1.0 + (severity * 0.8)  # up to ~1.44 base before rel
        sl_mult = 1.0 + reliability * (base_widen - 1.0)
        tp_mult = 1.0 + reliability * 0.04  # slight give to preserve RR
        reason = f"empirical_exit_v2_{used_key}_n{n}_wr{win_rate:.2f}_mean{mean_pnl:.2f}_rel{reliability:.2f}"

    # Modulate with current rich features (like Layer auto_refine)
    rich_mod = 1.0
    rich_tags = ""
    if mq is not None:
        try:
            if float(mq) < 0.58:
                rich_mod *= 1.12
                rich_tags += "_low_mq"
        except Exception:
            pass
    if hyp is not None:
        try:
            if float(hyp) < 2.3:
                rich_mod *= 1.10
                rich_tags += "_low_hyp"
        except Exception:
            pass
    if adverse is not None:
        try:
            if float(adverse) > 0.005:  # adverse move against entry
                rich_mod *= 1.08
                rich_tags += "_adverse"
        except Exception:
            pass
    if prior is not None:
        try:
            if abs(float(prior)) < 0.0005:  # very flat prior
                rich_mod *= 1.06
                rich_tags += "_flat_prior"
        except Exception:
            pass

    sl_mult = min(1.60, max(0.80, sl_mult * rich_mod))
    tp_mult = min(1.15, max(0.90, tp_mult * (1.0 + (rich_mod - 1.0) * 0.3)))

    if low_sample:
        sl_mult = 1.0 + 0.6 * (sl_mult - 1.0)  # milder
        reason += "_lowsample"

    # Min-n threshold fix for v2 exits (from over-trading diagnosis)
    if n < 8:
        if strat == "stochastic" and (hmm_label in (0, 3) or (isinstance(hmm_label, (int, float)) and hmm_label in (0, 3))):
            sl_mult = max(sl_mult, 1.25)
            reason += "_minn_strong_exit_widen"
        else:
            sl_mult = max(sl_mult, 1.10)
            reason += "_minn_mild_exit_widen"

    if qb:
        reason += f"_qb{qb}"
    if rich_tags:
        reason += rich_tags

    # Apply to bases
    adj_sl = base_sl_pct * sl_mult
    adj_tp = base_tp_pct * tp_mult

    result.update({
        "sl_pct": round(adj_sl, 5),
        "tp_pct": round(adj_tp, 5),
        "sl_mult": round(sl_mult, 3),
        "tp_mult": round(tp_mult, 3),
        "exit_intelligence_reason": reason,
    })
    return result


def get_empirical_exit_adjust(
    signal: Dict[str, Any],
    rich_state: Optional[Dict[str, Any]] = None,
    base_sl_pct: float = 0.05,
    base_tp_pct: float = 0.10,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Convenience: extract hmm/strategy from signal/rich like Layer, call compute."""
    ensure_empirical_tables_loaded(config)  # pass config (with intelligence_layer.empirical_tables_path) if available
    hmm = None
    strat = signal.get("strategy") or signal.get("strategy_name") or signal.get("signal_type")
    if rich_state:
        hmm = rich_state.get("hmm_label") or rich_state.get("layer_hmm_label") or rich_state.get("hmm_regime_label")
    elif "layer_hmm_label" in signal:
        hmm = signal.get("layer_hmm_label")
    return compute_soft_exit_adjust_from_empirical(hmm, strat or "unknown", rich_state, base_sl_pct, base_tp_pct)


# Preferred integration point (reuses ALL load/ensure/_get_table_key/reliability logic,
# qb-from-mq, rich extract patterns from _score/auto_refine/v2-exits).
# Evidence-based soft *relative* mults only. No hards. Default off (passthrough).
# Philosophy: static regime_strategy_allocation (in config + vectorized_runner/signal_filters)
# + heavy IL empirical for per-strat conf/size is augmented by *dynamic* per rich context
# to favor historically-better strats *within* bad regimes (hmm 0/3 "bad" becomes selectable
# feature via table qb buckets). E.g. when rich matches poor stoch buckets, downweight it
# softly relative to macd/stochrsi/bollinger/retr which data shows better in same.
# -----------------------------------------------------------------------------
def compute_dynamic_ensemble_weights(
    hmm_label: Optional[int],
    rich_state: Optional[Dict[str, Any]],
    base_weights: Optional[Dict[str, float]] = None,
    tables: Optional[Dict] = None,
    refinement_reasons: Optional[list] = None,
) -> Dict[str, float]:
    """
    Compute relative dynamic ensemble weights (soft multipliers) per strategy for current
    (hmm, rich) context, using empirical tables + rich features.

    Known strats (match runners/tables): ['stochastic','rsi','macd','stochrsi','bollinger_bands',
    'ma','retracement','rsi_mean_reversion','atr_squeeze_breakout']

    - qb computed from rich mq (or layer_*) exactly as IL (qlow<0.45 etc).
    - Per-strat: table lookup via _get_table_key (reuse), reliability = n/15 (capped),
      base_fitness = (wr-0.28)*reliab + clip(mp/5.0, -0.6,0.6)  [conservative; positive only
      for good historical wr>~0.28 + pos mp; tuned from 5y data to avoid over-reaction].
    - Rich feature mod (conservative): if hyp_rr>2.4 *and* hist ok (wr>0.35 or mp>-0.5): +8% bonus;
      if low mq + known-bad-in-bad (stoch/atr/rsi_mean + hmm 0/3): *0.92 penalty.
    - Fallback (no table): neutral 1.0 or mild evidence bias (stoch bad~0.65; macd/stochrsi bad~1.15;
      atr/rsi_mean bad~0.85) -- e.g. stoch 0.7 in bad as noted in prior.
    - Output as relative mults: dyn_base = 0.7 + clip(fitness, -0.3,0.9); final clip [0.4, 1.6].
    - Return e.g. {'stochastic': 0.55, 'macd': 1.25, 'rsi_mean_reversion': 0.82, ...} (all known).

    Data evidence (final_5year_refined_20260604 tables):
    - hmm0 qhigh: stochastic n44 wr0.23 mean-2.14 (worst); macd n35 wr0.34 mp-1.79; stochrsi wr0.44 mp+0.12 (better);
      rsi_mean n43 wr0.26 mp-1.04 (high vol mediocre); atr wr0.26 mp-0.66.
    - hmm3 qhigh: macd n31 wr0.516 +1.27 (strong); stochrsi wr0.46 +0.86; retr wr0.43 +0.61;
      stochastic n110 wr0.36 +0.13; rsi_mean highvol wr0.295 -0.38; atr worst wr0.16 -1.4.
    => Dynamic turns bad regime into opportunity to select better historical within it (softly).

    Called from apply_intelligence_layer (after empirical) if flag; also thin post in vectorized_backtester
    for shared-bar ensemble rescale. Always soft mults + _dyn_ens_* reasons/tags. Reversible.

    tables: optional passed (for purity/tests); falls to global _empirical_tables (loaded via ensure/config).
    """
    global _empirical_tables
    if tables is None:
        tables = _empirical_tables

    known_strats = [
        'stochastic', 'rsi', 'macd', 'stochrsi', 'bollinger_bands',
        'ma', 'retracement', 'rsi_mean_reversion', 'atr_squeeze_breakout'
    ]

    # qb from rich (robust, same as apply/_score/exits)
    mq = None
    if rich_state:
        mq = (rich_state.get("market_quality_score")
              or rich_state.get("layer_market_quality_score")
              or rich_state.get("layer_mq")
              or rich_state.get("rich_market_quality_score"))
        if mq is not None:
            try:
                mq = float(mq)
            except Exception:
                mq = None
    qb = None
    if mq is not None and not pd.isna(mq):
        if mq < 0.45:
            qb = "qlow"
        elif mq > 0.55:
            qb = "qhigh"
        else:
            qb = "qmed"

    # hyp_rr robust extract (for rich mod; matches IL patterns)
    hyp_rr = None
    if rich_state:
        h = (rich_state.get("hypothetical_rr")
             or rich_state.get("rich_hyp_rr_long")
             or rich_state.get("hypothetical_long")
             or rich_state.get("hypothetical_rr_long"))
        if isinstance(h, dict):
            h = h.get("rr") or h.get("hypothetical_rr") or h.get("value")
        try:
            hyp_rr = float(h) if h is not None else None
        except Exception:
            hyp_rr = None

    hmm = int(hmm_label) if hmm_label is not None and not pd.isna(hmm_label) else -1
    is_bad = hmm in (0, 3)

    # Quick ctx extract for dyn table lookup (so dyn fitness can use pers/prior/adv too; falls back)
    prior_sign = adverse_flag = atr_level = persistence_bucket = None
    if rich_state:
        ec = rich_state.get("entry_context") or rich_state
        try:
            pr = ec.get("prior_candle_return") if isinstance(ec, dict) else rich_state.get("prior_candle_return")
            if pr is not None:
                pv = float(pr)
                prior_sign = "prior_pos" if pv > 0.002 else ("prior_neg" if pv < -0.002 else "prior_flat")
        except: pass
        try:
            ad = ec.get("adverse_momentum") if isinstance(ec, dict) else rich_state.get("adverse_momentum")
            if ad is not None:
                av = float(ad) if not isinstance(ad, bool) else (1.0 if ad else 0.0)
                adverse_flag = "adv_yes" if av > 0.003 or (isinstance(ad, bool) and ad) else "adv_no"
        except: pass
        atrv = ec.get("entry_atr") if isinstance(ec, dict) else rich_state.get("entry_atr") or rich_state.get("atr")
        if atrv is not None:
            atr_level = "atr_present"
        try:
            ps = ec.get("regime_persistence") if isinstance(ec, dict) else (rich_state.get("regime_persistence") or rich_state.get("rich_regime_persistence"))
            if ps is not None:
                p = int(ps)
                if p < 30: persistence_bucket = "pers_very_short"
                elif p < 120: persistence_bucket = "pers_short"
                elif p < 480: persistence_bucket = "pers_med"
                else: persistence_bucket = "pers_long"
        except: pass

    weights: Dict[str, float] = {}
    for strat in known_strats:
        key = _get_table_key(hmm, strat, qb, prior_sign, adverse_flag, atr_level, persistence_bucket)
        entry = (tables or {}).get(key) if tables is not None else None
        used_key = key
        if entry is None and (prior_sign or adverse_flag or persistence_bucket or qb):
            key = _get_table_key(hmm, strat, qb, prior_sign, adverse_flag, atr_level)
            entry = (tables or {}).get(key) if tables is not None else None
            used_key = key

        # Quick forgiving (option 1) for dyn fitness table hits too.
        if entry is None and atr_level == "atr_present":
            key = _get_table_key(hmm, strat, qb, prior_sign, adverse_flag, "atr_nan", persistence_bucket)
            entry = (tables or {}).get(key) if tables is not None else None
            used_key = key
            if entry:
                used_key = key + "_forgiving_atr_nan"

        # Forgiving adv for dyn when no adverse
        if entry is None and persistence_bucket and not adverse_flag:
            for atry in ["adv_yes", "adv_no"]:
                if entry: break
                for al in [None, "atr_nan"]:
                    if entry: break
                    key = _get_table_key(hmm, strat, qb, prior_sign, atry, al, persistence_bucket)
                    entry = (tables or {}).get(key) if tables is not None else None
                    used_key = key
                    if entry:
                        used_key = key + "_forgiving_adv_" + atry + ("_atr_nan" if al else "_noatr")
                        break

        if entry is None and qb:
            key = _get_table_key(hmm, strat)
            entry = (tables or {}).get(key) if tables is not None else None
            used_key = key

        if entry:
            n = int(entry.get("n_trades", 0) or 0)
            wr = float(entry.get("win_rate", 0.5) or 0.5)
            mp = float(entry.get("mean_pnl", 0.0) or 0.0)
            reliability = min(1.0, max(0.2, n / 15.0))
            # conservative fitness (positive contrib only for good hist; data-tuned)
            wr_term = (wr - 0.28) * reliability
            mp_term = max(min(mp / 5.0, 0.6), -0.6)
            fitness = wr_term + mp_term
            dyn_mult = 0.7 + max(min(fitness, 0.9), -0.3)
        else:
            # graceful fallback (neutral or mild bias from known 5y evidence)
            if is_bad and strat == "stochastic":
                dyn_mult = 0.65
            elif is_bad and strat in ("macd", "stochrsi"):
                dyn_mult = 1.15
            elif is_bad and strat in ("atr_squeeze_breakout", "rsi_mean_reversion"):
                dyn_mult = 0.85
            else:
                dyn_mult = 1.0

        # rich feature mod (conservative, only when table gave base or always on fallback)
        rich_mod = 1.0
        if hyp_rr is not None and hyp_rr > 2.4:
            # bonus only if hist ok (avoid boosting proven bad even on good hyp)
            if entry and (wr > 0.35 or mp > -0.5):
                rich_mod *= 1.08
        if mq is not None and mq < 0.50 and is_bad and strat in ("stochastic", "atr_squeeze_breakout", "rsi_mean_reversion"):
            rich_mod *= 0.92  # penalty for known-bad-in-low per data

        # Synergy with upstream stoch signal quality refinement programs (refinement_reasons tags):
        # If this signal was tagged by upstream (mtf bias, bad_setup, tight range etc), apply extra
        # conservative penalty for the known-weak strats in bad regimes. Makes the allocator respect
        # the fine-grained per-signal quality flags on top of table + coarse rich. Soft, only in bad.
        has_bad_upstream = False
        if refinement_reasons:
            ref_list = refinement_reasons if isinstance(refinement_reasons, (list, tuple)) else []
            has_bad_upstream = any("upstream" in str(r) or "mtf:" in str(r) for r in ref_list)
        if has_bad_upstream and is_bad and strat in ("stochastic", "stochrsi", "atr_squeeze_breakout", "rsi_mean_reversion"):
            rich_mod *= 0.93  # extra on tagged weak (synergy; matches post-merge 90d rich ens behavior)

        # Extended rich feature mods (polish for traj/adverse/prior when present in rich_state/entry_context)
        if rich_state:
            ec = rich_state.get("entry_context") or rich_state
            pers = None
            if isinstance(ec, dict):
                traj = ec.get("trajectory") or ec.get("rich_trajectory")
                adverse = ec.get("adverse_momentum") or ec.get("rich_adverse_momentum")
                prior = ec.get("prior_candle_return") or ec.get("rich_prior_candle_return")
                pers = ec.get("regime_persistence") or ec.get("rich_regime_persistence") or rich_state.get("regime_persistence") or rich_state.get("rich_regime_persistence")
                if traj is not None and is_bad:
                    try:
                        if float(traj) < 0:
                            rich_mod *= 0.90
                    except Exception:
                        pass
                if adverse is not None and is_bad and strat in ("stochastic", "atr_squeeze_breakout", "rsi_mean_reversion"):
                    try:
                        if float(adverse) > 0.005:
                            rich_mod *= 0.88
                    except Exception:
                        pass
                if prior is not None and is_bad and strat in ("stochastic", "rsi_mean_reversion"):
                    try:
                        if float(prior) < -0.001:
                            rich_mod *= 0.90
                    except Exception:
                        pass
                if pers is not None and is_bad and strat in ("stochastic", "rsi_mean_reversion"):
                    # small richer-ctx: long persistence in trouble regime -> mild extra conservative for mean-rev/osc strats (data will validate via tables)
                    try:
                        if int(pers) > 480:  # >8h stuck
                            rich_mod *= 0.94
                    except Exception:
                        pass
                ec = rich_state.get("entry_context") or rich_state if rich_state else {}
                atr_for_mod = atrv if 'atrv' in locals() else (ec.get("entry_atr") if isinstance(ec, dict) else (rich_state.get("entry_atr") or rich_state.get("atr") if rich_state else None))
                if atr_for_mod is not None and is_bad and strat in ("stochastic",):
                    try:
                        if float(atr_for_mod) > 0.8:  # high atr in chop -> higher whipsaw risk for oscillator entries
                            rich_mod *= 0.93
                    except Exception:
                        pass

        # Partial rich reliability temper (graceful when not all features present in volume vs rich paths)
        rich_reliab = 1.0
        if rich_state:
            rich_reliab = 0.0
            if mq is not None: rich_reliab += 0.35
            if hyp_rr is not None: rich_reliab += 0.25
            # traj/adverse/prior extracted in-loop above (ec); use safe 0 if not seen yet for this strat
            # (first strat may miss; impact small, reliab conservative)
            rich_reliab += 0.2  # assume partial credit for extended in rich runs
            rich_reliab += 0.1
            rich_reliab += 0.1
            rich_reliab = min(1.0, max(0.2, rich_reliab))
        rich_mod = 1.0 + (rich_mod - 1.0) * rich_reliab

        final_mult = max(0.4, min(1.6, dyn_mult * rich_mod))
        weights[strat] = round(final_mult, 3)

    # ignore base_weights for thin (or could blend, but passthrough keeps minimal)
    return weights


def batch_apply_dynamic_ensemble(
    signals: list,
    rich_states: Optional[list] = None,
    config: Optional[Dict[str, Any]] = None,
) -> list:
    """
    Thin batch for the meta-layer (delegates to apply_intelligence_layer which now handles
    dynamic inside when flag set; rich per-sig). For stronger "ensemble" shared-context,
    callers (e.g. vectorized) do post group-by-ts + compute once per bar.
    Exists for symmetry w/ batch_apply_intelligence_layer + export.
    """
    if rich_states is None:
        rich_states = [None] * len(signals)
    return [
        apply_intelligence_layer(sig, rs, config)
        for sig, rs in zip(signals, rich_states)
    ]

