# Evidence log (perf/full-http3-2x optimization round)

All conclusions below come from commands run on this host on 2026-12-22 in the
`anhttp3-full-opt` worktree (branch `perf/full-http3-2x`, author Antruly). Raw
outputs are kept under `docs/evidence/` and raw benchmark JSON/CSV under
`results/`. No test result is copied from an earlier round unless explicitly
marked as historical.

## Environment / resource limits

- Host: Intel Core Ultra 5 125H, Linux 6.14.0-37-generic x86_64, 18 CPUs;
  shared development machine with load average 7.11 / 6.79 / 7.05 at the start
  of the benchmark (`docs/evidence/bench_host_load.txt`).
- Test binaries run as separate processes with `ulimit -v 2000000` and
  `timeout 60`; oracle/split/C ABI/benchmark commands use `ulimit -v 3000000`
  and bounded timeouts. No process was OOM-killed in this round.
- The compiler/stdlib snapshot, nghttp3 reference sources and other reference
  repositories were not modified.

## Functional test evidence

Raw files and observed summaries:

| Test | Command | Raw file | Observed |
| --- | --- | --- | --- |
| AnLang binaries | `make check build lib`; each under `ulimit -v 2000000` | `docs/evidence/anlang_tests.txt` | `qpack_test`, `frame_test`, `conn_test`, `ctest`, `qtest`, `lifecycle_test`: ALL OK |
| C ABI ctypes | `python3 tests/capi_smoke.py` | `docs/evidence/capi_smoke.txt` | corpus parity 2121/2121 QPACK, 885/885 connection, 492/492 encoder; connector lifecycle/push/extension/datagram ok; `ALL OK` |
| C11 smoke | `./build/capi_c_smoke` | `docs/evidence/capi_c_smoke.txt` | `52 checks PASS` |
| nghttp3 diff | `python3 tests/diff_test.py` | `docs/evidence/diff_test.txt` | 3006 cases, 328 differences (317 fatal-error reuse, 8 incomplete SETTINGS timing, 3 push-control oracle config), 0 unexpected |
| encoder diff | `python3 tests/encoder_diff_test.py` | `docs/evidence/encoder_diff_test.txt` | 123 cases, 1476 cross-decode checks, 0 failures |
| split/fuzz | `python3 tests/split_test.py` | `docs/evidence/split_test.txt` | 3771 variants (2098 qpack, 1638 conn, 35 blocked), 0 failures |
| QUIC/TLS memory pump | h3-e2e `h3_e2e.cpp` rebuilt against this `build/libanhttp3.so` + h3-e2e `libanquic.so`, run under `ulimit -v 2000000` | `docs/evidence/h3_e2e_new.txt` | 13 PASS, 0 FAIL, 13 total (handshake/ALPN, GET/POST, 3 streams, dynamic QPACK, 64 KiB, trailers, GOAWAY, errors, close) |
| h3spec loopback | `tests/interop/run_h3spec.sh` with h3spec 0.1.15 against `tests/interop/h3_udp_server.cpp` (anhttp3 C ABI + anquic, loopback UDP) | `docs/evidence/h3spec_run.txt` | 86 examples, 6 failures, 1 pending; all HTTP/3 and QPACK examples pass, 6 failures are QUIC/TLS transport checks in the anquic layer |

The h3-e2e run is an in-process datagram pump (no sockets/UDP/loss/TLS
handshake outside the harness); it is not claimed as real-network evidence.
The h3spec run uses loopback UDP with a third-party h3spec client through the
test server wrapper; anhttp3 itself remains sans-IO and links no sockets, TLS
or QUIC transport.

## h3spec

h3spec 0.1.15 (linux-x86_64 release binary, sha256
`c3c5f497153f4ba81f82023791ba7f9a4bc46d4141211e614196f141c5996830`) was run
with `ANQUIC_DIR=h3-e2e H3SPEC_BIN=h3spec H3SPEC_TIMEOUT_MS=1000
bash tests/interop/run_h3spec.sh`. Result: **86 examples, 6 failures, 1
pending** (pending is the informational 0-RTT not-selected note). Every
HTTP/3 and QPACK example passed. The six failures are transport-layer checks in
anquic, not HTTP/3/QPACK:

