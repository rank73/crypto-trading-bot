#!/usr/bin/env python3
"""
Temporary debug runner for paper trading with FULL [DIAG-DEEP] logging enabled.

This forces the internal diagnostic instrumentation so you can see exactly
what is happening inside StrategyManager (per-symbol calls, DataFrame state,
raw signal counts per strategy, etc.).

Usage:
    python scripts/run_paper_with_full_debug.py

    # Recommended: run + log at the same time
    python scripts/run_paper_with_full_debug.py 2>&1 | tee -a logs/paper_full_debug_$(date +%Y%m%d_%H%M%S).log

For long runs (hours), use screen or tmux:
    screen -S paperdebug
    python scripts/run_paper_with_full_debug.py 2>&1 | tee -a logs/paper_full_debug_$(date +%Y%m%d_%H%M%S).log
    # (detach with Ctrl+A then D, reattach with screen -r paperdebug)
"""

import sys
from pathlib import Path

# Make sure we can import from the project root
project_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project_root))

import trading_bot.strategy_manager as sm

# ============================================================
# MONKEY-PATCH: Force full DIAG-DEEP logging
# ============================================================
_original_init = sm.StrategyManager.__init__

def _patched_init(self, *args, **kwargs):
    _original_init(self, *args, **kwargs)
    self._force_diagnostic_logging = True

sm.StrategyManager.__init__ = _patched_init

print("[DEBUG RUNNER] Full _force_diagnostic_logging has been enabled on StrategyManager.")
print("[DEBUG RUNNER] You will now see detailed [DIAG-DEEP] output on every cycle.")
print("=" * 70)

# Now run the normal entry point
from main import main

if __name__ == "__main__":
    main()
