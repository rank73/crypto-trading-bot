#!/usr/bin/env python3
"""
Per-Candle Historical Replay Runner

This is the rich per-candle replay mode for the continuous state model.

It walks historical data, produces dense candle_state records (same shape as
the live ShadowRunner emission and the historical generator), and can optionally
run your actual strategies on top of that rich state.

This is the primary tool for deep diagnostic work and pre-paper validation.

Usage examples:
    # Just dense per-candle state (fastest)
    python scripts/per_candle_replay.py \
        --data data/historical/BTCUSDT_1m.parquet \
        --start 2026-05-10 --end 2026-05-12 \
        --sample-every 5

    # Dense state + run strategies on the same bars
    python scripts/per_candle_replay.py \
        --data data/historical/BTCUSDT_1m.parquet \
        --start 2026-05-10 --end 2026-05-12 \
        --sample-every 5 \
        --run-strategies

    # Higher fidelity (every bar, slower)
    python scripts/per_candle_replay.py \
        --data data/historical/BTCUSDT_1m.parquet \
        --start 2026-05-10 --end 2026-05-11 \
        --sample-every 1 --run-strategies
"""

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

# Ensure project root is importable
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

# Reuse the heavy lifting from the proven per-candle generator
from scripts.generate_per_candle_state import (
    generate_per_candle_records,
    _get_hmm_detector,
)

from trading_bot.strategy_manager import StrategyManager, prepare_historical_df_for_replay
from trading_bot.risk_manager import RiskManager
from trading_bot.config import Config
from trading_bot.models import Position, Signal
from trading_bot.strategies.ma_crossover import MovingAverageCrossoverStrategy
from trading_bot.strategies.rsi import RSIStrategy
from trading_bot.strategies.stochastic import StochasticStrategy
from trading_bot.strategies.stochrsi import StochRSIStrategy
from trading_bot.strategies.macd import MACDStrategy
from trading_bot.strategies.state_native import StateNativeCore


def build_strategy_manager(config: Config) -> StrategyManager:
    """Build the standard multi-strategy manager used in paper trading."""
    return StrategyManager(
        strategies=[
            MovingAverageCrossoverStrategy(
                config=config.get_diagnostic_strategy_config(
                    short_period=config.SHORT_PERIOD,
                    long_period=config.LONG_PERIOD,
                    watchlist=config.WATCHLIST,
                    timeframe=config.TIMEFRAME,
                )
            ),
            RSIStrategy(
                config=config.get_diagnostic_strategy_config(
                    rsi_period=config.RSI_PERIOD,
                    watchlist=config.WATCHLIST,
                    timeframe=config.TIMEFRAME,
                )
            ),
            StochasticStrategy(
                config=config.get_diagnostic_strategy_config(
                    k_period=config.STOCH_K_PERIOD,
                    d_period=config.STOCH_D_PERIOD,
                    stochastic_oversold_level=config.STOCH_OVERSOLD,
                    stochastic_overbought_level=config.STOCH_OVERBOUGHT,
                    watchlist=config.WATCHLIST,
                    timeframe=config.TIMEFRAME,
                )
            ),
            StochRSIStrategy(
                config=config.get_diagnostic_strategy_config(
                    stochrsi_rsi_period=config.STOCHRSI_RSI_PERIOD,
                    stochrsi_k_period=config.STOCHRSI_K_PERIOD,
                    stochrsi_d_period=config.STOCHRSI_D_PERIOD,
                    stochrsi_oversold_level=config.STOCHRSI_OVERSOLD,
                    stochrsi_overbought_level=config.STOCHRSI_OVERBOUGHT,
                    watchlist=config.WATCHLIST,
                    timeframe=config.TIMEFRAME,
                )
            ),
            MACDStrategy(
                config=config.get_diagnostic_strategy_config(
                    macd_fast_period=config.MACD_FAST_PERIOD,
                    macd_slow_period=config.MACD_SLOW_PERIOD,
                    macd_signal_period=config.MACD_SIGNAL_PERIOD,
                    watchlist=config.WATCHLIST,
                    timeframe=config.TIMEFRAME,
                )
            ),
            # First proper state-native strategy (per-candle model native logic)
            StateNativeCore(
                config=config.get_diagnostic_strategy_config(
                    watchlist=config.WATCHLIST,
                    timeframe=config.TIMEFRAME,
                )
            ),
        ],
        watchlist=config.WATCHLIST,
        signal_cooldown_minutes=config.SIGNAL_COOLDOWN_MINUTES,
    )


