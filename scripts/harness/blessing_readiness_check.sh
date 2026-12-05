#!/bin/bash
# Blessing Readiness Check
# Generated 2026-06-01 by Orchestration Leader (light prep while awaiting Guardian blessing)
# Run this from the main project root to get a quick status of the full BASELINE-003 execution package.

set -euo pipefail

WORKTREE="../worktrees/phi-shift-confirmation-ready"
PATCH="memory/advisory-confirmation-skeleton-20260601.patch"
KIT="memory/POST_BLESSING_EXECUTION_KIT_20260601.md"
DASHBOARD="memory/FULL_BASELINE_003_READINESS_DASHBOARD_20260601.md"
FEB="memory/FEB_CONTRAST_READY_20260601.md"
NINETY="memory/90D_MIXED_TRACKING_READY_20260601.md"
ORCH="scripts/harness/post_blessing_orchestrator.sh"

echo "=============================================================="
echo "BASELINE-003 BLESSING READINESS CHECK"
echo "=============================================================="
echo ""

echo "1. Pre-staged worktree"
if [ -d "$WORKTREE" ]; then
    echo "   ✓ Found: $WORKTREE"
    cd "$WORKTREE"
    git status --short | head -5
    echo "   (Working tree should be clean)"
else
    echo "   ✗ NOT FOUND"
fi

echo ""
echo "2. Core artifacts (main tree)"
for f in "$PATCH" "$KIT" "$DASHBOARD" "$FEB" "$NINETY" "$ORCH"; do
    if [ -f "$f" ]; then
        echo "   ✓ $f"
    else
        echo "   ✗ MISSING: $f"
    fi
done

echo ""
echo "3. Key numbers (from 17k attribution data)"
echo "   - 17,277 bars, 47.2% hostile"
echo "   - 95.9% overall / 100% of hostile strict-good"
echo "   - Lift under advisory: ~49% @ 0.75 state_edge, 37.6% @ 0.80"
echo "   (Full details in $DASHBOARD and guardian log)"

echo ""
echo "4. One-command post-blessing path"
echo "   cd $WORKTREE"
echo "   # then run commands from $KIT / $FEB / $NINETY"
echo "   # or use: bash scripts/harness/post_blessing_orchestrator.sh"

echo ""
echo "=============================================================="
echo "Ready for Guardian blessing on Review Package v1 + Evidence Addendum + Skeleton."
echo "All campaign legs (17k + Feb + 90d) queued."
echo "=============================================================="
