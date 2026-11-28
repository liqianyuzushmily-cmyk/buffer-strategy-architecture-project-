#!/usr/bin/env bash
# Parallel bursty-uniform sweep (batch 2). Resumes completed seeds.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PY="$ROOT/.venv-wsl/bin/python"
OUT="$ROOT/results/bursty_uniform_cap"
mkdir -p "$OUT"
exec > >(tee "$OUT/parallel_batch.log") 2>&1
export PY OUT

run_one() {
  local ton="$1" pol="$2" cap="$3"
  local label args
  case "$pol" in
    fixed) label="ton${ton}_fixed"; args="--policy fixed" ;;
    shared) label="ton${ton}_shared"; args="--policy shared" ;;
    *) label="ton${ton}_cap${cap}"; args="--policy capped --cap $cap" ;;
  esac
  echo "===== START $label $(date '+%H:%M:%S') ====="
  "$PY" scripts/baseline_cli.py --traffic onoff --loads 0.60 --seeds 1 2 3 4 5 \
    --warmup 20000 --measure 200000 --segment 50000 --cycle-limit 2000000 --no-reuse \
    --ton "$ton" $args --output "$OUT/$label" \
    && echo "===== DONE $label $(date '+%H:%M:%S') =====" \
    || { echo "===== FAILED $label $(date '+%H:%M:%S') ====="; return 1; }
}
export -f run_one
{
  for ton in 8 32 128; do
    echo "$ton fixed -"
    echo "$ton shared -"
    for c in 8 9 10 11 12 32; do echo "$ton capped $c"; done
  done
} | xargs -P 8 -n 3 bash -c 'run_one "$@"' _
rc=$?
if [ "$rc" -eq 0 ]; then echo "ALL BURSTY DONE $(date '+%H:%M:%S')"; else echo "ALL BURSTY FAILED rc=$rc $(date '+%H:%M:%S')"; exit 1; fi
