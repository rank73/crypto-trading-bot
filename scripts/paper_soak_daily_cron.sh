#!/usr/bin/env bash
# Cron-friendly daily soak rollup — run once per day while always-on soak continues.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
DATE="${1:-$(date -u +%Y-%m-%d)}"
python3 scripts/paper_soak_segments.py
python3 scripts/paper_soak_daily.py --date "$DATE"
python3 scripts/analyze_soak_jsonl.py || true
python3 scripts/compare_soak_vs_h1.py || true