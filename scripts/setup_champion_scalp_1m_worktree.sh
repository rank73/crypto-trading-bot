#!/usr/bin/env bash
# Bootstrap Champion 1m Scalp experiment worktree from main repo.
# Sacred: does NOT start any soak; does NOT touch champion PID/config.
set -euo pipefail

MAIN_REPO="."
WT_PATH="../worktrees/champion-scalp-1m"
BRANCH="experiment/champion-scalp-1m"
BASE="integration/transition-post-batch2"

if [[ -x "$WT_PATH/scripts/setup_champion_scalp_1m_worktree.sh" ]] && [[ "${1:-}" != "--force-main" ]]; then
  # Prefer worktree-local script once branch exists (parity with GRC bootstrap).
  exec "$WT_PATH/scripts/setup_champion_scalp_1m_worktree.sh" "$@"
fi

mkdir -p ../worktrees
cd "$MAIN_REPO"

git fetch origin 2>/dev/null || true

if [[ -d "$WT_PATH" ]]; then
  echo "Worktree exists: $WT_PATH"
  git -C "$WT_PATH" branch --show-current || true
  exit 0
fi

# Prefer local BASE tip (includes soak/harness work); fall back to origin.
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
echo "Charter: $WT_PATH/docs/worktrees/CHAMPION_SCALP_1M_CHARTER.md"
echo "Hard rule: never launch soak via launch_d1_soak.sh for this arm."
echo "Next: implement PR-1 isolation in worktree only; Phase 1 harness before any paper soak."
