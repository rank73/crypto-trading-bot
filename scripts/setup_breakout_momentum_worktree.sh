#!/usr/bin/env bash
# Bootstrap Breakout/Momentum research worktree from main repo.
# Sacred: does NOT start any soak; does NOT touch champion PID/config.
set -euo pipefail

MAIN_REPO="."
WT_PATH="../worktrees/breakout-momentum-v1"
BRANCH="research/breakout-momentum-v1"
BASE="integration/transition-post-batch2"

# Prefer worktree-local script once branch exists (parity with GRC/scalp bootstrap).
if [[ -x "$WT_PATH/scripts/setup_breakout_momentum_worktree.sh" ]] && [[ "${1:-}" != "--force-main" ]]; then
  exec "$WT_PATH/scripts/setup_breakout_momentum_worktree.sh" "$@"
fi

mkdir -p ../worktrees
cd "$MAIN_REPO"

git fetch origin 2>/dev/null || true

if [[ -d "$WT_PATH" ]]; then
  echo "Worktree exists: $WT_PATH"
  git -C "$WT_PATH" branch --show-current || true
  git -C "$WT_PATH" rev-parse --short HEAD || true
  echo "Charter: $WT_PATH/docs/worktrees/BREAKOUT_MOMENTUM_WORKTREE_CHARTER.md"
  echo "Matrix:  $WT_PATH/research/breakout-momentum-v1/00_matrix/RESEARCH_MATRIX.md"
  echo "Hard rule: never launch soak via launch_d1_soak.sh for this arm."
  exit 0
fi

if git rev-parse --verify "$BASE" >/dev/null 2>&1; then
  BASE_REF="$BASE"
elif git rev-parse --verify "origin/$BASE" >/dev/null 2>&1; then
  BASE_REF="origin/$BASE"
else
  echo "ERROR: base ref not found: $BASE" >&2
  exit 1
fi

if git show-ref --verify --quiet "refs/heads/$BRANCH"; then
  git worktree add "$WT_PATH" "$BRANCH"
else
  git worktree add -b "$BRANCH" "$WT_PATH" "$BASE_REF"
fi

echo "Created: $WT_PATH (branch $BRANCH from $BASE_REF)"
echo "Charter: $WT_PATH/docs/worktrees/BREAKOUT_MOMENTUM_WORKTREE_CHARTER.md"
echo "Hard rule: never launch soak via launch_d1_soak.sh for this arm."
echo "Next: Phase 0 matrix + hypotheses; harness before any paper soak."
