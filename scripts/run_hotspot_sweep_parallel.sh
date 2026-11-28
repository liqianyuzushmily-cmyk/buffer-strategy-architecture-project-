#!/usr/bin/env bash
# Parallel hotspot sweep (batch 3). Resumes completed seeds.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PY="${NOC_PYTHON:-$ROOT/.venv/bin/python}"
if [ ! -x "$PY" ]; then PY="$(command -v python3)"; fi
RUN_BASE="${NOC_RUN_ROOT:-$ROOT/results/reruns/v2/$(date +%Y%m%d_%H%M%S)_$$}"
OUT="$RUN_BASE/hotspot_cap"
mkdir -p "$OUT"
exec > >(tee "$OUT/parallel_batch.log") 2>&1
export PY OUT

run_one() {
  local load="$1" ton="$2" pol="$3" cap="$4"
  local lp=${load//./p}
  local label args
  case "$pol" in
    fixed) label="load${lp}_ton${ton}_fixed"; args="--policy fixed" ;;
    shared) label="load${lp}_ton${ton}_shared"; args="--policy shared" ;;
    *) label="load${lp}_ton${ton}_cap${cap}"; args="--policy capped --cap $cap" ;;
  esac
  echo "===== START $label $(date '+%H:%M:%S') ====="
  "$PY" scripts/baseline_cli.py --traffic hotspot --hotspot-node 5 \
    --loads "$load" --seeds 1 2 3 4 5 \
    --warmup 20000 --measure 200000 --segment 50000 --cycle-limit 2000000 --no-reuse \
    --ton "$ton" $args --output "$OUT/$label" \
    && echo "===== DONE $label $(date '+%H:%M:%S') =====" \
    || { echo "===== FAILED $label $(date '+%H:%M:%S') ====="; return 1; }
}
export -f run_one
{
  for load in 0.25 0.275 0.30; do
    for ton in 8 32 128; do
      echo "$load $ton fixed -"
      echo "$load $ton shared -"
      for c in 9 10 11 12; do echo "$load $ton capped $c"; done
    done
  done
} | xargs -P "${NOC_JOBS:-2}" -n 4 bash -c 'run_one "$@"' _
rc=$?
if [ "$rc" -eq 0 ]; then echo "ALL HOTSPOT DONE $(date '+%H:%M:%S')"; else echo "ALL HOTSPOT FAILED rc=$rc $(date '+%H:%M:%S')"; exit 1; fi
