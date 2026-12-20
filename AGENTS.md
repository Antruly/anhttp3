# AGENTS.md

Guidance for AI agents working in this repository. Humans should read
[CONTRIBUTING.md](CONTRIBUTING.md) and
[docs/BENCHMARKS.md](docs/BENCHMARKS.md).

## What this repository is

anhttp3 is a sans-IO HTTP/3 (RFC 9114) frame/stream state machine and QPACK
(RFC 9204) encoder/decoder written in AnLang. It does not use sockets, UDP,
TLS, QUIC transport or an event loop: callers feed per-stream bytes and control
stream switches and drain events or outbound byte buffers. The codec lives in
`src/{model,util,huffman,tables,frame,qpack_common,qpack_dec,qpack_enc,http,stream,conn,api,main}.anl`;
tests, the nghttp3 differential oracle and the CLI harnesses live under
`tests/`. The AnLang compiler and standard library are external toolchain
inputs under `~/projects/http3-refs/toolchain/` (or a checkout of
Antruly/AnLangCode). Reference implementations under
`~/projects/http3-refs/`, `~/projects/AnLangCode*` and `~/projects/anlang-fm`
are read-only; never modify the compiler or references to make a test or
benchmark pass.

## Build and verify

```sh
make check
make build
./tests/run_tests.sh          # AnLang tests, nghttp3 diff, encoder diff, split
make diff-test                # needs libnghttp3.a
make split-test
make oracle                   # builds tests/diff/h3_oracle against libnghttp3.a
make build-bench              # nghttp3 (-O3, -O3 -march=native), anhttp3 native/baseline
make bench                    # four-column alternating benchmark
REPEATS=3 ROUNDS=15 ./tests/bench/run_bench.sh
```

Run test binaries with `timeout 20` and a bounded address space (the driver
scripts set `ulimit -v` and timeouts). If `libnghttp3.a` is missing, `make
oracle` and the oracle-backed diff suites skip; split tests still run. Record
skips honestly.

## Rules

- Follow [CONTRIBUTING.md](CONTRIBUTING.md): Conventional Commits, tests and
  docs in the same change, no weakening tests, no assistant/tool names in
  commits, PR descriptions or docs.
- Never claim a validation ran if it did not. Paste commands and observed
  results; say `not verified` when a check was skipped.
- Keep RFC 9114 frame/stream and RFC 9204 QPACK semantics aligned with nghttp3
  1.21.0-DEV strict behaviour. Every nghttp3 difference must be classified by
  `tests/compliance.py` and documented in `docs/COMPLIANCE.md`; add categories
  with RFC citations.
- Do not change benchmark message sets, iteration counts, or the measured
  workload to hide a performance gap. Keep `tests/bench/gen_data.py` and the
  four-column protocol; document limitations and missing AnLang primitives
  instead.
- Use only existing AnLang primitives; do not edit the compiler/stdlib snapshot.
  If an unchecked load, byte view of `std.vec`, or direct u8/u32 store into
  `bytes` is needed, list it in the performance notes.
- Keep README/README.zh-CN/COMPLIANCE/BENCHMARKS counts in sync with test
  outputs (cases, whitelist counts, benchmark numbers).
- Do not commit build outputs, caches, reference sources or local absolute
  paths outside documented Makefile defaults.