async def run_per_candle_replay(
    data_path: str,
    start: str,
    end: str,
    sample_every: int = 5,
    run_strategies: bool = False,
    simulate_trades: bool = False,
    state_native_only: bool = False,
    output_dir: str = "data/per_candle_replays",
    config_path: str = None,
) -> None:
    """
    Main entry point for rich per-candle historical replay with optional full trade simulation.

    When simulate_trades=True (with run_strategies), the runner maintains simulated
    positions using the real RiskManager (including hypothetical soft-risk nudges)
    and records complete simulated trades with per_candle_context attached at
    entry time, every bar while open, and exit time.

    This is the key missing piece for "simulated buys and sells" under the
    continuous per-candle state model.
    """
    print("=" * 80)
    print("PER-CANDLE HISTORICAL REPLAY RUNNER")
    print(f"Started: {datetime.now().isoformat()}")
    print("=" * 80)
    print(f"Data file     : {data_path}")
    print(f"Window        : {start} → {end}")
    print(f"Sample every  : {sample_every} bar(s)")
    print(f"Run strategies: {run_strategies}")
    print(f"Simulate trades: {simulate_trades}")
    print(f"State-native only: {state_native_only}")
    print("=" * 80)

    start_time = time.time()

    # Load and prepare data
    print("\n[1/4] Loading historical data...")
    full_df = pd.read_parquet(data_path)
    full_df = prepare_historical_df_for_replay(full_df, watchlist=["BTC/USDT"])

    # Ensure we have a proper DatetimeIndex for slicing
    if not isinstance(full_df.index, pd.DatetimeIndex):
        if "timestamp" in full_df.columns:
            full_df = full_df.set_index("timestamp")
        else:
            full_df = full_df.reset_index().set_index("timestamp")

    full_df = full_df.sort_index()

    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)

    mask = (full_df.index >= start_ts) & (full_df.index <= end_ts)
    period_df = full_df.loc[mask].copy()

    if len(period_df) == 0:
        print("ERROR: No data in the requested window.")
        return

    print(f"      Loaded {len(period_df)} bars for the target window.")

    # Generate dense per-candle state (the core value of this mode)
    print("\n[2/4] Generating dense per-candle state (HMM + Batch 2)...")

    # Load config early if we need watchlist for naming
    _config_for_symbol = None
    if run_strategies:
        _config_for_symbol = Config(config_path=config_path) if config_path else Config()
        _config_for_symbol.validate()

    candle_records = generate_per_candle_records(
        df=full_df,  # Pass full df so HMM pre-compute has maximum history
        start_time=start_ts,
        end_time=end_ts,
        symbol=(_config_for_symbol.WATCHLIST[0] if _config_for_symbol and hasattr(_config_for_symbol, 'WATCHLIST') else "BTC/USDT"),
        timeframe="1m",
        lookback_bars=300,
        regime_lookback_bars=8000,
        sample_every=sample_every,
        use_hmm=True,
    )

    if not candle_records:
        print("ERROR: No per-candle records generated.")
        return

    print(f"      Produced {len(candle_records)} dense candle_state records.")

    strategy_signals: List[Dict[str, Any]] = []

    if run_strategies:
        print("\n[3/4] Running strategies against the same historical bars with per-candle state awareness...")
        config = Config(config_path=config_path) if config_path else Config()
        config.validate()

        risk_manager = RiskManager(
            max_position_value_usdt=config.MAX_POSITION_VALUE_USDT,
            max_total_exposure=config.MAX_TOTAL_EXPOSURE,
            balance=config.BALANCE,
            risk_percentage=config.RISK_PERCENTAGE,
        )

        if state_native_only:
            print("      STATE-NATIVE ONLY MODE — using only StateNativeCore")
            strategy_manager = StrategyManager(
                strategies=[StateNativeCore(config=config.get_diagnostic_strategy_config(
                    watchlist=config.WATCHLIST,
                    timeframe=config.TIMEFRAME,
                ))],
                watchlist=config.WATCHLIST,
                signal_cooldown_minutes=config.SIGNAL_COOLDOWN_MINUTES,
            )
        else:
            strategy_manager = build_strategy_manager(config)

        # === Simulated trading state (for --simulate-trades) ===
        simulated_positions: dict[str, Position] = {}
        simulated_trades: list[dict] = []
        sim_balance = float(getattr(config, "BALANCE", 10000.0))
        initial_sim_balance = sim_balance
        if simulate_trades:
            print("      Trade simulation ENABLED — will execute simulated buys/sells using RiskManager + per-candle hypotheticals")

        # Build a robust lookup + advancing "latest" for guaranteed context attachment
        state_by_ts = {pd.Timestamp(r["timestamp"]): r for r in candle_records}
        sorted_state_ts = sorted(state_by_ts.keys())
        latest_ctx: Any = None  # most recent state seen so far (guarantees signals always get rich context after first state)

        # Simple advancing replay — now passing per-candle context to strategies
        steps = 0
        ptr = 400
        replay_df = period_df.reset_index().rename(columns={"index": "timestamp"})

        while steps < len(replay_df) and ptr < len(replay_df):
            window = replay_df.iloc[max(0, ptr - 400):ptr].copy()
            current_ts = window['timestamp'].iloc[-1] if len(window) > 0 else None

            # Robust asof + advancing latest (so every signal after the first state gets full per_candle_context)
            per_candle_ctx = None
            if current_ts is not None:
                ts_key = pd.Timestamp(current_ts)
                # exact
                per_candle_ctx = state_by_ts.get(ts_key)
                if per_candle_ctx is None:
                    # asof: greatest state ts <= current
                    for k in reversed(sorted_state_ts):
                        if k <= ts_key:
                            per_candle_ctx = state_by_ts[k]
                            break
                if per_candle_ctx is None and latest_ctx is not None:
                    per_candle_ctx = latest_ctx  # advancing fallback
                if per_candle_ctx is not None:
                    latest_ctx = per_candle_ctx

            raw_signals_for_sim = []
            try:
                signals = await strategy_manager.generate_all_signals(
                    None,
                    {},
                    risk_manager,
                    config,
                    historical_df=window,
                    per_candle_context=per_candle_ctx,   # <-- NEW: rich state available to strategies
                )

                # Keep raw signals for potential simulation
                raw_signals_for_sim = list(signals)

                for sig in signals:
                    clean_name = sig.strategy_name
                    if "Weighted_Vote" in clean_name or "(" in clean_name:
                        clean_name = sig.strategy_name.split("(")[0].strip() or "Aggregated"

                    # Attach rich per-candle context to the signal for powerful downstream analysis
                    enriched_sig = {
                        "timestamp": getattr(sig, "timestamp", None) or datetime.now(),
                        "symbol": sig.symbol,
                        "side": sig.side,
                        "price": sig.price,
                        "confidence": getattr(sig, "confidence", 0.0),
                        "strategy_name": clean_name,
                        "source": "per_candle_replay",
                    }
                    if per_candle_ctx:
                        # Attach key useful fields + the full context for maximum analysis power
                        enriched_sig.update({
                            "market_quality_at_signal": per_candle_ctx.get("market_quality_score"),
                            "regime_at_signal": per_candle_ctx.get("regime"),
                            "hypothetical_long_rr_at_signal": per_candle_ctx.get("hypothetical_long", {}).get("rr") if isinstance(per_candle_ctx.get("hypothetical_long"), dict) else None,
                            "per_candle_context": per_candle_ctx,   # full rich state
                        })
                    strategy_signals.append(enriched_sig)
            except Exception as e:
                if steps < 3:
                    print(f"      Warning at step {steps}: {e}")

            # ============================================================
            # SIMULATED TRADES (buys and sells with full per-candle state)
            # ============================================================
            if simulate_trades and run_strategies:
                current_price = float(window["close"].iloc[-1]) if len(window) > 0 else 0.0
                current_ts = current_ts or (window["timestamp"].iloc[-1] if len(window) > 0 else None)

                # Feed latest rich state into risk_manager so soft-risk hyp logic activates
                if per_candle_ctx and hasattr(risk_manager, "shadow_runner") and risk_manager.shadow_runner is not None:
                    risk_manager.shadow_runner.latest_candle_state = per_candle_ctx

                # 1. Manage open simulated positions (exits + soft-risk nudges)
                for sym in list(simulated_positions.keys()):
                    pos = simulated_positions[sym]
                    pos.update_price(current_price)

                    # Hard exit checks via RiskManager (includes our new hyp soft-risk if flag enabled)
                    try:
                        exit_sig = risk_manager.check_and_apply_exits(sym, current_price)
                    except Exception:
                        exit_sig = None

                    if exit_sig:
                        # Record rich simulated trade
                        entry_ctx = getattr(pos, "_entry_per_candle_context", per_candle_ctx)
                        entry_ts = getattr(pos, "_entry_timestamp", None)

                        pnl = pos.unrealized_pnl
                        sim_balance += pnl

                        trade_rec = {
                            "entry_timestamp": entry_ts,
                            "exit_timestamp": current_ts,
                            "symbol": sym,
                            "side": pos.side,
                            "entry_price": pos.entry_price,
                            "exit_price": current_price,
                            "pnl": round(pnl, 2),
                            "balance_after": round(sim_balance, 2),
                            "entry_mq": entry_ctx.get("market_quality_score") if isinstance(entry_ctx, dict) else None,
                            "entry_regime": entry_ctx.get("regime") if isinstance(entry_ctx, dict) else None,
                            "entry_hyp_long_rr": entry_ctx.get("hypothetical_long", {}).get("rr") if isinstance(entry_ctx, dict) else None,
                            "exit_mq": per_candle_ctx.get("market_quality_score") if per_candle_ctx else None,
                            "full_entry_context": entry_ctx,
                            "full_exit_context": per_candle_ctx,
                        }
                        simulated_trades.append(trade_rec)

                        # Clean up
                        try:
                            risk_manager.close_position(sym)
                        except Exception:
                            pass
                        del simulated_positions[sym]
                        continue

                    # Extra soft-risk nudge pass (in case check_and_apply_exits didn't trigger it)
                    if getattr(config, "PER_CANDLE_USE_HYPOTHETICALS_FOR_SOFT_RISK", False) and per_candle_ctx:
                        try:
                            hyp_l = per_candle_ctx.get("hypothetical_long", {}) if pos.side == "long" else per_candle_ctx.get("hypothetical_short", {})
                            risk_manager._apply_hypothetical_soft_risk_nudge(
                                sym, pos, current_price, hyp_l if pos.side == "long" else {}, {}, per_candle_ctx.get("market_quality_score")
                            )
                        except Exception:
                            pass

                    # === Deeper integration with RiskManager degradation helper (especially for state-native) ===
                    entry_ctx = getattr(pos, "_entry_per_candle_context", None)
                    if per_candle_ctx and entry_ctx:
                        try:
                            use_helper = getattr(pos, "_opened_by_state_native", False)

                            should_exit = False
                            if use_helper and hasattr(risk_manager, "should_exit_on_state_degradation"):
                                should_exit = risk_manager.should_exit_on_state_degradation(
                                    per_candle_ctx, entry_ctx, mq_drop_threshold=0.10
                                )
                            else:
                                entry_mq = entry_ctx.get("market_quality_score", 0.5) or 0.5
                                curr_mq = per_candle_ctx.get("market_quality_score", 0.5) or 0.5
                                entry_reg = str(entry_ctx.get("regime", "")).lower()
                                curr_reg = str(per_candle_ctx.get("regime", "")).lower()
                                mq_drop = entry_mq - curr_mq
                                regime_worsened = (
                                    ("bear_chop" in curr_reg or "low_vol_ranging" in curr_reg)
                                    and not ("bear_chop" in entry_reg or "low_vol_ranging" in entry_reg)
                                )
                                should_exit = mq_drop > 0.12 or (mq_drop > 0.08 and regime_worsened)

                            if should_exit:
                                pnl = pos.unrealized_pnl
                                sim_balance += pnl

                                trade_rec = {
                                    "entry_timestamp": getattr(pos, "_entry_timestamp", None),
                                    "exit_timestamp": current_ts,
                                    "symbol": sym,
                                    "side": pos.side,
                                    "entry_price": pos.entry_price,
                                    "exit_price": current_price,
                                    "pnl": round(pnl, 2),
                                    "balance_after": round(sim_balance, 2),
                                    "entry_mq": entry_ctx.get("market_quality_score") if isinstance(entry_ctx, dict) else None,
                                    "entry_regime": entry_ctx.get("regime") if isinstance(entry_ctx, dict) else None,
                                    "exit_mq": per_candle_ctx.get("market_quality_score") if per_candle_ctx else None,
                                    "full_entry_context": entry_ctx,
                                    "full_exit_context": per_candle_ctx,
                                    "note": "early_exit_state_degraded",
                                }
                                simulated_trades.append(trade_rec)

                                try:
                                    risk_manager.close_position(sym)
                                except Exception:
                                    pass
                                del simulated_positions[sym]
                                continue
                        except Exception:
                            pass

                # 2. Process new signals → simulated entries (use rich context + hypotheticals for exits)
                for sig in raw_signals_for_sim:
                    if sig.symbol in simulated_positions:
                        continue  # simple: one position per symbol at a time

                    try:
                        size = risk_manager.calculate_position_size(sig.symbol, sig.price) or 0.0
                    except Exception:
                        size = 0.0

                    # Diagnostic fallback: use a small fixed notional so we can exercise the full
                    # simulated buy/sell + per-candle state attachment path even when Kelly returns tiny sizes.
                    if size < 0.01:
                        notional = 1000.0  # diagnostic size
                        size = notional / max(sig.price, 1.0)



                    new_pos = Position(
                        symbol=sig.symbol,
                        side=sig.side,
                        size=size if sig.side == "long" else -abs(size),
                        entry_price=sig.price,
                    )
                    new_pos.update_price(sig.price)
                    new_pos._entry_timestamp = current_ts
                    new_pos._entry_per_candle_context = per_candle_ctx  # <--- full rich state at entry!

                    # Best possible: seed SL/TP directly from the hypothetical levels computed for this exact bar
                    if per_candle_ctx:
                        hyp = per_candle_ctx.get("hypothetical_long" if sig.side == "long" else "hypothetical_short", {})
                        if hyp.get("sl"):
                            new_pos.set_stop_loss(hyp["sl"])
                        if hyp.get("tp"):
                            new_pos.set_take_profit(hyp["tp"])

                    simulated_positions[sig.symbol] = new_pos
                    # Tag for deeper state-aware risk integration
                    new_pos._opened_by_state_native = "StateNative" in getattr(sig, "strategy_name", "") or "StateNative" in str(type(sig))

                    try:
                        risk_manager.open_position(new_pos)
                    except Exception:
                        pass

            ptr += sample_every
            steps += 1

            if steps % 100 == 0:
                elapsed = time.time() - start_time
                rate = steps / max(elapsed, 0.001)
                print(f"      Strategies: {steps} steps | {rate:.1f} steps/s")

        print(f"      Strategies generated {len(strategy_signals)} signals during the replay.")

    # Save artifacts in a clean per-run directory
    print("\n[4/4] Saving artifacts...")

    ts_str = f"{start.replace('-', '')}_to_{end.replace('-', '')}"
    sample_str = f"every{sample_every}"
    run_id = f"{ts_str}_{sample_str}"

    run_dir = Path(output_dir) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    # Save dense per-candle state
    state_df = pd.DataFrame(candle_records)
    state_parquet = run_dir / "per_candle_state.parquet"
    state_jsonl = run_dir / "per_candle_state.jsonl"

    state_df.to_parquet(state_parquet, index=False)
    state_df.to_json(state_jsonl, orient="records", lines=True, date_format="iso")

    print(f"      Saved per-candle state → {run_dir}/")

    # Save strategy signals if we ran any
    if strategy_signals:
        sig_df = pd.DataFrame(strategy_signals)
        sig_parquet = run_dir / "strategy_signals.parquet"
        sig_jsonl = run_dir / "strategy_signals.jsonl"

        sig_df.to_parquet(sig_parquet, index=False)
        sig_df.to_json(sig_jsonl, orient="records", lines=True, date_format="iso")
        print(f"      Saved strategy signals → {run_dir}/")

    # Save simulated trades (the key new capability for "simulated buys and sells")
    # Force-close any remaining open simulated positions at end of period (standard for historical simulation)
    if simulate_trades and simulated_positions:
        final_ts = candle_records[-1]["timestamp"] if candle_records else None
        final_price = candle_records[-1].get("price") if candle_records else 0.0
        for sym, pos in list(simulated_positions.items()):
            pnl = pos.unrealized_pnl
            sim_balance += pnl
            entry_ctx = getattr(pos, "_entry_per_candle_context", None)
            trade_rec = {
                "entry_timestamp": getattr(pos, "_entry_timestamp", None),
                "exit_timestamp": final_ts,
                "symbol": sym,
                "side": pos.side,
                "entry_price": pos.entry_price,
                "exit_price": final_price,
                "pnl": round(pnl, 2),
                "balance_after": round(sim_balance, 2),
                "entry_mq": entry_ctx.get("market_quality_score") if isinstance(entry_ctx, dict) else None,
                "entry_regime": entry_ctx.get("regime") if isinstance(entry_ctx, dict) else None,
                "entry_hyp_long_rr": entry_ctx.get("hypothetical_long", {}).get("rr") if isinstance(entry_ctx, dict) else None,
                "exit_mq": None,
                "full_entry_context": entry_ctx,
                "full_exit_context": None,
                "note": "open_at_end_of_replay",
            }
            simulated_trades.append(trade_rec)
        simulated_positions.clear()

    if simulate_trades and simulated_trades:
        trades_df = pd.DataFrame(simulated_trades)
        trades_parquet = run_dir / "simulated_trades.parquet"
        trades_jsonl = run_dir / "simulated_trades.jsonl"
        trades_df.to_parquet(trades_parquet, index=False)
        trades_df.to_json(trades_jsonl, orient="records", lines=True, date_format="iso")
        print(f"      Saved simulated_trades ({len(trades_df)} trades, including end-of-period closes) → {run_dir}/")

    # Generate a nice README (very useful for reproducibility)
    readme_path = run_dir / "README.md"
    readme = f"""# Per-Candle Replay Run

**Run ID**: {run_id}  
**Generated**: {datetime.now().isoformat()}  
**Data Source**: {data_path}  
**Window**: {start} → {end}  
**Sampling**: every {sample_every} bar(s)  
**Strategies Run**: {run_strategies}  
**State-Native Only**: {state_native_only}  

## Artifacts

- `per_candle_state.parquet` / `.jsonl` — Dense candle_state records (regime, conviction, hypothetical_long/short, etc.)
- `strategy_signals.parquet` / `.jsonl` — Signals generated by strategies during this replay (with context where available)
- `simulated_trades.parquet` / `.jsonl` — **NEW** (when --simulate-trades): Full simulated buys/sells with per_candle_context at entry + exit, realized PnL, soft-risk activity, etc.

## How to Analyze

```bash
python scripts/analyze_per_candle_pivot_value.py
# (future versions will auto-discover runs in data/per_candle_replays/)
```

## Command Used

```bash
python scripts/per_candle_replay.py \\
    --data {data_path} \\
    --start {start} \\
    --end {end} \\
    --sample-every {sample_every} \\
    {"--run-strategies" if run_strategies else ""} \\
    {"--simulate-trades" if simulate_trades else ""} \\
    {"--state-native-only" if state_native_only else ""}
```

This run was produced by the Per-Candle Continuous State model (post 2026-05-31 pivot).
"""
    readme_path.write_text(readme)
    print(f"      Saved README.md → {run_dir}/")

    # Summary
    duration = time.time() - start_time
    print("\n" + "=" * 80)
    print("REPLAY COMPLETE")
    print(f"Duration: {duration:.1f}s")
    print(f"Per-candle records: {len(candle_records)}")
    print(f"Strategy signals  : {len(strategy_signals)}")
    if simulate_trades:
        print(f"Simulated trades  : {len(simulated_trades)}")
    print(f"Artifacts in      : {run_dir}")

    # Quick state-aware summary for the user (mirrors analyzer low-conviction buckets)
    if strategy_signals and "market_quality_at_signal" in pd.DataFrame(strategy_signals).columns:
        mq = pd.DataFrame(strategy_signals)["market_quality_at_signal"].dropna()
        if len(mq) > 0:
            n = len(mq)
            print("State-aware summary (signals at generation time):")
            print(f"  low conviction <0.50: {(mq < 0.50).sum()} / {n}  ({100*(mq<0.50).sum()/n:.1f}%)")
            print(f"  <0.48 (filter threshold): {(mq < 0.48).sum()} / {n}  ({100*(mq<0.48).sum()/n:.1f}%)")
            rr_long = pd.DataFrame(strategy_signals).get("hypothetical_long_rr_at_signal", pd.Series(dtype=float)).dropna()
            print(f"  high-quality >=2.0 hyp RR long: {(rr_long >= 2.0).sum()} / {len(rr_long) or 1} (where present)")
    print("=" * 80)

    print("\nNext steps:")
    print("  python scripts/analyze_per_candle_pivot_value.py   # (now includes simulated trades + state-conditioned PnL)")
    print("  ls -lh data/per_candle_replays/")
    if state_native_only:
        print("  # Pure state-native run — excellent for measuring selectivity of the model")
    if simulate_trades:
        print("  # New rich artifact: simulated_trades.parquet (entry/exit state + PnL attached)")


