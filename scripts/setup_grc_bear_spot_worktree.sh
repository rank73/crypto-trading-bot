#!/usr/bin/env bash
# Bootstrap GRC bear-spot research worktree from main repo.
set -euo pipefail
MAIN_REPO="."
WT_PATH="../worktrees/grc-bear-spot"
BRANCH="research/grc-bear-spot"
BASE="integration/transition-post-batch2"

if [[ -x "$WT_PATH/scripts/setup_grc_bear_spot_worktree.sh" ]]; then
  exec "$WT_PATH/scripts/setup_grc_bear_spot_worktree.sh" "$@"
fi

mkdir -p ../worktrees
cd "$MAIN_REPO"
git fetch origin 2>/dev/null || true
if [[ -d "$WT_PATH" ]]; then
  echo "Worktree exists: $WT_PATH"
  exit 0
fi
git worktree add -b "$BRANCH" "$WT_PATH" "$BASE" 2>/dev/null \
  || git worktree add "$WT_PATH" "$BRANCH"
echo "Created: $WT_PATH (branch $BRANCH)"
echo "Charter: $WT_PATH/docs/worktrees/GRC_BEAR_SPOT_WORKTREE_CHARTER.md"