#!/usr/bin/env bash
# Bootstrap Volume Spike Prediction research worktree from main repo.
set -euo pipefail
MAIN_REPO="."
WT_PATH="../worktrees/volume-spike-prediction-v1"
BRANCH="research/volume-spike-prediction-v1"
BASE="integration/transition-post-batch2"

if [[ -x "$WT_PATH/scripts/setup_volume_spike_prediction_worktree.sh" ]] && [[ "${1:-}" != "--force-main" ]]; then
  exec "$WT_PATH/scripts/setup_volume_spike_prediction_worktree.sh" "$@"
fi

mkdir -p ../worktrees
cd "$MAIN_REPO"
git fetch origin 2>/dev/null || true

if [[ -d "$WT_PATH" ]]; then
  echo "Worktree exists: $WT_PATH"
  git -C "$WT_PATH" branch --show-current || true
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
