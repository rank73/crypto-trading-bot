#!/usr/bin/env bash
# Print a Python interpreter that can import project deps (pandas, etc.).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

_candidates() {
  [[ -n "${PYTHON_BIN:-}" ]] && echo "$PYTHON_BIN"
  [[ -x "$ROOT/.venv/bin/python" ]] && echo "$ROOT/.venv/bin/python"
  [[ -x "$HOME/miniconda3/bin/python3" ]] && echo "$HOME/miniconda3/bin/python3"
  [[ -x "$HOME/anaconda3/bin/python3" ]] && echo "$HOME/anaconda3/bin/python3"
  command -v python3 2>/dev/null || true
}

for py in $(_candidates); do
  if "$py" -c "import pandas" >/dev/null 2>&1; then
    echo "$py"
    exit 0
  fi
done

echo "No Python with pandas found. Set PYTHON_BIN or activate your venv." >&2
exit 1