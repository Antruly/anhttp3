#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
make -s build oracle
ulimit -v "${ANH3_MEM_KB:-4000000}" 2>/dev/null || true
timeout 120 python3 tests/diff_test.py
timeout 120 python3 tests/encoder_diff_test.py