1. QUIC server MUST send PROTOCOL_VIOLATION on no frames [Transport 12.4]
2. QUIC server MUST send PROTOCOL_VIOLATION if reserved bits in Handshake are
   non-zero [Transport 17.2]
3. QUIC server MUST send PROTOCOL_VIOLATION if reserved bits in Short are
   non-zero [Transport 17.3.1]
4. QUIC server MUST send STREAM_STATE_ERROR if STOP_SENDING is received for a
   non-existing stream [Transport 19.5]
5. QUIC/TLS server MUST send missing_extension TLS alert if the
   quic_transport_parameters extension is not included [TLS 8.2]
6. QUIC/TLS server MUST send missing_extension TLS alert if only the draft
   quic_transport_parameters extension (0xffa5) is included [TLS 8.2]

Raw log: `docs/evidence/h3spec_run.txt`. This is loopback UDP evidence, not an
independent external network interoperability claim.

## Benchmark evidence

- Main 3 x 15 alternating run (18 workloads, taskset -c 0, `ulimit -v 3000000`,
  host load 7.11): raw `docs/evidence/bench_round10.txt`, host snapshot
  `docs/evidence/bench_host_load.txt`, JSON/CSV `results/bench_round10.*`.
- Original 10 workloads: all >=2x median (2.31x-5.63x). Nine of ten meet the
  earlier >=2.33x median bar; `data_stream` measured 2.31x median (min ratio
  2.60x) in this run and 2.43x in the preceding identical-workload run, a
  shared-host variance on ~5 us per run.
- New workloads: `qpack_decode_never_index` 2.54x,
  `qpack_encode_never_index` 4.93x, `submit_request_writev` 3.05x,
  `submit_response_writev` 2.62x, `graceful_shutdown_drain` 5.38x,
  `full_request_roundtrip` 2.46x; all pass >=2x. `push_promise_stream`
  (2518.2 ns) and `datagram_send_recv` (17.1 ns) are anhttp3-only because
  nghttp3 has no public push-submit or HTTP DATAGRAM API.
- Peak RSS median: nghttp3 native 17.8 MiB (18180 KiB), nghttp3 -O3 17.8 MiB
  (18188 KiB), anhttp3 native 17.8 MiB (18180 KiB), anhttp3 baseline 17.7 MiB
  (18164 KiB); RSS <= nghttp3 native is met at the median. Massif peak live
  heap at `data_stream`: anhttp3 16,824,263 B vs nghttp3 16,820,364 B.
- C ABI microbenchmark (9 pinned rounds + Callgrind Ir): raw
  `docs/evidence/bench_capi.txt`; `conn_submit_writev` median 2035.8 ns, min
  2010.2 ns, 24222 Ir/op (previous round: 8216.2 ns, 65784 Ir/op).

## Not done / limitations

- No independent external-network HTTP/3 interoperability run, loss/recovery
  or HttpArena benchmark; H3_DATAGRAM and push work over caller-supplied byte
  buffers/frames. The h3spec loopback UDP run uses anquic + anhttp3 through the
  test server harness; its six failures are in anquic's QUIC/TLS transport
  layer and were not modified (reference/other repositories untouched).
- Event/header accessors remain copy-based because AnLang has no raw string
  data pointer primitive (writev_stream data is borrowed zero-copy). Thread
  isolation (`dlmopen`) remains documented but not tested.
- `data_stream` median ratio in the final run is 2.31x (2.43x in the preceding
  run); the earlier >=2.33x median bar is met by the other nine original
  workloads but missed by 0.02x on this workload in this run, recorded
  honestly rather than by changing the workload or iteration count.
- AnLang immutable string lifetime covers the whole process; the round 10
  benchmark and new `qpack_dec_decoder_stream_into` avoid retaining the 16 MiB
  frame and per-blocked-stream decoder output strings, but the C ABI
  string-returning paths still inherit the runtime's string-lifetime limit.
