#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ulimit -v "${ANH3_MEM_KB:-3000000}" 2>/dev/null || true

run_bin() {
  if [ -n "${ANH3_ONLY:-}" ] && ! printf ',%s,' "${ANH3_ONLY}" | grep -q ",$1,"; then return; fi
  if [ ! -x "build/$1" ]; then
    echo "missing build/$1 (run make build first)" >&2
    exit 1
  fi
  echo "== $1"
  timeout "${ANH3_TEST_TIMEOUT:-60}" "./build/$1"
}
for t in qpack_test frame_test conn_test ctest qtest lifecycle_test; do
  run_bin "$t"
done

want() { [ -z "${ANH3_ONLY:-}" ] || printf ',%s,' "${ANH3_ONLY}" | grep -q ",$1,"; }
if [ -x build/h3_oracle ]; then
  if want diff_test; then echo "== diff_test"; timeout 300 python3 tests/diff_test.py; fi
  if want encoder_diff_test; then echo "== encoder_diff_test"; timeout 300 python3 tests/encoder_diff_test.py; fi
else
  echo "diff_test: skipped (build/h3_oracle unavailable)"
  echo "encoder_diff_test: skipped (build/h3_oracle unavailable)"
fi

if want split_test; then
  echo "== split_test"
  timeout 300 python3 tests/split_test.py
fi
