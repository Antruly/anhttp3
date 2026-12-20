#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ulimit -v "${ANH3_MEM_KB:-4000000}" 2>/dev/null || true

for t in qpack_test frame_test conn_test ctest qtest; do
  if [ ! -x "build/$t" ]; then
    echo "missing build/$t (run make build first)" >&2
    exit 1
  fi
  echo "== $t"
  timeout 20 "./build/$t"
done

echo "== diff_test"
timeout 120 python3 tests/diff_test.py
echo "== encoder_diff_test"
timeout 120 python3 tests/encoder_diff_test.py
echo "== split_test"
timeout 180 python3 tests/split_test.py
