#!/bin/bash
# =============================================================================
# Maximum Visibility A+B Diagnostic Collection Launcher
# =============================================================================
# This is the recommended way to run focused, high-signal-volume
# paper diagnostic collection windows during the exploration phase.
#
# Usage examples:
#   ./launch_max_visibility.sh --iterations 200
#   ./launch_max_visibility.sh --minutes 180
#   ./launch_max_visibility.sh --iterations 400   # for bigger data push
#
# All aggressive diagnostic overrides are applied automatically.
# =============================================================================

echo "=== Launching Maximum Visibility A+B Collection Window ==="
echo "Mode: Fast historical-replay (preferred for large diagnostic tests)"
echo ""
echo "  LARGE TEST (recommended):  ./launch_max_visibility.sh --replay --replay-steps 3000 --replay-window 500"
echo "  Live fallback:             ./launch_max_visibility.sh --iterations 200"
echo ""
echo "  Add --replay-start 2500000 etc. to target high-signal historical periods (Feb 2026 etc.)"
echo ""
echo "Phase 5 Inc 2 note (sacred parallel for richer):"
echo "  For richer runs (paper_richer_iter1 etc.): use this for the modern unified path."
echo "  ALWAYS run sacred volume baseline in parallel terminal for comparison:"
echo "    PYTHONPATH=. python main.py --config experiments/configs/max_volume.yaml"
echo "  (or with --replay etc. via this script + max_volume.yaml for volume baseline)."
echo "  Richer live (future): requires testnet + this parallel sacred control."
echo ""

exec python scripts/run_paper_diagnostic_collection.py --max-visibility "$@"
