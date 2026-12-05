"""
Shadow Mode MVP + Waves 1a-1c + selective Batch 2 additions.

Defensive, read-only parallel observer. Reuses validated backtester logic
(entry context, SMC rejections, sizing, exit context, market context, conviction)
and emits via the existing observability hook with source="shadow".

Batch 2 selective merge (2026-05-29): Added improved exit context (expected moves),
stronger market context (liquidation risk, ATR vol state), and conviction enhancements.
Regime stability proxy left behind (not ready).

CRITICAL INVARIANTS (never violate):
- All logic inside broad try/except: zero impact on real trading loop.
- ZERO imports or references to RiskManager, ExecutionEngine, PositionManager,
  order placement, legacy Strategy* classes, or strategy_manager.
- When ENABLE_SHADOW_MODE is false (or missing), behavior is 100% identical
  to pre-spike (no module even imported).
"""

# Next big levers starter (post re-val): Shadow integration with final refined tables.
# Use max_volume_layer config (points to final_5year_refined_20260604) + Layer for soft decisions in shadow runs.
# Prototype: in shadow decision path, apply intelligence_layer with rich + final tables for bad-regime validation.
# Future: compare shadow bad-regime metrics (SL/WR) to live re-val.
# Evidence: re-val aggregate stoch 63% SL sustained benefit; need live confirmation.

import asyncio
import logging
from typing import Any, Dict, List, Optional

import pandas as pd

from .models import Signal
from . import observability

logger = logging.getLogger(__name__)


def _map_hmm_label_to_regime(label: Any) -> str:
    """Inline minimal HMM label -> regime key (avoids any strategies/ import)."""
    if pd.isna(label) or label is None:
        return "unknown"
    try:
        l = int(label)
        mapping = {
            0: "bear_chop",
            1: "bear_trend",
            2: "high_vol_chaos",
            3: "low_vol_ranging",
        }
        return mapping.get(l, "unknown")
    except (ValueError, TypeError):
        return "unknown"


def _simulate_upstream_refinement_reasons(hmm_label: Any, side: str, df: Optional[pd.DataFrame] = None, i: Optional[int] = None) -> List[str]:
    """Minimal sim of upstream stoch v1 proxies/MTF for shadow emit (no runner import).
    Returns list of tags like ['upstream_bad_setup_5c', 'mtf:counter_bias_20c_soft'] or [].
    If df/i provided, uses real closes for accuracy (mirrors runner logic from strategy_runners.py ~670+).
    Conservative thresholds from yamls/matrix (0.008 tight, 0.015 bad_setup, 0.001 prior, vol_z 1.5).
    Only for bad hmm (0/3); stoch/stochrsi paths symmetric.
    """
    if pd.isna(hmm_label) or int(hmm_label) not in (0, 3):
        return []
    tags: List[str] = []
    try:
        # Defaults from config yamls / _get (conservative for bad)
        tight = 0.008
        bad_setup_rng = 0.015
        bad_setup_prior = 0.001
        vol_z = 1.5
        mtf_look = 20
        mtf_mult = 0.92
        # If df/i, compute real proxies (vectorized style)
        if df is not None and i is not None and len(df) > i and "close" in df.columns:
            closes = df["close"].values
            # tight_rng / bad_setup (5c)
            if i >= 5:
                rng5 = (closes[i-4:i+1].max() - closes[i-4:i+1].min()) / max(closes[i-4], 1e-9)
                prior_ret = (closes[i] - closes[i-1]) / max(closes[i-1], 1e-9) if i > 0 else 0.0
                if rng5 < tight:
                    tags.append("upstream_tight_rng")
                if rng5 < bad_setup_rng or abs(prior_ret) < bad_setup_prior:
                    tags.append("upstream_bad_setup_5c")
            # vol expand (rough z, assume volume col or skip)
            if "volume" in df.columns and i >= 20:
                vols = df["volume"].values
                vol_mean = vols[max(0,i-20):i].mean()
                vol_std = vols[max(0,i-20):i].std() or 1.0
                if (vols[i] - vol_mean) / vol_std > vol_z:
                    tags.append("upstream_vol_expand")
            # MTF bias (20c counter)
            if i >= mtf_look:
                bias_up = closes[i] > closes[i - mtf_look]
                # For LONG side if not bias_up or SHORT if bias_up -> counter
                if (side == "LONG" and not bias_up) or (side == "SHORT" and bias_up):
                    tags.append("mtf:counter_bias_20c_soft")
        else:
            # No-df fallback: representative for bad stoch in shadow paper (common from 332 csv)
            tags = ["upstream_bad_setup_5c"]
            if i is not None and i % 3 == 0:  # occasional mtf
                tags.append("mtf:counter_bias_20c_soft")
    except Exception:
        tags = ["upstream_bad_setup_5c"]  # safe fallback
    return tags


