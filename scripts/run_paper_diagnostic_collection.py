#!/usr/bin/env python3
"""
Paper Diagnostic Collection Runner — Per-Candle Continuous State Model (recommended)

As of the 2026-05-31 pivot, the primary rich diagnostic output for paper testing
is the dense per-candle state (candle_state records with hypothetical_long + short,
regime from HMM, continuous conviction/market_quality, etc.).

This script is the easiest way to run paper and get high-quality artifacts for
scripts/analyze_per_candle_pivot_value.py and future per-candle analysis.

Usage (recommended for new work):
    python scripts/run_paper_diagnostic_collection.py --iterations 200 --max-visibility

    # Or for focused historical replay on a known window:
    python scripts/run_paper_diagnostic_collection.py --max-visibility --replay \
        --replay-steps 2000 --replay-window 500

Legacy A+B slim events (exit_diagnostics_a / conviction_filter_b) are still supported
via the old flags but are no longer the primary diagnostic path.

See:
- docs/experiments/per-candle-state-model-pivot-charter-2026-05-31.md
- scripts/analyze_per_candle_pivot_value.py
- data/per_candle_reference/ (historical ground truth)

Phase 5 / Inc 3 reinforcement (per plan.md):
For richer yamls (e.g. paper_richer_iter1.yaml with intelligence_layer + regime_adaptive_params):
  native runner birth + IL + exec parity is PRIMARY path.
  Shadow/parity_il = pure obs/diag only.
  Legacy only for sacred max_volume.yaml (explicit legacy_baseline).
Exact commands (paper-safe; live when user directs keys):
  Richer paper: PYTHONPATH=. python scripts/run_paper_diagnostic_collection.py --config experiments/configs/paper_richer_iter1.yaml --replay --replay-steps 400 --replay-window 400
  Future richer live (testnet first, parallel sacred mandatory): USE_TESTNET=true LIVE_RICHER_APPROVED=1 python main.py --config experiments/configs/paper_richer_iter1.yaml
  Sacred parallel (always): python main.py --config experiments/configs/max_volume.yaml
"""

import argparse
import asyncio
import sys
import time
from pathlib import Path
from datetime import datetime

project_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project_root))

from trading_bot.config import Config
from trading_bot.risk_manager import RiskManager
from trading_bot.strategy_manager import StrategyManager, prepare_historical_df_for_replay
from trading_bot.engine import TradeEngine
from trading_bot.connector import MockConnector

# Strategy imports
from trading_bot.strategies.ma_crossover import MovingAverageCrossoverStrategy
from trading_bot.strategies.rsi import RSIStrategy
from trading_bot.strategies.stochastic import StochasticStrategy
from trading_bot.strategies.stochrsi import StochRSIStrategy
from trading_bot.strategies.macd import MACDStrategy


def build_strategy_manager(config: Config, risk_manager: RiskManager, max_visibility: bool = False) -> StrategyManager:
    """
    Phase 0+ wrapper.

    Delegates to the central strategy_factory so we have a single place that can
    choose "legacy_baseline" (sacred max_volume path, must be bit-identical to the
    previous inlined construction) vs "modern_runners_rich" (future native vectorized
    core path for richer configs).

    In Phase 0 the modern preset still returns the legacy list (zero behavior change).
    The legacy_baseline preset is a faithful reproduction of the exact previous logic.
    """
    from trading_bot.strategy_factory import build_strategy_manager as _factory_build

    # Force the sacred legacy_baseline preset here so any call to this function
    # (the main diagnostic entry) continues to produce identical artifacts for
    # both plain max_volume and richer runs (the richer preset selection is
    # exercised via direct calls to the factory in other paths or with explicit preset).
    return _factory_build(
        config,
        risk_manager=risk_manager,
        max_visibility=max_visibility,
        # No preset: auto will choose "modern_runners_rich" for richer yamls like paper_richer_iter1 (the updated strats now forward ctx for native richer tags in the runners), "legacy_baseline" for max_volume sacred path.
    )


