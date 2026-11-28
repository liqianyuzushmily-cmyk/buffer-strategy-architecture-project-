#!/usr/bin/env bash
# Batch 4: mixed interference (background-alone vs mixed) at the review design point.
# Runs INSIDE WSL. Outputs under xianqing/results/mixed_interference.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PY="${NOC_PYTHON:-$ROOT/.venv/bin/python}"
if [ ! -x "$PY" ]; then PY="$(command -v python3)"; fi
RUN_BASE="${NOC_RUN_ROOT:-$ROOT/results/reruns/v2/$(date +%Y%m%d_%H%M%S)_$$}"
OUT="$RUN_BASE/mixed_interference"
mkdir -p "$OUT"
exec > >(tee "$OUT/batch.log") 2>&1

SEEDS="1 2 3 4 5"

run() {
  local label="$1"; shift
  echo "===== START $label $(date '+%H:%M:%S') ====="
  if "$PY" scripts/mixed_cli.py --seeds $SEEDS "$@" --output "$OUT/$label"; then
    echo "===== DONE $label $(date '+%H:%M:%S') ====="
  else
    echo "===== FAILED $label $(date '+%H:%M:%S') ====="
    return 1
  fi
}

run fixed --policy fixed
run shared --policy shared
for c in 9 10 11 12; do
  run "cap${c}" --policy capped --cap "$c"
done

echo "ALL MIXED DONE $(date '+%H:%M:%S')"
