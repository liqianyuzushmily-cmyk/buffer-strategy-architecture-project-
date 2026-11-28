#!/usr/bin/env bash
# Validate the new traffic generators and the extended baseline_cli, end to end.
# Runs INSIDE WSL. Outputs under xianqing/results_validate_traffic.
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PY="${NOC_PYTHON:-$ROOT/.venv/bin/python}"
if [ ! -x "$PY" ]; then PY="$(command -v python3)"; fi
RUN_BASE="${NOC_RUN_ROOT:-$ROOT/results/reruns/v2/$(date +%Y%m%d_%H%M%S)_$$}"
RUN="$RUN_BASE/generator_validation"
mkdir -p "$RUN"
exec > >(tee "$RUN/validate.log") 2>&1

echo "== syntax check =="
"$PY" -m py_compile scripts/traffic_gen.py scripts/baseline_cli.py
echo "py_compile OK"

echo "== generator checks =="
"$PY" scripts/validate_traffic_gen.py

echo "== tiny end-to-end onoff (fixed + shared) =="
"$PY" scripts/baseline_cli.py --traffic onoff --ton 128 --duty 0.5 \
  --loads 0.1 --seeds 1 --warmup 2000 --measure 10000 --segment 5000 \
  --cycle-limit 200000 --no-reuse --policy fixed --output "$RUN/onoff_fixed"
"$PY" scripts/baseline_cli.py --traffic onoff --ton 128 --duty 0.5 \
  --loads 0.1 --seeds 1 --warmup 2000 --measure 10000 --segment 5000 \
  --cycle-limit 200000 --no-reuse --policy shared --output "$RUN/onoff_shared"

echo "== tiny end-to-end hotspot (fixed + shared) =="
"$PY" scripts/baseline_cli.py --traffic hotspot --ton 128 --duty 0.5 --hotspot-node 5 \
  --loads 0.1 --seeds 1 --warmup 2000 --measure 10000 --segment 5000 \
  --cycle-limit 200000 --no-reuse --policy fixed --output "$RUN/hotspot_fixed"
"$PY" scripts/baseline_cli.py --traffic hotspot --ton 128 --duty 0.5 --hotspot-node 5 \
  --loads 0.1 --seeds 1 --warmup 2000 --measure 10000 --segment 5000 \
  --cycle-limit 200000 --no-reuse --policy shared --output "$RUN/hotspot_shared"

echo "VALIDATION DONE"