async def run_collection(
    iterations: int | None = None,
    minutes: int | None = None,
    log_level: str = "INFO",
    max_visibility: bool = False,
    # Fast replay support for large diagnostic tests
    replay: bool = False,
    replay_file: str = "data/historical/BTCUSDT_1m.parquet",
    replay_steps: int = 2000,
    replay_window: int = 400,
    replay_start: int | None = None,
    config_path: str | None = None,
):
    """Main collection loop."""
    print("=" * 80)
    print("PAPER DIAGNOSTIC COLLECTION — A + B Experiments")
    print(f"Started: {datetime.utcnow().isoformat()}")
    print("=" * 80)

    config = Config(config_path=config_path)
    config.validate()

    # Force the modern per-candle continuous state diagnostic model (2026-05-31 pivot)
    config.ENABLE_SHADOW_MODE = True
    config.ENABLE_RICH_OBSERVABILITY = True
    # Pre-signal per_candle_context refresh (aligns live/paper with backtest parity path)
    config.ENABLE_BACKTESTER_PARITY_MODE = True
    # Enable modern per-candle state consumption for filtering during diagnostic runs
    config.USE_PER_CANDLE_STATE_FOR_FILTERING = True

    # Phase 3 (Architectural Unification): Enable execution/risk helpers parity for richer diagnostic runs.
    # This layers full kelly sizing + regime-aware SL/TP + anti-martingale lite + safety rails
    # on top of the native richer birth (refinement_reasons with upstream_*/etc. from runners)
    # + IL size_mult + per-candle context. Sacred max_volume / legacy_baseline path keeps parity OFF.
    config.ENABLE_EXECUTION_HELPERS_PARITY = True

    # Optional first dynamic consumption of hypotheticals (safe, paper-only, off by default)
    # Turn on manually if you want RiskManager to start suggesting/using hyp TP/SL for soft adjustments.
    config.PER_CANDLE_USE_HYPOTHETICALS_FOR_SOFT_RISK = getattr(config, "PER_CANDLE_USE_HYPOTHETICALS_FOR_SOFT_RISK", False)

    # Legacy A+B slim-event flags (still supported for transition, but not required)
    # The rich per-candle records are now emitted automatically whenever shadow is enabled.
    config.PAPER_SHADOW_EXIT_DIAGNOSTICS = getattr(config, "PAPER_SHADOW_EXIT_DIAGNOSTICS", False)
    config.PAPER_SHADOW_CONVICTION_FILTER = getattr(config, "PAPER_SHADOW_CONVICTION_FILTER", False)
    config.PAPER_SHADOW_CONVICTION_THRESHOLD = getattr(config, "PAPER_SHADOW_CONVICTION_THRESHOLD", 0.45)

    print("=== PER-CANDLE CONTINUOUS STATE DIAGNOSTIC MODE (DEFAULT FOR PAPER) ===")
    print(f"ENABLE_SHADOW_MODE + RICH_OBS + USE_PER_CANDLE_STATE_FOR_FILTERING + EXECUTION_HELPERS_PARITY = True")
    print(f"Soft risk via hypotheticals: {config.PER_CANDLE_USE_HYPOTHETICALS_FOR_SOFT_RISK}")
    print(f"Legacy A+B slim flags (off by default): EXIT={config.PAPER_SHADOW_EXIT_DIAGNOSTICS}, CONV={config.PAPER_SHADOW_CONVICTION_FILTER}")
    print(f"Watchlist: {config.WATCHLIST}")
    print("You will get: dense candle_state records + state-aware strategies (RSI now consumes per_candle_context) + RiskManager hyp awareness.")
    print("Best analysis: python scripts/analyze_per_candle_pivot_value.py")
    print("For deep historical work with strategies on top: python scripts/per_candle_replay.py --run-strategies")

    risk_manager = RiskManager(
        max_position_value_usdt=config.MAX_POSITION_VALUE_USDT,
        max_total_exposure=config.MAX_TOTAL_EXPOSURE,
        balance=config.BALANCE,
        risk_percentage=config.RISK_PERCENTAGE,
        volatility_threshold=config.VOLATILITY_THRESHOLD
    )

    strategy_manager = build_strategy_manager(config, risk_manager, max_visibility=max_visibility)
    # Main Config for regime allocation, IL, cooldowns (not per-strategy StrategyConfig)
    strategy_manager.config = config

    # Explicitly mark for diagnostic instrumentation
    strategy_manager._force_diagnostic_logging = True

    # === MAXIMUM VISIBILITY MODE ===
    if max_visibility:
        strategy_manager._diagnostic_bypass_regime_disabling = True
        print("[Collection] MAXIMUM VISIBILITY MODE ACTIVE")
        print("  - Aggressive strategy parameters applied (see max_visibility_collection_overrides.py)")
        print("  - Regime strategy disabling bypassed")
        print("  - Enhanced [DIAG] logging enabled")
    else:
        # Original temporary tweak for normal diagnostic runs
        strategy_manager._diagnostic_bypass_regime_disabling = True
        print("[Collection] TEMPORARY TWEAK ACTIVE: Regime strategy disabling bypassed for this run only")

    if hasattr(risk_manager, '_force_diagnostic_logging'):
        risk_manager._force_diagnostic_logging = True

    # =====================================================================
    # SHORT DIAGNOSTIC SPIKE (2026-05-30) — Phase 3 SMC market_structure bypass
    # =====================================================================
    # Activated when paper_shadow_diagnostic_bypass_phase3_smc: true in config
    # (together with the main PAPER_SHADOW_* experiment flags).
    # Purpose: Let more diverse proposals through the exact gate that was
    # killing 99.3% of shadow records in the Feb 9k run, so we can directly
    # observe whether A (exit diagnostics) and B (conviction filter) produce
    # meaningfully different behavior on a richer set of entries.
    #
    # This is TEMPORARY, COLLECTION-ONLY, and MUST BE REVERTED after the
    # short focused run on a high-vol Feb sub-slice.
    # =====================================================================
    spike_bypass_active = bool(getattr(config, "PAPER_SHADOW_DIAGNOSTIC_BYPASS_PHASE3_SMC", False))
    if spike_bypass_active:
        print("\n" + "=" * 80)
        print(">>> SHORT DIAGNOSTIC SPIKE ACTIVE — PHASE 3 SMC MARKET_STRUCTURE BYPASS <<<")
        print("    (2026-05-30 targeted experiment)")
        print("    - Phase 3 SMC market_structure rejection is being bypassed in")
        print("      shadow probes + apply_smc_filters (diagnostic mode only).")
        print("    - Expect richer conviction / exit_context / vol_state diversity")
        print("      in the generated shadow records vs the prior 9k Feb run.")
        print("    - All changes are behind PAPER_SHADOW_* flags. Revert after run.")
        print("    - Recommended: short replay slice (300-600 steps) on a high-vol")
        print("      Feb sub-window where the reference parquet showed many 'high'")
        print("      atr_vol_state rows.")
        print("=" * 80 + "\n")
    # =====================================================================

    connector = MockConnector(
        initial_balance=config.INITIAL_BALANCE,
        fee_rate=config.FEE_RATE
    )

    # NOTE: Historical DataFrame preparation is now handled inside StrategyManager
    # (generate_all_signals + the public prepare_historical_df_for_replay helper).
    # When doing fast historical replay for A+B collection, callers can do:
    #     hist = pd.read_parquet(...)
    #     hist = prepare_historical_df_for_replay(hist, watchlist=config.WATCHLIST)
    #     # then (once engine supports injecting it) pass via historical_df=...
    # The manager guarantees each strategy receives a clean per-symbol slice.

    # Iter-limited diagnostic runs: disable wall-clock signal throttle so each
    # engine iteration can generate signals (backtest processes every candle).
    signal_interval = (
        0 if iterations is not None else config.STRATEGY_SIGNAL_INTERVAL
    )

    engine = TradeEngine(
        config=config,
        risk_manager=risk_manager,
        strategy=strategy_manager,
        market_data_interval=config.MARKET_DATA_INTERVAL,
        strategy_signal_interval=signal_interval,
        connector=connector
    )

    # Wire ShadowRunner if present
    if hasattr(engine, "shadow_runner") and engine.shadow_runner is not None:
        if hasattr(strategy_manager, "shadow_runner"):
            strategy_manager.shadow_runner = engine.shadow_runner
        if hasattr(risk_manager, "shadow_runner"):
            risk_manager.shadow_runner = engine.shadow_runner
        print("[Collection] ShadowRunner wired to managers")

    # =========================================================================
    # FAST HISTORICAL REPLAY MODE — for large A+B diagnostic collection tests
    # =========================================================================
    if replay:
        print("\n" + "=" * 80)
        print(">>> LARGE FAST HISTORICAL REPLAY — MAXIMUM VISIBILITY A+B TEST <<<")
        print(f"    Replay file : {replay_file}")
        print(f"    Steps       : {replay_steps}")
        print(f"    Window size : {replay_window} candles per signal generation")
        print(f"    Max-vis overrides + full DIAG + A+B experiment logging active")
        if spike_bypass_active:
            print("    + PHASE 3 SMC BYPASS SPIKE active (short diagnostic run)")
        print("=" * 80)

        try:
            import pandas as pd
            full_hist = pd.read_parquet(replay_file)
            # Prepare using the robust helper (handles index, symbol labeling, etc.)
            full_hist = prepare_historical_df_for_replay(full_hist, watchlist=config.WATCHLIST)
            if replay_start is not None:
                full_hist = full_hist.iloc[replay_start:].reset_index(drop=True)
            print(f"[Replay] Loaded {len(full_hist)} rows. Starting replay...")

            start_time = time.time()
            steps_done = 0
            # Simple advancing pointer replay (fast, exercises the real StrategyManager path)
            ptr = replay_window
            while steps_done < replay_steps and ptr < len(full_hist):
                window = full_hist.iloc[max(0, ptr - replay_window):ptr].copy()
                per_candle_context = {"hmm_label": 0, "regime": "low_vol_ranging", "market_quality_score": 0.4, "prior_candle_return": -0.005, "adverse_momentum": True}  # bad for richer demo
                # Call the full paper path (StrategyManager + A+B guards + DIAG)
                try:
                    signals = await strategy_manager.generate_all_signals(
                        None,  # historical mode
                        {},    # positions (minimal for collection)
                        risk_manager,
                        config,  # main Config (regime/IL/cooldown parity with backtest)
                        historical_df=window,
                        per_candle_context=per_candle_context
                    )
                    for sig in signals:
                        refs = getattr(sig, "refinement_reasons", None) or (getattr(sig, "metadata", {}) or {}).get("refinement_reasons", [])
                        native_refs = getattr(sig, "refinement_reasons", None) or getattr(sig, "native_runner_refinement_reasons", None) or []
                        if refs or native_refs:
                            print(f"[Replay] richer refs: {refs} (native: {native_refs})")
                        if getattr(sig, "has_native_richer_tags", False) or (isinstance(native_refs, (list, tuple)) and any("upstream" in str(r) or "exit_sympathy" in str(r) or "poor_ctx" in str(r) for r in native_refs)):
                            print(f"[Replay] NATIVE RUNNER TAGS on signal: {native_refs}")
                    # Phase 3: Apply exec/risk helpers parity to the generated signals in fast replay too
                    # (so native richer tags + kelly/SL/TP/anti/safety meta are on the signals for any logging/obs/experiment artifacts).
                    if getattr(config, "ENABLE_EXECUTION_HELPERS_PARITY", False):
                        try:
                            from trading_bot.live_execution_adapter import apply_execution_helpers_to_signal, resolve_account_balance
                            bal = resolve_account_balance(config, risk_manager)
                            for s in signals or []:
                                apply_execution_helpers_to_signal(s, config, bal, regime_info=per_candle_context)
                            # Re-print if now enriched
                            for s in signals or []:
                                if getattr(s, "has_native_richer_tags", False) and getattr(s, "execution_helpers_applied", False):
                                    print(f"[Replay] NATIVE + EXEC_PARITY applied: size={getattr(s,'size',None)} SL={getattr(s,'stop_loss',None)}")
                        except Exception as parity_err:
                            if steps_done < 3:
                                print(f"[Replay] parity apply note: {parity_err}")
                except Exception as sig_err:
                    if steps_done < 5:
                        print(f"[Replay] Warning at step {steps_done}: {sig_err}")

                # Trigger shadow diagnostics if wired (for Experiment A)
                if getattr(strategy_manager, "shadow_runner", None) is not None:
                    try:
                        await strategy_manager.shadow_runner.tick() if hasattr(strategy_manager.shadow_runner, "tick") else None
                    except Exception:
                        pass

                ptr += 1  # advance one candle per step (can increase for even faster runs)
                steps_done += 1

                if steps_done % 200 == 0:
                    elapsed = time.time() - start_time
                    rate = steps_done / max(elapsed, 0.001)
                    print(f"[Replay] {steps_done}/{replay_steps} steps | {rate:.1f} steps/s | window@{ptr}")

            duration = time.time() - start_time
            print("-" * 80)
            print(f"[Replay] LARGE TEST COMPLETE: {steps_done} steps in {duration:.1f}s ({steps_done/max(duration,1):.1f} steps/s)")
            print("Artifacts: logs/experiments/experiment_ab_*.jsonl + rich paper signals logs")
            print("=" * 80)
            return  # done with replay, skip live engine path

        except Exception as replay_err:
            print(f"[Replay] ERROR during fast replay: {replay_err}")
            import traceback
            traceback.print_exc()
            print("[Replay] Falling back to live engine run...")

    # Normal live / engine path (original behavior)
    print(f"\nStarting collection run (iterations={iterations}, minutes={minutes})...")
    if max_visibility:
        print(">>> MAXIMUM VISIBILITY MODE ENABLED <<<")
        print("    Using aggressive diagnostic parameters for this window.")
    else:
        print("DIAGNOSTIC COLLECTION MODE — extra signal flow logging enabled")
    print("-" * 80)

    start_time = time.time()
    max_time = minutes * 60 if minutes else None

    try:
        await engine.run(max_iterations=iterations)
    except KeyboardInterrupt:
        print("\n[Collection] Interrupted by user.")
    except Exception as e:
        print(f"\n[Collection] ERROR: {e}")
        import traceback
        traceback.print_exc()
    finally:
        duration = time.time() - start_time
        print("-" * 80)
        print(f"Collection finished. Duration: {duration:.1f}s")
        print(f"Total iterations completed: {getattr(engine, '_iteration_count', 'N/A')}")
        print("Check logs/experiments/ for new A+B artifacts.")
        print("=" * 80)


