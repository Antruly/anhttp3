# Evidence log (full-feature continuation round)

All conclusions below come from commands run on this host on 2026-12-21 in
`/home/zwy/projects/anhttp3-full` (branch `feat/full-http3`, author Antruly).
Raw outputs are kept under `docs/evidence/`. No test result is copied from an
earlier round unless explicitly marked.

## Environment / resource limits

- Host: Intel Core Ultra 5 125H, Linux 6.14.0-37-generic x86_64, 18 CPUs;
  shared development machine with load average 7.51 / 7.92 / 8.69 at the start
  of the benchmark (`docs/evidence/bench_host_load.txt`).
- Test binaries run as separate processes with `ulimit -v 2000000` and
  `timeout 60`; oracle/split/C ABI/benchmark commands use `ulimit -v 3000000`
  and `timeout 300` (benchmark outer timeout 550). No process was OOM-killed in
  this round. `tests/run_tests.sh` defaults to `ANH3_MEM_KB=3000000` and
  supports `ANH3_ONLY=qpack_test,diff_test,...` to split runs further.
- Prior-runs OOM note: the previous continuation was killed by the 4 GiB
  cgroup OOM during large test runs; this round split the suites into separate
  bounded processes.

## Functional test evidence

Raw files and observed summaries:

| Test | Command | Raw file | Observed |
| --- | --- | --- | --- |
| AnLang binaries | `make check build lib`; each under `ulimit -v 2000000` | `docs/evidence/anlang_tests.txt` | `qpack_test`, `frame_test`, `conn_test`, `ctest`, `qtest`: ALL OK; `lifecycle_test`: ALL OK |
| C ABI ctypes | `python3 tests/capi_smoke.py` | `docs/evidence/capi_smoke.txt` | `conn lifecycle/push/extension/datagram ok`; corpus parity 2121/2121, 885/885, 492/492; `ALL OK` |
| C11 smoke | `./build/capi_c_smoke` | `docs/evidence/capi_c_smoke.txt` | `52 checks PASS` |
| nghttp3 diff | `python3 tests/diff_test.py` | `docs/evidence/diff_test.txt` | 3006 cases, 328 differences (317 fatal-error reuse, 8 incomplete SETTINGS timing, 3 push-control oracle config), 0 unexpected |
| encoder diff | `python3 tests/encoder_diff_test.py` | `docs/evidence/encoder_diff_test.txt` | 123 cases, 1476 cross-decode checks, 0 failures |
| split/fuzz | `python3 tests/split_test.py` | `docs/evidence/split_test.txt` | 3771 variants (2098 qpack, 1638 conn, 35 blocked), 0 failures |
| QUIC/TLS memory pump | `/tmp/h3_e2e_new` built from `~/projects/h3-e2e/h3_e2e.cpp` against this `build/libanhttp3.so` + `~/projects/h3-e2e/lib/libanquic.so`, run from `~/projects/h3-e2e` under `ulimit -v 2000000` | `docs/evidence/h3_e2e_new.txt` | 13 PASS, 0 FAIL, 13 total (handshake/ALPN, GET/POST, 3 streams, dynamic QPACK, 64 KiB, trailers, GOAWAY, errors, close) |

The h3-e2e run is still an in-process datagram pump (no sockets/UDP/loss/TLS
handshake outside the harness); it is not claimed as real-network evidence.

## h3spec

h3spec was **not run** this round. Local artifacts contain no runnable h3spec
executable; only old logs and a QUIC test server wrapper that aborts in
`ngtcp2_conn.c:3618` (`conn->negotiated_version`) during failure injection were
present (`docs/evidence/h3spec_note.txt`, raw paths under
`/home/zwy/mintSet/build/h3spec-run/`). No h3spec pass/fail numbers are claimed.

## Benchmark evidence

- Main 3 x 15 alternating run (18 workloads, taskset -c 0, `ulimit -v 3000000`):
  raw `docs/evidence/bench_round7.txt`, host snapshot
  `docs/evidence/bench_host_load.txt`.
- Original 10 workloads: all >= 2.33x median vs nghttp3 native (weakest
  `qpack_decode_browser` 2.33x; min ratio 2.40x).
- New workloads: `qpack_decode_never_index` 2.43x,
  `qpack_encode_never_index` 3.36x, `graceful_shutdown_drain` 2.90x pass;
  `submit_request_writev` 0.90x, `submit_response_writev` 0.63x,
  `full_request_roundtrip` 1.06x are below 2x and recorded as failures;
  `push_promise_stream` (5884.8 ns) and `datagram_send_recv` (72.2 ns) are
  anhttp3-only because nghttp3 has no public push-submit or HTTP DATAGRAM API.
- Peak RSS: nghttp3 17.8 MiB, anhttp3 native 18.2 MiB, baseline 18.1 MiB;
  RSS <= nghttp3 is **not met** (+0.4 MiB, attributed to larger benchmark
  image/new connection workloads; existing payloads unchanged).
- C ABI microbenchmark (9 pinned rounds + Callgrind Ir): raw
  `docs/evidence/bench_capi.txt`; `conn_submit_writev` median 8216.2 ns,
  min 4789.1 ns, 65784 Ir/op (shared-host load ~7.5).

## Not done / limitations

- No real UDP/TCP server, TLS, QUIC transport, loss/recovery, or HttpArena
  benchmark; H3_DATAGRAM and push work over caller-supplied byte buffers/frames.
- h3spec not runnable locally (above); no h3spec claim.
- `submit_*` benchmarks do not meet 2x and peak RSS slightly exceeds nghttp3;
  root causes are linear stream/outbound-record lookup, connection/pair setup,
  and larger code/heap footprint. They were not hidden by changing the
  original 10 workloads, payloads or iteration counts.
- Borrowed zero-copy is exposed for `writev_stream` data; event/header
  accessors remain copy-based because AnLang has no raw string data pointer
  primitive. Thread isolation (`dlmopen`) remains documented but not tested.
- The compiler/stdlib snapshot, nghttp3 reference sources and other reference
  repos were not modified.
