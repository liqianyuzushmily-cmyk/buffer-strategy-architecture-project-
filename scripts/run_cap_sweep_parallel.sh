#!/usr/bin/env bash
# Parallel cap sweep (batch 1): run all caps concurrently.
# Resumes completed seeds via baseline_cli's skip logic.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PY="${NOC_PYTHON:-$ROOT/.venv/bin/python}"
if [ ! -x "$PY" ]; then PY="$(command -v python3)"; fi
RUN_BASE="${NOC_RUN_ROOT:-$ROOT/results/reruns/v2/$(date +%Y%m%d_%H%M%S)_$$}"
OUT="$RUN_BASE/cap_sweep_uniform"
mkdir -p "$OUT"
exec > >(tee "$OUT/parallel_batch.log") 2>&1
export PY OUT

run_cap() {
  local c="$1"
  echo "===== START cap_${c} $(date '+%H:%M:%S') ====="
  "$PY" scripts/baseline_cli.py --loads 0.55 0.60 0.625 0.65 --seeds 1 2 3 4 5 \
    --warmup 20000 --measure 200000 --segment 50000 --cycle-limit 2000000 --no-reuse \
    --policy capped --cap "$c" --output "$OUT/cap_${c}" \
    && echo "===== DONE cap_${c} $(date '+%H:%M:%S') =====" \
    || { echo "===== FAILED cap_${c} $(date '+%H:%M:%S') ====="; return 1; }
}
export -f run_cap
printf '%s\n' 8 9 10 11 12 16 24 32 | xargs -P "${NOC_JOBS:-2}" -I{} bash -c 'run_cap "$1"' _ {}
rc=$?
if [ "$rc" -eq 0 ]; then echo "ALL CAPS DONE $(date '+%H:%M:%S')"; else echo "ALL CAPS FAILED rc=$rc $(date '+%H:%M:%S')"; exit 1; fi
