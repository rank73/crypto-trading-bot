#!/usr/bin/env bash
# Bootstrap the Opportunity Perception (RTHI) research worktree.
# Usage: ./scripts/setup_opportunity_perception_worktree.sh [--recreate]
set -euo pipefail

RECREATE=false
if [[ "${1:-}" == "--recreate" ]]; then
  RECREATE=true
fi

MAIN_REPO="."
WORKTREE_ROOT="../worktrees"
WT_NAME="opportunity-perception-rthi"
WT_PATH="${WORKTREE_ROOT}/${WT_NAME}"
BRANCH="worktree/opportunity-perception-rthi"
BASE_BRANCH="integration/transition-post-batch2"

log() { printf '[rthi-setup] %s\n' "$*"; }
die() { printf '[rthi-setup] ERROR: %s\n' "$*" >&2; exit 1; }

[[ -d "$MAIN_REPO/.git" ]] || die "Main repo not found at $MAIN_REPO"

cd "$MAIN_REPO"
git fetch origin 2>/dev/null || log "fetch skipped (offline or no remote)"

if [[ -d "$WT_PATH" ]]; then
  if $RECREATE; then
    log "Removing existing worktree at $WT_PATH"
    git worktree remove --force "$WT_PATH" 2>/dev/null || rm -rf "$WT_PATH"
    git branch -D "$BRANCH" 2>/dev/null || true
  else
    log "Worktree already exists: $WT_PATH"
    log "Use --recreate to rebuild. Opening existing worktree."
    exit 0
  fi
fi

mkdir -p "$WORKTREE_ROOT"

if git show-ref --verify --quiet "refs/heads/${BRANCH}"; then
  log "Branch $BRANCH exists; adding worktree"
  git worktree add "$WT_PATH" "$BRANCH"
else
  log "Creating branch $BRANCH from $BASE_BRANCH"
  git worktree add -b "$BRANCH" "$WT_PATH" "$BASE_BRANCH"
fi

# Worktree-local docs + data scaffold
mkdir -p "$WT_PATH/docs/worktrees"
mkdir -p "$WT_PATH/data/rthi"
mkdir -p "$WT_PATH/logs/rthi"
mkdir -p "$WT_PATH/trading_bot/rthi"
mkdir -p "$WT_PATH/tests"
mkdir -p "$WT_PATH/experiments/configs"

# Copy charter + PR plan from main (idempotent)
for doc in OPPORTUNITY_PERCEPTION_WORKTREE_CHARTER.md OPPORTUNITY_PERCEPTION_PR_PLAN.md; do
  if [[ -f "$MAIN_REPO/docs/worktrees/$doc" ]]; then
    cp "$MAIN_REPO/docs/worktrees/$doc" "$WT_PATH/docs/worktrees/$doc"
  fi
done

# Worktree README
cat > "$WT_PATH/docs/worktrees/README_RTHI.md" <<'EOF'
# Opportunity Perception RTHI Worktree

**Branch:** `worktree/opportunity-perception-rthi`

## Quick start

```bash
cd ../worktrees/opportunity-perception-rthi
source .venv/bin/activate 2>/dev/null || true
pytest tests/test_rthi_* -q 2>/dev/null || echo "RTHI tests not yet implemented — start PR-1"

# Read the charter
less docs/worktrees/OPPORTUNITY_PERCEPTION_WORKTREE_CHARTER.md
```

## Implementation order

1. PR-1: `trading_bot/rthi/schemas.py` + config `paper_rthi_witness_soak.yaml`
2. PR-2: `OpportunityWitnessService` — **observe only**, no trading
3. PR-3–PR-6: Grafana + analog + replay
4. PR-7–PR-9: Track B (ablation required before main merge)

## Parallel soak

Run witness arm alongside champion (main repo):

```bash
# Main repo champion (unchanged)
./scripts/launch_d1_soak.sh

# This worktree (after PR-2)
PAPER_SOAK_CONFIG=experiments/configs/paper_rthi_witness_soak.yaml python main.py --mode paper
```

## Sync from main

```bash
git fetch origin
git rebase origin/integration/transition-post-batch2
```
EOF

# Stub package init (PR-1 will flesh out)
if [[ ! -f "$WT_PATH/trading_bot/rthi/__init__.py" ]]; then
  cat > "$WT_PATH/trading_bot/rthi/__init__.py" <<'EOF'
"""Real-Time Historical Intelligence (RTHI) — opportunity perception layer."""
__version__ = "0.1.0"
EOF
fi

# Witness schema placeholder
if [[ ! -f "$WT_PATH/trading_bot/rthi/schemas.py" ]]; then
  cat > "$WT_PATH/trading_bot/rthi/schemas.py" <<'EOF'
"""RTHI event schemas — PR-1 implementer: expand per charter §5 M1."""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class OpportunityType(str, Enum):
    STOCH_PARTIAL_SETUP = "stoch_partial_setup"
    STOCH_RECOVERY_CROSS = "stoch_recovery_cross"
    INTRABAR_FLUSH = "intrabar_flush"
    INTRABAR_BOUNCE = "intrabar_bounce"
    REGIME_LOCAL_MISMATCH = "regime_local_mismatch"
    RSI_APPROACH_OS = "rsi_approach_os"


@dataclass
class OpportunityEvent:
    event_time: datetime
    symbol: str
    opportunity_type: OpportunityType
    price: float
    stoch_k: Optional[float] = None
    stoch_d: Optional[float] = None
    rsi: Optional[float] = None
    hmm_regime: Optional[str] = None
    local_regime: Optional[str] = None
    historical_analog: Optional[Dict[str, Any]] = None
    historical_bucket: Optional[Dict[str, Any]] = None
    meta_edge: Optional[float] = None
    reasons: List[str] = field(default_factory=list)
    rthi_methods: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_time": self.event_time.isoformat(),
            "symbol": self.symbol,
            "opportunity_type": self.opportunity_type.value,
            "price": self.price,
            "stoch_k": self.stoch_k,
            "stoch_d": self.stoch_d,
            "rsi": self.rsi,
            "hmm_regime": self.hmm_regime,
            "local_regime": self.local_regime,
            "historical_analog": self.historical_analog,
            "historical_bucket": self.historical_bucket,
            "meta_edge": self.meta_edge,
            "reasons": self.reasons,
            "rthi_methods": self.rthi_methods,
        }
EOF
fi

chmod +x "$WT_PATH/scripts/setup_opportunity_perception_worktree.sh" 2>/dev/null || true

log "Worktree ready: $WT_PATH"
log "Branch: $BRANCH"
log "Next: cd $WT_PATH && cat docs/worktrees/README_RTHI.md"
log "Implement PR-1 per docs/worktrees/OPPORTUNITY_PERCEPTION_PR_PLAN.md"