async def main_async():
    parser = argparse.ArgumentParser(
        description="Rich per-candle historical replay with optional strategy execution"
    )
    parser.add_argument("--data", required=True, help="Path to historical 1m parquet or csv (for yearly BTCUSDT_1m_YYYY.csv use the generate_rich adapter or consolidate first)")
    parser.add_argument("--start", required=True, help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", required=True, help="End date (YYYY-MM-DD)")
    parser.add_argument("--sample-every", type=int, default=5, help="Process every N bars")
    parser.add_argument("--run-strategies", action="store_true", help="Also run strategies on the bars")
    parser.add_argument("--simulate-trades", action="store_true", help="Simulate actual buys/sells + position management using RiskManager (requires --run-strategies). Produces rich simulated_trades with per-candle state at entry/exit.")
    parser.add_argument("--state-native-only", action="store_true", help="Run ONLY the StateNativeCore strategy (clean isolation for state-native experiments). Implies --run-strategies.")
    parser.add_argument("--output-dir", default="data/per_candle_replays")
    parser.add_argument("--config", default=None, help="Optional config yaml path for permissive volume runs (e.g. experiments/configs/max_volume.yaml). Enables 'way too many trades' on historical 2025 windows for Intelligence Layer training data.")

    args = parser.parse_args()

    run_strategies_flag = args.run_strategies or args.state_native_only

    await run_per_candle_replay(
        data_path=args.data,
        start=args.start,
        end=args.end,
        sample_every=args.sample_every,
        run_strategies=run_strategies_flag,
        simulate_trades=args.simulate_trades,
        state_native_only=args.state_native_only,
        output_dir=args.output_dir,
        config_path=args.config,
    )


def main():
    import asyncio
    asyncio.run(main_async())


if __name__ == "__main__":
    main()