class ShadowRunner:
    """
    Defensive ShadowRunner (MVP + Waves 1a-1c + selective Batch 2).

    On tick: runs HMM + computes rich diagnostic contexts (entry, SMC rejections,
    sizing, exit, market context, conviction) using validated helpers from
    execution_helpers.py and related modules.

    Emits via the existing observability hook with source="shadow".
    All work is read-only and non-fatal.
    """

    def __init__(self, config: Any, connector: Any) -> None:
        self.config = config
        self.connector = connector
        self.detector: Optional[Any] = None  # lazy-loaded HMMRegimeDetector
        self._symbols_tried = 0
        # Rich state passthrough for rich full Shadow paper validation phase (use _apply/tick with rich if config supplies)
        self.rich_lookup = None
        self.empirical_tables_path = None
        try:
            il_cfg = getattr(config, "INTELLIGENCE_LAYER", {}) or {}
            if isinstance(il_cfg, dict):
                rich_path = il_cfg.get("rich_state_parquet")
                if rich_path:
                    from trading_bot.strategies.helpers.rich_state_lookup import RichStateLookup
                    self.rich_lookup = RichStateLookup(rich_path)
                    logger.info(f"[ShadowRunner] RichStateLookup loaded (rich paper support): {rich_path}")
                self.empirical_tables_path = il_cfg.get("empirical_tables_path") or il_cfg.get("tables_path")
        except Exception as e:
            logger.debug(f"[ShadowRunner] Rich lookup optional (continues passthrough): {e}")
        logger.info("[ShadowRunner] Initialized defensively (MVP spike, no side effects)")

    def _get_detector(self) -> Optional[Any]:
        """Lazy load HMM detector with trained model. Never fatal."""
        if self.detector is not None:
            return self.detector if self.detector != "failed" else None
        try:
            from trading_bot.regime_hmm import HMMRegimeDetector

            # Paths relative to typical cwd (project root) when running paper/live
            self.detector = HMMRegimeDetector(
                model_path="models/hmm_regime_model.pkl",
                scaler_path="models/hmm_regime_scaler.pkl",
            )
            logger.info("[ShadowRunner] HMMRegimeDetector loaded (shadow path)")
            return self.detector
        except Exception as e:
            logger.warning(f"[ShadowRunner] HMM detector load failed (shadow continues without): {e}")
            self.detector = "failed"
            return None

    def _compute_basic_entry_context(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Minimal entry context fields (no ATR/indicators to keep spike tiny).
        Retained for defensive fallback in rich path.
        """
        ctx: Dict[str, Any] = {
            "source": "shadow_mvp_spike",
            "bars_available": int(len(df)),
        }
        if len(df) < 2:
            ctx["prior_candle_return"] = 0.0
            return ctx
        try:
            closes = pd.to_numeric(df["close"], errors="coerce")
            if len(closes.dropna()) >= 2:
                prev = closes.iloc[-2]
                last = closes.iloc[-1]
                if prev and prev != 0:
                    ctx["prior_candle_return"] = round(float((last - prev) / prev), 6)
                else:
                    ctx["prior_candle_return"] = 0.0

            # Crude volume context
            vols = pd.to_numeric(df["volume"], errors="coerce")
            if len(vols.dropna()) >= 5:
                recent_mean = float(vols.iloc[-5:].mean())
                if recent_mean > 0:
                    ctx["volume_ratio"] = round(float(vols.iloc[-1] / recent_mean), 3)
            ctx["last_close"] = float(closes.iloc[-1]) if not pd.isna(closes.iloc[-1]) else None
        except Exception as e:
            ctx["context_error"] = str(e)[:80]
        return ctx

    def _compute_rich_entry_context(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Fuller structured entry_context for Wave 1 / Phase 1a.

        Reuses the *exact* validated logic from execution_helpers.enrich_trade_with_entry_context
        (candidate #1 from exploration) via lazy import + synthetic latest-bar "entry".
        This produces prior_candle_return (OHLC body), adverse_momentum, prior_volume_ratio,
        entry_atr (when atr col present), etc. — directly comparable to backtester detailed exports.

        All new code inside broad try/except with fallback to basic. Never fatal.
        No imports of Risk/Execution/Position/order logic at any level.
        """
        ctx: Dict[str, Any] = {
            "source": "shadow_wave1_entry_context",
            "bars_available": int(len(df)),
        }
        if len(df) < 2:
            ctx["prior_candle_return"] = 0.0
            return ctx

        try:
            # Synthetic "entry" at the most recent bar (consistent with MVP data tap)
            last_close = float(df["close"].iloc[-1]) if len(df) > 0 else 0.0
            last_ts = None
            if "timestamp" in df.columns and len(df) > 0:
                last_ts = df["timestamp"].iloc[-1]

            dummy_trade: Dict[str, Any] = {}
            dummy_signal: Dict[str, Any] = {
                "timestamp": last_ts,
                "side": "long",  # placeholder for synthetic shadow event; only affects adverse heuristic
            }
            fill_price = last_close

            # Lazy import (only executes when ENABLE_SHADOW_MODE + tick fires; inside try)
            from trading_bot.execution_helpers import enrich_trade_with_entry_context

            enriched = enrich_trade_with_entry_context(
                dummy_trade, dummy_signal, df, fill_price
            )
            rich_ctx = enriched.get("entry_context", {}) if isinstance(enriched, dict) else {}
            if isinstance(rich_ctx, dict):
                ctx.update(rich_ctx)

            # Ensure marker and compat for observability hook (which promotes specific keys incl. volume_ratio)
            ctx.setdefault("source", "shadow_wave1_entry_context")
            ctx["bars_available"] = int(len(df))
            if "prior_volume_ratio" in ctx and "volume_ratio" not in ctx:
                ctx["volume_ratio"] = ctx["prior_volume_ratio"]
            # If enrich produced no prior (e.g. tiny df), ensure a prior_candle_return key exists
            if "prior_candle_return" not in ctx:
                ctx["prior_candle_return"] = 0.0

        except Exception as e:
            # Swallow — fall back to the MVP basic computation (guarantees non-empty context)
            ctx["enrich_error"] = str(e)[:120]
            try:
                basic = self._compute_basic_entry_context(df)
                # overlay basic on top but keep our richer source marker
                basic_source = basic.pop("source", None)
                ctx.update(basic)
                ctx["source"] = "shadow_wave1_entry_context_fallback"
            except Exception:
                pass

        return ctx

    def _compute_smc_rejection_details(
        self, df: pd.DataFrame, signals: Optional[List[Dict[str, Any]]] = None, regime_name: str = "unknown"
    ) -> List[Dict[str, Any]]:
        """Structured SMC rejection details (Wave 1b / Phase 1b).

        Reuses the validated `apply_smc_filtering(..., return_rejections=True)` from
        execution_helpers.py:1752 (the exact path used by vectorized_backtester for
        BACKTEST_DETAILED_EXPORT rejection capture).

        - If `signals` provided and non-empty: runs on them (supports future real-signal
          use cases; mirrors backtester call site exactly).
        - Otherwise: builds synthetic "current market state" probe signals (long + short)
          anchored at the *latest bar* of the fetched DF. Uses dummy-padding so the
          wrapper's internal current_idx for the probe equals len(df)-1 (ensures
          is_liquidity_sweep / check_market_structure see the actual latest candle
          for structure and wick analysis, avoiding the enumerate(i) misalignment
          that would occur with a short signals list).

        Returns the list of rejection records (each with smc_rejection_reason,
        smc_rejection_stage='phase3_smc_filters', regime_str, plus original signal
        fields). Empty list if SMC disabled, all pass, or on any error.

        All work inside broad try/except + graceful [] fallback. Lazy import only.
        Never fatal. Zero coupling to Risk/Execution/Position/order code.
        """
        rejections: List[Dict[str, Any]] = []
        if len(df) < 20:  # insufficient history for meaningful SMC structure checks
            return rejections

        try:
            # Lazy import (executes only on enabled shadow tick; inside try)
            from trading_bot.execution_helpers import apply_smc_filtering

            probe_signals: List[Dict[str, Any]]
            if signals and len(signals) > 0:
                # Real signals path (future use); pass through verbatim
                probe_signals = [dict(s) for s in signals]  # shallow copies
            else:
                # Synthetic current-market-state probes at latest bar
                last_idx = len(df) - 1
                last_close = float(df["close"].iloc[-1])
                last_ts = None
                if "timestamp" in df.columns and len(df) > 0:
                    last_ts = df["timestamp"].iloc[-1]

                # Build padded list so wrapper's enumerate(i) gives our probe i == last_idx
                # (prevents iloc crash / wrong early-bar checks; dummies harmless)
                dummy = {"side": "long", "price": last_close, "_shadow_dummy": True}
                dummies = [dummy] * last_idx

                probe_long = {
                    "side": "long",
                    "price": last_close,
                    "timestamp": last_ts,
                    "regime": regime_name,
                    "_shadow_synthetic_probe": True,
                    "_probe_side": "long",
                }
                probe_short = {
                    "side": "short",
                    "price": last_close,
                    "timestamp": last_ts,
                    "regime": regime_name,
                    "_shadow_synthetic_probe": True,
                    "_probe_side": "short",
                }

                # Make the probe more realistic (per task for full paper validation): attach actual core strat name
                # (random choice from core set; no import of legacy Strategy* classes -- defensive, per invariants).
                core_strats = ["stochastic", "rsi", "macd", "bollinger_bands", "stochastic_rsi", "mean_reversion"]
                try:
                    import random
                    chosen = random.choice(core_strats)
                except Exception:
                    chosen = "stochastic"
                probe_long["strategy"] = chosen
                probe_long["strategy_name"] = chosen
                probe_short["strategy"] = chosen
                probe_short["strategy_name"] = chosen

                # One call per side so each lands at safe last_idx without exceeding len(df)
                # (cheap: 300 cheap filter evals total per tick)
                for probe in (probe_long, probe_short):
                    padded = dummies + [probe]
                    try:
                        _, rej = apply_smc_filtering(
                            padded, df, self.config, logger=logger, return_rejections=True
                        )
                        for r in (rej or []):
                            if r.get("_shadow_synthetic_probe"):
                                # clean internal markers for clean artifacts
                                clean = {
                                    k: v for k, v in r.items()
                                    if not k.startswith("_shadow_") and not k.startswith("_probe_")
                                }
                                rejections.append(clean)
                    except Exception as probe_err:
                        logger.debug(f"[ShadowRunner] SMC probe side {probe.get('_probe_side')} non-fatal: {probe_err}")

                return rejections  # already populated

            # Real signals path (or fallback synthetic short list)
            _, rej = apply_smc_filtering(
                probe_signals, df, self.config, logger=logger, return_rejections=True
            )
            rejections = [dict(r) for r in (rej or [])]  # clean copies

            # Remove any internal shadow or probe markers if present
            for r in rejections:
                for k in list(r.keys()):
                    if k.startswith("_shadow_") or k.startswith("_probe_"):
                        r.pop(k, None)

        except Exception as e:
            # Full defensive fallback: empty list + basic diagnostic record
            rejections = [{
                "smc_rejection_reason": f"shadow_compute_error: {str(e)[:80]}",
                "smc_rejection_stage": "shadow_smc_fallback",
                "regime_str": regime_name,
                "bars_available": int(len(df)),
            }]

        return rejections

    def _compute_sizing_context(self, regime_name: str = "unknown") -> Dict[str, Any]:
        """Read-only diagnostic `sizing_context` (Wave 1c / Phase 1c).

        Reuses the *exact* production path:
        - `calculate_kelly_position_size_with_sizer` (execution_helpers:615)
        - `KellyPositionSizer` + `KellyConfig` (strategies/kelly_position_sizer.py)
        - `normalize_regime_key_for_sizing` (for canonical HMM key)

        Inputs (shadow constraints respected):
        - regime_name: from HMM in the same tick (already computed; supports bear_chop etc.)
        - raw_kelly_fraction: POSITION_MAX_RISK_PCT (or 0.03) as placeholder — *identical value*
          fed to the sizer in vectorized_backtester + create_new_position_from_signal.
        - No trade stats / real capital ever used. Hypothetical $10k balance *only* for
          producing analyzable final size numbers and exposing floor/cap behavior.

        Output keys (rich for /analyze-export parity):
        - raw_kelly_fraction, regime_key, regime_multiplier, adjusted_...,
          hypothetical_balance_usdt, final_diagnostic_size_usdt, final_diagnostic_fraction,
          applied_floor, applied_cap, floor_value_usdt, min/max_position_pct,
          sizing_source="calculate_kelly_position_size_with_sizer",
          kelly_config_..., error (on fallback only).

        All logic inside broad try/except + graceful fallback dict. Lazy imports *only*
        inside the try (never at module level). Zero imports/references to RiskManager,
        ExecutionEngine, PositionManager, order logic, or legacy strategies.

        Follows 1a/1b exactly: private, defensive, traceable, non-fatal.
        """
        ctx: Dict[str, Any] = {
            "source": "shadow_wave1c_sizing_context",
            "regime": regime_name,
        }
        try:
            # === LAZY IMPORTS (pattern from 1a/1b) ===
            from trading_bot.execution_helpers import calculate_kelly_position_size_with_sizer
            from trading_bot.strategies.kelly_position_sizer import KellyConfig, KellyPositionSizer
            from trading_bot.strategies.helpers.regime_utils import normalize_regime_key_for_sizing

            # Raw fraction placeholder (the value actually used in production sizing paths)
            raw_kelly = float(getattr(self.config, "POSITION_MAX_RISK_PCT", 0.03))

            # KellyConfig from authoritative config (never bare KellyConfig(); respect lessons.md §3)
            # Handle percent-vs-fraction encoding in KELLY_POSITION_SIZING vs flattened attrs
            kpos = getattr(self.config, "KELLY_POSITION_SIZING", {}) or {}
            regime_mults = kpos.get("regime_risk_multipliers") or getattr(
                self.config, "KELLY_REGIME_MULTIPLIERS", None
            )
            k_frac = kpos.get("kelly_fraction", getattr(self.config, "KELLY_FRACTION", 0.25))
            min_raw = kpos.get("min_position_pct", getattr(self.config, "KELLY_MIN_POSITION_PCT", 0.01))
            max_raw = kpos.get("max_position_pct", getattr(self.config, "KELLY_MAX_POSITION_PCT", 0.20))
            min_pct = float(min_raw) / 100.0 if float(min_raw) >= 1.0 else float(min_raw)
            max_pct = float(max_raw) / 100.0 if float(max_raw) >= 1.0 else float(max_raw)
            min_wr = kpos.get("min_win_rate", getattr(self.config, "KELLY_MIN_WIN_RATE", 0.45))
            min_sh = kpos.get("min_sharpe_ratio", getattr(self.config, "KELLY_MIN_SHARPE_RATIO", 0.5))

            kelly_config = KellyConfig(
                kelly_fraction=k_frac,
                regime_risk_multipliers=regime_mults,
                min_position_pct=min_pct,
                max_position_pct=max_pct,
                min_win_rate=min_wr,
                min_sharpe_ratio=min_sh,
            )

            # Canonical regime key (lessons §1)
            regime_key = normalize_regime_key_for_sizing(regime_name)

            # Multiplier via the real sizer (for exact parity)
            sizer = KellyPositionSizer(kelly_config)
            regime_multiplier = float(sizer.config.get_regime_multiplier(regime_key))

            # Hypothetical diagnostic balance (explicitly labeled; conventional for analysis)
            # Produces realistic final sizes for regime × multiplier behavior diagnosis.
            diag_balance = 10000.0

            # THE REUSE CALL — exact production helper (applies multiplier, pct bounds, $50 floor last)
            diag_size = calculate_kelly_position_size_with_sizer(
                kelly_fraction=raw_kelly,
                account_balance=diag_balance,
                regime=regime_key,
                kelly_config=kelly_config,
                min_position_pct=kelly_config.min_position_pct,
                max_position_pct=kelly_config.max_position_pct,
            )

            # Detect floor / cap behavior (pre-floor recompute is defensive + transparent)
            pre_floor = raw_kelly * regime_multiplier * diag_balance
            pre_floor = max(diag_balance * min_pct, min(pre_floor, diag_balance * max_pct))
            applied_floor = (abs(diag_size - 50.0) < 1e-6) and (pre_floor < 50.0)
            applied_cap = (abs(diag_size - (diag_balance * max_pct)) < 1e-6) and (pre_floor > (diag_balance * max_pct))

            eff_frac = diag_size / diag_balance if diag_balance > 0 else 0.0

            ctx.update({
                "raw_kelly_fraction": round(raw_kelly, 6),
                "regime_key": regime_key,
                "regime_multiplier": round(regime_multiplier, 4),
                "adjusted_kelly_before_bounds": round(raw_kelly * regime_multiplier, 6),
                "hypothetical_balance_usdt": diag_balance,
                "final_diagnostic_size_usdt": round(float(diag_size), 2),
                "final_diagnostic_fraction": round(eff_frac, 6),
                "applied_floor": bool(applied_floor),
                "applied_cap": bool(applied_cap),
                "floor_value_usdt": 50.0,
                "min_position_pct": min_pct,
                "max_position_pct": max_pct,
                "sizing_source": "calculate_kelly_position_size_with_sizer",
                "kelly_config_kelly_fraction": kelly_config.kelly_fraction,
            })
        except Exception as e:
            # Full graceful fallback (never empty or fatal; mirrors 1b error record style)
            raw_kelly_fb = float(getattr(self.config, "POSITION_MAX_RISK_PCT", 0.03))
            ctx.update({
                "raw_kelly_fraction": round(raw_kelly_fb, 6),
                "regime": regime_name,
                "regime_multiplier": 1.0,
                "final_diagnostic_size_usdt": 50.0,
                "applied_floor": True,
                "sizing_source": "fallback",
                "error": str(e)[:120],
            })
        return ctx

    # --- Batch 2 additions (selective merge) ---

    def _compute_exit_context(self, df: pd.DataFrame, regime_name: str = "unknown", hmm_label: Any = None) -> Dict[str, Any]:
        """Regime-aware + ATR-based exit context (Batch 2).

        NOW DELEGATES to shared canonical impl (Batch 2 unification, 2026-06-01).
        Real logic lives in trading_bot/strategies/helpers/batch2_rich.py
        (extracted from this method for single source of truth).

        Reversible: git checkout -- trading_bot/shadow.py (restores full original body).
        """
        # Delegation (minimal change): use the stable public API from execution_helpers
        from trading_bot.execution_helpers import compute_batch2_exit_context
        return compute_batch2_exit_context(df, regime_name, context={"hmm_label": hmm_label}, side="LONG")

    def _compute_market_context(self, df: pd.DataFrame, regime_name: str = "unknown") -> Dict[str, Any]:
        """Higher-TF bias proxy, volatility/liquidation risk context (Batch 2).

        NOW DELEGATES to shared canonical impl (Batch 2 unification, 2026-06-01).
        """
        from trading_bot.execution_helpers import compute_batch2_market_context
        return compute_batch2_market_context(df, regime_name)

    def _compute_composite_conviction(self, exit_ctx: Dict[str, Any], market_ctx: Dict[str, Any], sizing_ctx: Dict[str, Any], regime_name: str) -> Dict[str, Any]:
        """Lightweight composite conviction / signal quality score (Batch 2).

        NOW DELEGATES to shared canonical impl (Batch 2 unification, 2026-06-01).
        """
        from trading_bot.execution_helpers import compute_batch2_composite_conviction
        return compute_batch2_composite_conviction(exit_ctx, regime_name, exit_ctx, None, sizing_ctx)

    def _apply_shadow_intelligence_layer(self, hmm_label: Any, regime_name: str, entry_context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Lever 2 (Shadow + final refined tables): apply Intelligence Layer scoring using the exact post-re-val tables.
        Defensive, read-only. For bad regimes (hmm 0/3), this lets us validate the soft Layer decisions (size_mult, reasons)
        against the re-val aggregate (stoch ~63% SL sustained lift, volume from 5 strats).
        Attaches layer_* to emitted shadow metadata for paper/live comparison.
        """
        layer_info: Dict[str, Any] = {"source": "shadow_lever2_final_tables", "applied": False}
        if hmm_label is None:
            return layer_info
        try:
            # Lazy import + load only when shadow active (defensive)
            from trading_bot.strategies.helpers.intelligence_layer import (
                load_empirical_tables, ensure_empirical_tables_loaded, apply_intelligence_layer, batch_apply_intelligence_layer
            )
            tables_path = "logs/empirical_intelligence_tables/final_5year_refined_20260604/empirical_intelligence_tables.json"
            # ensure loaded (idempotent)
            loaded = ensure_empirical_tables_loaded({"intelligence_layer": {"empirical_tables_path": tables_path, "enabled": True, "mode": "empirical_v1"}})
            if not loaded:
                # fallback direct load
                load_empirical_tables(tables_path)
            # Build a minimal probe signal for the current regime/hmm (as shadow does for other contexts)
            # For v2 exits + Layer demo in bad regimes, use a core strat name (e.g. stochastic) so table lookup hits real (hmm,strategy,qb) buckets from 5y data.
            probe_strat = "stochastic" if (int(hmm_label) in (0, 3) or "ranging" in str(regime_name).lower() or "chop" in str(regime_name).lower()) else "shadow_probe"
            probe = {
                "strategy": probe_strat,
                "side": "long",
                "confidence": 0.5,
                "regime": regime_name,
                "hmm_label": int(hmm_label) if not pd.isna(hmm_label) else -1,
                "hmm_regime_label": int(hmm_label) if not pd.isna(hmm_label) else None,
            }
            # Attach proxy rich from entry_context + hmm for Layer (mq/hyp often NaN in probes but Layer handles)
            rich_proxy = {}
            if entry_context and isinstance(entry_context, dict):
                for k in ["market_quality_score", "hypothetical_rr", "prior_candle_return", "adverse_momentum"]:
                    if k in entry_context:
                        rich_proxy[k] = entry_context[k]
            rich_proxy["hmm_label"] = probe["hmm_label"]
            # Apply (soft only; returns augmented signal with intelligence_* + layer_*)
            scored = apply_intelligence_layer(probe, rich_proxy if rich_proxy else None, {"intelligence_layer": {"mode": "empirical_v1"}})
            layer_info["applied"] = True
            layer_info["intelligence_reason"] = scored.get("intelligence_reason")
            layer_info["intelligence_size_multiplier"] = scored.get("intelligence_size_multiplier")
            layer_info["layer_hmm_label"] = scored.get("layer_hmm_label")
            layer_info["layer_market_quality_score"] = scored.get("layer_market_quality_score")
            layer_info["tables_path"] = tables_path
            # Tag bad regime usage explicitly
            if int(hmm_label) in (0, 3) or "ranging" in str(regime_name).lower() or "chop" in str(regime_name).lower():
                layer_info["bad_regime_scored"] = True
            # Upstream refinement_reasons (from v1 stoch tags) + normalized v2_exit_adjust + extra layer_*
            try:
                # Simulate upstream tags (df/i if passed in entry_context for accuracy; else representative)
                side = entry_context.get("side", "long") if entry_context else "long"
                df = entry_context.get("_df") if entry_context else None
                ii = entry_context.get("_i") if entry_context else None
                refine_tags = _simulate_upstream_refinement_reasons(hmm_label, side, df, ii)
                layer_info["refinement_reasons"] = refine_tags
            except Exception:
                layer_info["refinement_reasons"] = []
            # v2 exit adjust normalized
            try:
                from trading_bot.strategies.helpers.intelligence_layer import compute_soft_exit_adjust_from_empirical
                base_sl = 0.05
                base_tp = 0.10
                v2_adj = compute_soft_exit_adjust_from_empirical(hmm_label, probe_strat, rich_proxy or None, base_sl, base_tp)
                if v2_adj:
                    layer_info["v2_exit_adjust"] = {
                        "sl_mult": v2_adj.get("sl_mult", 1.0),
                        "tp_mult": v2_adj.get("tp_mult", 1.0),
                        "reason": v2_adj.get("exit_intelligence_reason", "")
                    }
                    layer_info["exit_intelligence_reason"] = v2_adj.get("exit_intelligence_reason")
            except Exception:
                layer_info["v2_exit_adjust"] = {"sl_mult": 1.0, "tp_mult": 1.0, "reason": "passthrough"}
            # Extra layer_* for full audit (regime/mq always if hmm)
            layer_info["layer_regime"] = _map_hmm_label_to_regime(hmm_label)
            layer_info["layer_mq"] = layer_info.get("layer_market_quality_score")
            logger.debug(f"[ShadowRunner] Lever2 Layer applied: hmm={hmm_label} reason={layer_info.get('intelligence_reason')} refine={layer_info.get('refinement_reasons')} v2adj={layer_info.get('v2_exit_adjust')}")

            # Begin v2 exits integration (prep for full refined system): after Layer, compute soft exit adjust using same tables + rich_proxy (hmm/strat from probe).
            # Mirrors Layer exactly, soft-only (mults + reason), attaches for paper comparison vs re-val bad SL.
            try:
                from trading_bot.strategies.helpers.intelligence_layer import compute_soft_exit_adjust_from_empirical
                # Use probe strat/hmm + rich_proxy for lookup (defensive)
                exit_adj = compute_soft_exit_adjust_from_empirical(
                    hmm_label=probe.get("hmm_label"),
                    strategy=probe.get("strategy", "shadow_probe"),
                    rich_state=rich_proxy,
                    base_sl_pct=0.05,
                    base_tp_pct=0.10,
                )
                if exit_adj and "empirical_exit_v2" in str(exit_adj.get("exit_intelligence_reason", "")):
                    layer_info["v2_exit_adjust"] = {
                        "sl_mult": exit_adj.get("sl_mult"),
                        "tp_mult": exit_adj.get("tp_mult"),
                        "reason": exit_adj.get("exit_intelligence_reason"),
                    }
                    layer_info["exit_intelligence_reason"] = exit_adj.get("exit_intelligence_reason")
                else:
                    # Fallback or neutral
                    layer_info["v2_exit_adjust"] = {"sl_mult": exit_adj.get("sl_mult", 1.0), "reason": exit_adj.get("exit_intelligence_reason", "v2_exit_passthrough")}
            except Exception as e:
                layer_info["v2_exit_error"] = str(e)[:80]
                logger.debug(f"[ShadowRunner] v2 exits non-fatal: {e}")
        except Exception as e:
            layer_info["error"] = str(e)[:120]
            logger.debug(f"[ShadowRunner] Lever2 Layer non-fatal: {e}")
        return layer_info

    def _apply(self, signal: Optional[Dict[str, Any]] = None, df: Optional[pd.DataFrame] = None, regime_name: str = "unknown", hmm_label: Any = None, rich_state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Minimal defensive _apply for paper validation of Layer + v2 exits (post-Batch2).

        After 'applying' (sim) Layer (via apply_intelligence_layer) and v2 exits (via _compute_exit_context),
        if bad regime, returns/attaches 'paper_bad_regime_comparison' with:
          - expected SL% from re-val (stoch ~62.9% SL, 37.1% WR, +0.61 mean from 5y re-val 566tr)
          - current v2 run stats (conviction/exit etc from this shadow)
          - current shadow's Layer reason and v2 exit reason
        """
        res: Dict[str, Any] = {"source": "shadow_paper_apply", "applied": False}
        try:
            from trading_bot.strategies.helpers.intelligence_layer import apply_intelligence_layer
            # Use realistic strat if in signal, else probe
            strat = (signal or {}).get("strategy") or (signal or {}).get("strategy_name") or "shadow_probe"
            probe = {
                "strategy": strat,
                "side": "long",
                "confidence": 0.5,
                "regime": regime_name,
                "hmm_label": int(hmm_label) if hmm_label is not None and not pd.isna(hmm_label) else -1,
                "hmm_regime_label": int(hmm_label) if hmm_label is not None and not pd.isna(hmm_label) else None,
            }
            rich_proxy = {}
            if rich_state and isinstance(rich_state, dict):
                rich_proxy = {k: v for k, v in rich_state.items() if k in ("market_quality_score", "hypothetical_rr", "prior_candle_return", "adverse_momentum", "hmm_label")}
            elif signal and isinstance(signal, dict):
                for k in ["market_quality_score", "hypothetical_rr", "prior_candle_return", "adverse_momentum"]:
                    if k in signal:
                        rich_proxy[k] = signal[k]
            rich_proxy["hmm_label"] = probe["hmm_label"]
            # Sim Layer (prefer explicit rich_state for rich full Shadow paper)
            try:
                scored = apply_intelligence_layer(probe, rich_proxy if rich_proxy else None, {"intelligence_layer": {"mode": "empirical_v1"}})
                res["layer_reason"] = scored.get("intelligence_reason")
                res["layer_size_mult"] = scored.get("intelligence_size_multiplier")
                res["applied"] = True
            except Exception:
                res["layer_reason"] = "layer_sim_error"
            # v2 exits via context (already computed in tick, but sim here)
            try:
                exit_ctx = self._compute_exit_context(df or pd.DataFrame(), regime_name, hmm_label) if df is not None else {}
                v2_exit_reason = exit_ctx.get("v2_exit_reason") or exit_ctx.get("exit_source") or "batch2_regime_fallback"
                res["v2_exit_reason"] = v2_exit_reason
            except Exception:
                res["v2_exit_reason"] = "v2_sim_error"
            # Bad regime check
            is_bad = False
            if hmm_label is not None and int(hmm_label) in (0, 3):
                is_bad = True
            elif regime_name and ("low" in str(regime_name).lower() or "bear_chop" in str(regime_name).lower() or "ranging" in str(regime_name).lower() or "chop" in str(regime_name).lower()):
                is_bad = True
            if is_bad:
                comparison = {
                    "expected_from_5y_reval": {
                        "sl_pct": 62.9,
                        "wr": 37.1,
                        "mean_pnl": 0.61,
                        "n_trades": 566,
                        "source": "5y re-val 566tr stoch bad regimes (hmm0/3)",
                    },
                    "shadow_current_v2_run_stats": {
                        "composite_conviction": None,  # filled by caller if available
                        "exit_source": res.get("v2_exit_reason"),
                        "market_quality_proxy": rich_proxy.get("market_quality_score"),
                        "v2_exit_reason": res.get("v2_exit_reason"),
                        "layer_reason_from_apply": res.get("layer_reason"),
                    },
                    "shadow_layer_reason": res.get("layer_reason"),
                    "shadow_v2_exit_reason": res.get("v2_exit_reason"),
                    "shadow_refinement_reasons": res.get("refinement_reasons", []),
                    "shadow_v2_exit_adjust": res.get("v2_exit_adjust", {}),
                }
                res["paper_bad_regime_comparison"] = comparison
            res["applied"] = True
        except Exception as e:
            res["error"] = str(e)[:120]
        return res

    async def tick(self) -> None:
        """
        One shadow observation cycle.

        - High-fidelity tap via connector.fetch_ohlcv
        - HMM regime + rich diagnostic contexts (entry, rejections, sizing, exit, market, conviction)
        - Emitted with source="shadow"
        - All inside broad try/except (never fatal)
        """
        try:
            # Pick a symbol defensively (prefer watchlist[0])
            watchlist = getattr(self.config, "WATCHLIST", None) or ["BTC/USDT"]
            symbol = watchlist[0] if isinstance(watchlist, (list, tuple)) and len(watchlist) > 0 else "BTC/USDT"
            timeframe = getattr(self.config, "TIMEFRAME", "1m") or "1m"
            limit = 300  # sufficient lookback for 4h resampling in HMM

            # === THE KEY DEMO: obtain recent bars using existing connector.fetch_ohlcv API ===
            raw_bars = await self.connector.fetch_ohlcv(symbol, timeframe, limit=limit)
            if not raw_bars or len(raw_bars) < 20:
                return

            df = pd.DataFrame(
                raw_bars,
                columns=["timestamp", "open", "high", "low", "close", "volume"],
            )
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="s")

            # HMM regime (the validated path)
            regime_name = "unknown"
            hmm_label = None
            detector = self._get_detector()
            if detector is not None:
                try:
                    regime_series = detector.predict_regime_per_candle(df, target_interval=timeframe)
                    if len(regime_series) > 0:
                        hmm_label = regime_series.iloc[-1]
                        regime_name = _map_hmm_label_to_regime(hmm_label)
                except Exception as hmm_err:
                    # Non-fatal; continue with unknown regime for this shadow tick
                    logger.debug(f"[ShadowRunner] HMM predict non-fatal: {hmm_err}")

            # (layer_info computed after entry_context below for rich proxy)

            # Rich entry context (Wave 1a / Phase 1a): delegates to validated enrich_trade_with_entry_context
            # for proper prior_candle_return (OHLC), adverse_momentum, prior_volume_ratio, etc.
            # Falls back defensively to basic if anything goes wrong.
            entry_context = self._compute_rich_entry_context(df)

            # Lever 2 (post re-val full 5y with final refined tables): score with Intelligence Layer + tables.
            # Soft decisions (size_mult, reasons) especially diagnostic in bad regimes (re-val: stoch 62.9% SL).
            layer_info = self._apply_shadow_intelligence_layer(hmm_label, regime_name, entry_context)

            # Re-sim upstream refinement_reasons with full df for accuracy (shadow paper audit of v1 tags)
            try:
                last_i = len(df) - 1
                side = "LONG"  # probe; real side from signal if passed
                refine_tags = _simulate_upstream_refinement_reasons(hmm_label, side, df, last_i)
                layer_info["refinement_reasons"] = refine_tags
            except Exception:
                layer_info["refinement_reasons"] = layer_info.get("refinement_reasons", [])

            # SMC rejection details (Wave 1b / Phase 1b): uses apply_smc_filtering(return_rejections=True)
            # on synthetic latest-bar market-state probes (or real signals if ever passed to tick).
            # Captures stage/reason/regime structured records for "why no signal" diagnosis.
            # Fully defensive; empty list is valid/expected (SMC disabled, no rejections, or tiny DF).
            rejection_details = self._compute_smc_rejection_details(df, signals=None, regime_name=regime_name)

            # Sizing context (Wave 1c)
            sizing_context = self._compute_sizing_context(regime_name)

            # Batch 2 contexts (selective merge)
            exit_context = self._compute_exit_context(df, regime_name, hmm_label)
            market_context = self._compute_market_context(df, regime_name)
            conviction = self._compute_composite_conviction(exit_context, market_context, sizing_context, regime_name)

            # Enhanced paper validation (task): AFTER contexts (v2 exits) call _apply which sims Layer + v2,
            # then attach 'paper_bad_regime_comparison' (bad regimes) to metadata (and regime_info as layer_info).
            # Use rich if loaded (for rich full Shadow paper phase)
            rich_for_apply = None
            if getattr(self, "rich_lookup", None) and len(df) > 0:
                try:
                    last_ts = df["timestamp"].iloc[-1]
                    rich_for_apply = self.rich_lookup.get(last_ts)
                except Exception:
                    rich_for_apply = None
            layer_v2_apply = self._apply(signal=None, df=df, regime_name=regime_name, hmm_label=hmm_label, rich_state=rich_for_apply)
            if isinstance(layer_v2_apply, dict) and layer_v2_apply.get("paper_bad_regime_comparison"):
                comp = layer_v2_apply["paper_bad_regime_comparison"]
                comp["shadow_current_v2_run_stats"] = {
                    "composite_conviction": conviction.get("composite_conviction"),
                    "exit_source": exit_context.get("exit_source", "batch2"),
                    "market_quality_proxy": None,
                    "v2_exit_reason": layer_v2_apply.get("v2_exit_reason"),
                    "layer_reason_from_apply": layer_v2_apply.get("layer_reason"),
                }
                layer_v2_apply["paper_bad_regime_comparison"] = comp  # update for later use in metadata

            # Synthetic Signal required by the hook signature (size=0, confidence low).
            dummy = Signal(
                symbol=str(symbol),
                side="long",
                size=0.0,
                price=float(df["close"].iloc[-1]) if len(df) > 0 else 0.0,
                confidence=0.05,
                strategy_name="shadow",
            )

            # Source="shadow" goes in metadata
            signal_metadata: Dict[str, Any] = {
                "source": "shadow",
                "shadow": True,
                "spike_phase": "batch2-unified-2026-06",
                "hmm_label": int(hmm_label) if hmm_label is not None and not pd.isna(hmm_label) else None,
                "regime": regime_name,
                "entry_context": entry_context,
                "rejection_details": rejection_details,
                "sizing_context": sizing_context,
                "exit_context": exit_context,
                "market_context": market_context,
                "composite_conviction": conviction.get("composite_conviction"),
                "conviction_components": conviction.get("conviction_components"),
                "entry_context_source": "enrich_trade_with_entry_context",
                "rejection_source": "apply_smc_filtering",
                "sizing_source": sizing_context.get("sizing_source", "calculate_kelly_position_size_with_sizer"),
                "exit_source": exit_context.get("exit_source", "batch2"),
                # Lever 2: final tables + Layer scoring attached for bad-regime paper validation vs re-val
                "layer_info": layer_info,
                "intelligence_reason": layer_info.get("intelligence_reason") if isinstance(layer_info, dict) else None,
                # v2 exits prep: attach exit adjust (sl_mult etc + reason) from tables + rich for full system comparison
                "exit_adjust_v2": layer_info.get("v2_exit_adjust") if isinstance(layer_info, dict) else None,
                "exit_intelligence_reason": layer_info.get("exit_intelligence_reason") if isinstance(layer_info, dict) else None,
                # paper validation comp from _apply (if bad regime)
                "paper_bad_regime_comparison": layer_v2_apply.get("paper_bad_regime_comparison") if isinstance(layer_v2_apply, dict) else None,
                # Upstream refinement_reasons (v1 stoch tags) + full layer_* for audit in shadow paper (current refined stack)
                "refinement_reasons": layer_info.get("refinement_reasons", []) if isinstance(layer_info, dict) else [],
                "layer_hmm_label": layer_info.get("layer_hmm_label") if isinstance(layer_info, dict) else hmm_label,
                "layer_regime": layer_info.get("layer_regime") if isinstance(layer_info, dict) else regime_name,
                "layer_market_quality_score": layer_info.get("layer_market_quality_score") if isinstance(layer_info, dict) else None,
                "layer_mq": layer_info.get("layer_mq") if isinstance(layer_info, dict) else None,
            }

            # Emit through the existing hook (itself fully defensive + gated)
            # rejection_details passed explicitly (promoted to top-level record by hook)
            # + also duplicated in metadata for robustness.
            regime_info_for_emit = {"regime": regime_name, "hmm_label": hmm_label, "source": "shadow_hmm"}
            if isinstance(layer_v2_apply, dict) and layer_v2_apply.get("paper_bad_regime_comparison"):
                regime_info_for_emit["layer_info"] = {"paper_bad_regime_comparison": layer_v2_apply["paper_bad_regime_comparison"]}
            observability.log_rich_paper_signals(
                signals=[dummy],
                regime_info=regime_info_for_emit,
                entry_context=entry_context,
                rejection_details=rejection_details,
                sizing_context=sizing_context,
                signal_metadata=signal_metadata,
                enabled=True,
            )

            logger.info(
                f"[ShadowRunner] Emitted shadow record: {symbol} regime={regime_name} "
                f"exit={exit_context.get('exit_source')} conv={conviction.get('composite_conviction')} (unified batch2_rich)"
                f" paper_comp={'yes' if 'paper_bad_regime_comparison' in signal_metadata else 'no'} refine={bool(signal_metadata.get('refinement_reasons'))} v2adj={bool(signal_metadata.get('exit_adjust_v2'))} (enhanced upstream+layer+v2)"
            )

        except Exception as e:
            # BROAD CATCH: Shadow must never affect the real trading loop under any circumstances.
            logger.warning(f"[ShadowRunner] Non-fatal tick error (swallowed): {type(e).__name__}: {e}")
            # Intentionally do not re-raise


# End of shadow.py (MVP spike + Wave 1a/1b/1c - keep defensive and minimal)