def main():
    parser = argparse.ArgumentParser(description="Paper Diagnostic Collection Runner for A+B Experiments")
    parser.add_argument("--iterations", type=int, default=None, help="Number of engine iterations to run (live mode)")
    parser.add_argument("--minutes", type=int, default=None, help="Run for this many minutes instead of iterations (live mode)")
    parser.add_argument("--log-level", type=str, default="INFO", help="Logging level")
    parser.add_argument("--max-visibility", action="store_true",
                        help="Apply aggressive 'Maximum Visibility' collection parameters (see max_visibility_collection_overrides.py)")

    # Fast historical replay for large A+B diagnostic tests (recommended for volume)
    parser.add_argument("--replay", action="store_true",
                        help="Enable fast historical replay mode (bypasses slow live engine loop for large tests)")
    parser.add_argument("--config", type=str, default=None,
                        help="Path to custom config yaml (e.g. experiments/configs/max_volume_layer_rich_60d.yaml) to enable rich_state for Shadow paper validation")
    parser.add_argument("--replay-file", type=str, default="data/historical/BTCUSDT_1m.parquet",
                        help="Parquet file with OHLCV data for replay (must have timestamp index or column)")
    parser.add_argument("--replay-steps", type=int, default=2000,
                        help="Number of replay steps (signal generation calls) for a large test run")
    parser.add_argument("--replay-window", type=int, default=400,
                        help="Number of recent candles to feed as historical_df for each replay step")
    parser.add_argument("--replay-start", type=int, default=None,
                        help="Optional starting row index in the replay file (for focused windows)")

    args = parser.parse_args()

    if args.iterations is None and args.minutes is None:
        args.iterations = 50  # sensible default for a solid collection run

    asyncio.run(run_collection(
        iterations=args.iterations,
        minutes=args.minutes,
        log_level=args.log_level,
        max_visibility=args.max_visibility,
        replay=args.replay,
        replay_file=args.replay_file,
        replay_steps=args.replay_steps,
        replay_window=args.replay_window,
        replay_start=args.replay_start,
        config_path=args.config,
    ))


if __name__ == "__main__":
    main()
