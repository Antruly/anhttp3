#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
ulimit -v "${ANH3_MEM_KB:-4000000}" 2>/dev/null || true
if [ ! -s tests/bench/bench_data.bin ]; then
  python3 tests/bench/gen_data.py
fi
exec python3 tests/bench/run_bench.py
