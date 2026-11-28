#!/usr/bin/env bash
# Mixed multi-strength scan: stronger hotspot interference.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PY="${NOC_PYTHON:-$ROOT/.venv/bin/python}"
if [ ! -x "$PY" ]; then PY="$(command -v python3)"; fi
RUN_BASE="${NOC_RUN_ROOT:-$ROOT/results/reruns/v2/$(date +%Y%m%d_%H%M%S)_$$}"
OUT="$RUN_BASE/mixed_strength"
mkdir -p "$OUT"
exec > >(tee "$OUT/batch.log") 2>&1
export PY OUT

run() {
  local label="$1"; shift
  echo "===== START $label $(date '+%H:%M:%S') ====="
  "$PY" scripts/mixed_cli.py --seeds 1 2 3 4 5 "$@" --output "$OUT/$label" \
    && echo "===== DONE $label $(date '+%H:%M:%S') =====" \
    || { echo "===== FAILED $label $(date '+%H:%M:%S') ====="; return 1; }
}
export -f run

pids=()
for hr in 0.20 0.25; do
  h=${hr//./p}
  for pol in fixed shared cap9 cap12; do
    case "$pol" in
      fixed) args="--policy fixed" ;;
      shared) args="--policy shared" ;;
      cap9) args="--policy capped --cap 9" ;;
      cap12) args="--policy capped --cap 12" ;;
    esac
    run "hr${h}_${pol}" --hot-rate "$hr" --bg-rate 0.20 --ton 128 $args &
    pids+=($!)
  done
done
rc=0
for p in "${pids[@]}"; do wait "$p" || rc=1; done
if [ "$rc" -eq 0 ]; then echo "MIXED STRENGTH DONE $(date '+%H:%M:%S')"; else echo "MIXED STRENGTH FAILED $(date '+%H:%M:%S')"; exit 1; fi
