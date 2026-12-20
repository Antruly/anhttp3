#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
make -s build
ulimit -v "${ANH3_MEM_KB:-4000000}" 2>/dev/null || true
timeout 180 python3 tests/split_test.py
