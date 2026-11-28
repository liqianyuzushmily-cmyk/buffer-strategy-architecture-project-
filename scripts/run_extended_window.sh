#!/usr/bin/env bash
# Extended-window steady-state / P99 convergence re-check for flagged key points.
# Runs INSIDE WSL. Outputs under xianqing/results/extended_window.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PY="${NOC_PYTHON:-$ROOT/.venv/bin/python}"
if [ ! -x "$PY" ]; then PY="$(command -v python3)"; fi
RUN_BASE="${NOC_RUN_ROOT:-$ROOT/results/reruns/v2/$(date +%Y%m%d_%H%M%S)_$$}"
OUT="$RUN_BASE/extended_window"
mkdir -p "$OUT"
exec > >(tee "$OUT/batch.log") 2>&1
export PY OUT

run() {
  local label="$1"; shift
  echo "===== START $label $(date '+%H:%M:%S') ====="
  "$PY" scripts/baseline_cli.py --warmup 20000 --measure 800000 --segment 50000 \
    --cycle-limit 4000000 --no-reuse "$@" --output "$OUT/$label" \
    && echo "===== DONE $label $(date '+%H:%M:%S') =====" \
    || { echo "===== FAILED $label $(date '+%H:%M:%S') ====="; return 1; }
}
export -f run

pids=()
run bernoulli_load0p65_fixed   --loads 0.65 --seeds 1 2 3 4 5 --policy fixed & pids+=($!)
run bernoulli_load0p65_cap11   --loads 0.65 --seeds 1 2 3 4 5 --policy capped --cap 11 & pids+=($!)
run bernoulli_load0p65_shared  --loads 0.65 --seeds 1 2 3 4 5 --policy shared & pids+=($!)
run bernoulli_load0p625_fixed  --loads 0.625 --seeds 1 2 3 4 5 --policy fixed & pids+=($!)
run bernoulli_load0p625_shared --loads 0.625 --seeds 1 2 3 4 5 --policy shared & pids+=($!)
run hotspot_rho030_ton128_fixed  --traffic hotspot --hotspot-node 5 --ton 128 --loads 0.30 --seeds 1 2 3 4 5 --policy fixed & pids+=($!)
run hotspot_rho030_ton128_shared --traffic hotspot --hotspot-node 5 --ton 128 --loads 0.30 --seeds 1 2 3 4 5 --policy shared & pids+=($!)
rc=0
for p in "${pids[@]}"; do wait "$p" || rc=1; done
if [ "$rc" -eq 0 ]; then echo "EXTENDED WINDOW DONE $(date '+%H:%M:%S')"; else echo "EXTENDED WINDOW FAILED $(date '+%H:%M:%S')"; exit 1; fi
