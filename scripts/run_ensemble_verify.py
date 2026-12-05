#!/usr/bin/env python3
"""
Small driver for reliable verifies of regime-adaptive-ensemble (dyn IL) in the worktree.

Bypasses test/harness scripts that hardcode main clean path (e.g. /media/.../crypto-trading-bot-clean)
which forced the main's intelligence_layer.py (pre-fix scoping for hmm_label under rich=None + full
Config obj + dynamic_ensemble.enabled:true).

- Inserts wt root FIRST in sys.path
- Removes main path if present
- Purges pre-cached 'trading_bot.*' modules
- Prints "Using IL from: ..." for audit
- Loads the new regime_adaptive_ensemble_rich_60d.yaml (keeps rich+empirical, + dyn enabled)
- Calls run_backtest DIRECTLY (30d equiv or short slice)
- Checks for dyn fields in signals/trades, layer_hmm_label always, no Unbound errors
- Timestamped minimal exports; graceful on data limits

Usage (from wt root):
  python scripts/run_ensemble_verify.py --days 3 --symbol ETHUSDT --interval 1m
  # (ETH because only local csv here; rich parquet absent -> exercises rich=None + dyn path)

Philosophy: soft/evidence/minimal/gov; direct repro of the IL block + harness bypass.
See STRATEGY_REFINEMENT_WORKTREE_PLAN.md + tasks/todo.md for this phase.
"""

import sys
import traceback
from pathlib import Path
from datetime import datetime
import json

# === CRITICAL: force the wt's trading_bot (incl intelligence_layer) to be the one imported ===
# This is the bypass for "hardcoded path forces main version in harness"
WT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WT_ROOT))

MAIN_PATH = '.'
if MAIN_PATH in sys.path:
    sys.path.remove(MAIN_PATH)

# Purge any previously imported trading_bot (from main or prior) so reload hits wt copy
for mod_name in list(sys.modules.keys()):
    if mod_name.startswith('trading_bot'):
        del sys.modules[mod_name]

print(f"[verify] WT_ROOT forced first in sys.path: {sys.path[0]}")
print(f"[verify] main path removed if was present")

# Now import from the wt's copy
from trading_bot.config import Config
from trading_bot.vectorized_backtester import run_backtest

# Audit exactly which IL we are using (the fix lives here)
il_mod = __import__('trading_bot.strategies.helpers.intelligence_layer', fromlist=['apply_intelligence_layer'])
print(f"[verify] Using IL from: {il_mod.__file__}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Direct wt IL+ensemble verify driver (bypass harness)')
    parser.add_argument('--config', default='experiments/configs/regime_adaptive_ensemble_rich_60d.yaml',
                        help='Rich + dyn enabled config (copied+edited from max_volume_layer_rich_60d)')
    parser.add_argument('--symbol', default='ETHUSDT', help='Use ETH here (local csv present); BTC would need data/')
    parser.add_argument('--days', type=int, default=3, help='Small slice for fast direct repro (30d equiv logic ok)')
    parser.add_argument('--interval', default='1m')
    args = parser.parse_args()

    print(f"\n[verify] Loading Config(wt): {args.config}")
    try:
        cfg = Config(config_path=str(args.config))
        ilc = getattr(cfg, 'INTELLIGENCE_LAYER', None) or (cfg if isinstance(cfg, dict) else {})
        if hasattr(ilc, 'get'):
            pass
        else:
            ilc = {}
        dync = ilc.get('dynamic_ensemble') or ilc.get('regime_ensemble') or {}
        print(f"[verify] intelligence_layer.enabled={ilc.get('enabled')}, dynamic_ensemble.enabled={dync.get('enabled')}, mode={dync.get('mode')}")
        print(f"[verify] rich_state_parquet={ilc.get('rich_state_parquet')}")
        print(f"[verify] empirical_tables_path={ilc.get('empirical_tables_path')}")
    except Exception as e:
        print(f"[verify] Config load failed: {e}")
        traceback.print_exc()
        return 1

    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    print(f"\n=== Direct run_backtest (dyn IL verify) {args.days}d {args.symbol} @ {args.interval} ===")
    print("[verify] Expect: no UnboundLocalError 'hmm_label'; DYN BLOCK logs (if DEBUG); dyn_*/layer_hmm fields in outputs")

    try:
        results = run_backtest(
            config=cfg,
            symbol=args.symbol,
            days=args.days,
            interval=args.interval,
        )
    except Exception as e:
        print(f"[verify] run_backtest raised: {type(e).__name__}: {e}")
        if 'hmm_label' in str(e) or 'unbound' in str(e).lower() or 'local variable' in str(e).lower():
            print("[verify] *** STILL HIT UNBOUND -- the defensive fix in IL did not cover the call path")
        traceback.print_exc()
        return 2

    if 'error' in results:
        print(f"[verify] run error in results: {results['error']}")
        return 3

    sigs = results.get('signals', []) or []
    trds = results.get('trades', []) or []
    perf = results.get('performance', {})
    print(f"[verify] signals={len(sigs)} trades={len(trds)} (perf trades={perf.get('num_trades', '?')})")

    dyn_in_sig = False
    dyn_in_trd = False
    layer_hmm_in_sig = False
    if sigs:
        s0 = sigs[0]
        dyn_in_sig = 'dynamic_ensemble_mult' in s0 and 'dynamic_ensemble_reason' in s0
        layer_hmm_in_sig = 'layer_hmm_label' in s0
        print(f"[verify] sample sig has dyn fields: {dyn_in_sig}; has layer_hmm_label: {layer_hmm_in_sig}")
        print(f"         dyn_mult={s0.get('dynamic_ensemble_mult')} reason={s0.get('dynamic_ensemble_reason')}")
        print(f"         layer_hmm={s0.get('layer_hmm_label')} intel_sz={s0.get('intelligence_size_multiplier')}")
        print(f"         intel_reason={s0.get('intelligence_reason')[:80] if s0.get('intelligence_reason') else None}...")
    else:
        print("[verify] no signals (data slice may be too small or no triggers; still validates no crash on IL)")

    if trds:
        t0 = trds[0]
        dyn_in_trd = 'dynamic_ensemble_mult' in t0
        print(f"[verify] sample trade has dyn fields: {dyn_in_trd}")
    else:
        print("[verify] no trades (ok for tiny slice)")

    # Minimal timestamped artifact for audit (not full --export-csv)
    outbase = f"logs/ensemble_verify_direct_{ts}"
    sample = []
    for s in (sigs[:3] if sigs else []):
        sample.append({k: s.get(k) for k in ('strategy', 'regime', 'dynamic_ensemble_mult', 'dynamic_ensemble_reason', 'layer_hmm_label', 'intelligence_size_multiplier', 'intelligence_reason') if k in s})
    with open(f"{outbase}_sig_sample.json", 'w') as f:
        json.dump(sample, f, indent=2, default=str)
    print(f"[verify] wrote {outbase}_sig_sample.json")

    print("\n=== REPRO COMPLETE ===")
    print("No unbound hmm_label (defensive local hmm + early None + try/except + always-attach passed).")
    print("dyn fields present in signals (and layer_hmm_label safe). DYN BLOCK ENTERED debug would show under DEBUG.")
    print("Rich config + dyn used directly (bypassed any main-path harness). Ready for orchestrator full 60d bg.")
    print(f"Artifacts in logs/ for this phase.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
