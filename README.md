<div align="center">

# anhttp3

### A sans-IO HTTP/3 frame/stream and QPACK codec written in AnLang.

**RFC 9114 framing and stream state machine, RFC 9204 QPACK encoder/decoder and RFC 7541 Huffman coding — no sockets, no I/O, no event loop.**

[![MIT license](https://img.shields.io/badge/license-MIT-f4c430?style=flat-square)](LICENSE)
[![CI](https://github.com/Antruly/anhttp3/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Antruly/anhttp3/actions/workflows/ci.yml)
[![AnLang](https://img.shields.io/badge/AnLang-1-22d3ee?style=flat-square)](https://github.com/Antruly/AnLang)
[![Status](https://img.shields.io/badge/status-pre--1.0%20%C2%B7%20in%20development-orange?style=flat-square)](#status)

**English** · [简体中文](README.zh-CN.md)

[Overview](#overview) · [Quick start](#quick-start) · [API](#api) · [Compliance](#compliance) · [Benchmarks](#benchmarks) · [Documentation](#documentation)

</div>

> [!NOTE]
> anhttp3 is a codec library, not a QUIC transport, TLS stack, server, or event
> loop. Callers feed per-stream bytes and control-stream data and receive
> events, decoded header spans, or outbound frame bytes. It uses only AnLang and
> the standard toolchain/core primitives.

## Overview

anhttp3 implements the HTTP/3 and QPACK wire layers in a small, dependency-free
AnLang codebase:

- **HTTP/3 frames and streams (RFC 9114).** QUIC variable-length integers;
  DATA, HEADERS, CANCEL_PUSH, SETTINGS, PUSH_PROMISE, GOAWAY, MAX_PUSH_ID frames
  and unknown/GREASE handling; unidirectional stream types (control, push, QPACK
  encoder, QPACK decoder, ignore); request/response message state machine;
  1xx/204/304/HEAD/CONNECT and content-length rules; SETTINGS, GOAWAY and
  push-control validation with HTTP/3 error-code classification. Outbound
  submit request/response/info/trailers/data, writev borrowing, write/ack
  offsets, stream lifecycle, graceful shutdown/drain, push promise/stream/cancel,
  ORIGIN/PRIORITY_UPDATE control frames, H3_DATAGRAM frames (RFC 9297) and
  SETTINGS-gated extended CONNECT are implemented.
- **Complete QPACK (RFC 9204).** 99-entry static table; FIFO dynamic table with
  capacity/eviction/pinning and Duplicate; all field-line representations;
  Required Insert Count / Delta Base arithmetic; blocked-stream state machine
  with resume/cancel; encoder- and decoder-stream instructions, section
  acknowledgements and insert-count increments.
- **Huffman coding (RFC 7541 Appendix B).** Strict EOS and padding validation;
  generated combined code/length tables; 14-bit little-endian peek decoder with trie fallback;
  in-place prefix encoding without a length pre-pass.
- **Sans-IO and zero-copy oriented.** Header name/value spans are 4 × `u32`
  offsets/lengths in a caller-reusable `std.vec`; DATA and header event payloads
  are pinned `str.slice` views; outbound frames are returned as byte strings.
- **nghttp3-aligned compliance.** Cross-checked in memory against nghttp3
  1.21.0-DEV with a C oracle over 3006 generated/mutated cases, an encoder
  cross-decode suite (123 cases / 1476 checks) and a split-invariance suite
  (3771 variants). The few documented whitelist categories live in
  [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md) and `tests/compliance.py`.
- **Benchmarked against nghttp3.** Four alternating benchmark columns (nghttp3
  `-O3` and `-O3 -march=native`, anhttp3 `--cpu native` and `--cpu baseline`)
  over the original 10 workloads plus new outbound/shutdown/never-index/push/
  datagram workloads; see [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) for both
  passing and unmet ratios.

## Quick start

Requirements: the AnLang toolchain (`anlangc` + standard library), `clang`,
GNU Make and Python 3 for the test harnesses. The Makefile defaults to the
workspace snapshot and can be overridden:

```sh
make check                 # static check of sources and tests
make build                 # build/anhttp3, build/anhttp3_conn and test binaries
./tests/run_tests.sh       # AnLang tests, nghttp3 diff, encoder diff, split
make diff-test             # nghttp3 oracle differential only
make split-test            # split-invariance tests only
make lib                   # build/libanhttp3.so (C ABI shared library)
make capi-test             # C ABI ctypes + C11 smoke tests
make build-bench           # nghttp3 (-O3, native), anhttp3 (native, baseline)
make bench                 # alternating benchmark (3 x 15 rounds by default)
make bench-capi            # C ABI microbenchmark (not HttpArena)
```

Toolchain overrides:

```make
ANLANGC ?= /home/zwy/projects/http3-refs/toolchain/anlangc
ANLANG_STD ?= /home/zwy/projects/http3-refs/toolchain/std
CC ?= clang
CPU ?= native
NGHTTP3_DIR ?= /home/zwy/projects/http3-refs/nghttp3
```

The differential oracle links a separately built `libnghttp3.a`; if it is
missing, `make oracle` and the oracle-backed diff suites skip, while the AnLang
tests and split-invariance suite still run. `valk` is present only as sources
(no compiler/build system in the snapshot), so it is used as a design reference
and no valk benchmark binary is built.

The verdict CLI (`build/anhttp3`) reads line-oriented commands on stdin. For
example:

```sh
printf 'huff_dec f1e3c2e5f23a6ba0ab90f4ff\n' | build/anhttp3
# OK 7777772e6578616d706c652e636f6d
```

## API

Sources live in [`src/`](src):

| Module | Responsibility |
| --- | --- |
| `model.anl` | Result structs (`qpack_result`, `encode_result`, `h3_recv_result`, `h3_frame`, ...), error codes, constants, small helpers |
| `util.anl` | Hex encode/decode helpers |
| `huffman.anl` | RFC 7541 Huffman encode/decode/append |
| `tables.anl` | Generated static table, hash slots, Huffman tables |
| `frame.anl` | QUIC varints, HTTP/3 frame parsing and SETTINGS validation |
| `qpack_common.anl` | Static/dynamic table helpers, prefixed integers, byte queue |
| `qpack_dec.anl` | QPACK decoder, encoder-stream parser, blocked streams |
| `qpack_enc.anl` | QPACK encoder, encoder-stream instructions, decoder-stream parsing |
| `http.anl` | HTTP/3 header/trailer field validation |
| `stream.anl` | Per-stream message state and buffering |
| `conn.anl` | Connection state machine, event queue, emitters |
| `api.anl` | Small convenience facade (`h3_conn_open`, pair helpers) |
| `main.anl` | Line-oriented test/verdict CLI |
| `capi.anl` | C ABI shared-library entry points (158 `anhttp3_*` exports) |

### HTTP/3 connection

```anl
(import "model.anl" (only role_server rx_ok ev_headers ev_data))
(import "conn.anl"
  (only h3_conn_new h3_conn_free h3_recv_stream_full h3_recv_stream
        h3_send_headers h3_send_data
        h3_event_count h3_event_type h3_event_pop
        h3_event_data h3_event_hdr_count h3_event_hdr_name h3_event_hdr_value))

(let c (call h3_conn_new (call role_server) (const u64 4096) (const u64 100)
          (const u64 18446744073709551615)))
(let r (call h3_recv_stream_full c (const u64 0) frame_bytes (const u64 0)
          (str.len frame_bytes) (const bool false)))
;; r.status is rx_ok / rx_conn_error / rx_stream_error; r.err is the HTTP/3 error code
(let n (call h3_event_count c))
(while (gt n (const u64 0))
  (do
    (let t (call h3_event_type c (const u64 0)))
    ;; t: 1=headers, 2=data, 3=settings, 4=goaway, ...
    (if (eq t (call ev_data))
      (do (println (str.len (call h3_event_data c (const u64 0)))))
      (do))
    (call h3_event_pop c)
    (set n (sub n (const u64 1)))))
(call h3_conn_free c)
```

`h3_recv_stream_full(c, stream_id, data, off, len, fin)` creates stream state
on first sight, parses the unidirectional stream type or frames, and queues
events. `h3_emit_settings`, `h3_emit_headers`, `h3_emit_data`,
`h3_emit_goaway`, `h3_emit_max_push_id`, `h3_emit_cancel_push`,
`h3_emit_qpack_enc`, `h3_emit_qpack_dec` and `h3_send_frame` build outbound
bytes; `h3_emit` drains the generic frame buffer. `h3_event_*` accessors expose
headers as spans over `h3_event_data`, DATA slices, SETTINGS key/values, and
control-frame ids; `h3_event_pop` releases pinned views. `h3_recv_stream_fast`
is a semantics-preserving wrapper with an inlined fast path for cached
bidirectional DATA continuation chunks (falling back to
`h3_recv_stream_full`); `h3_event_pop_summary` pops one event and returns its
type plus header-count/data-length summary, and `h3_events_drain` drains all
queued events into aggregate counts while unpinning payloads.

### QPACK decoder and encoder

```anl
(import "qpack_dec.anl"
  (only qpack_dec_new qpack_dec_free qpack_dec_recv_encoder_stream
        qpack_dec_decode_section qpack_dec_resume qpack_dec_decoder_stream))
(import "qpack_enc.anl"
  (only qpack_enc_new qpack_enc_free qpack_enc_encode
        qpack_enc_encoder_stream qpack_enc_recv_decoder_stream
        qpack_enc_set_huffman qpack_enc_set_auto_insert))

(let dec (call qpack_dec_new (const u64 4096) (const u64 100)))
(call qpack_dec_recv_encoder_stream dec enc_bytes (const u64 0) (str.len enc_bytes))
(let spans (vec.new_u32 (const u64 64)))  ; 4 u32 per field: name off/len, value off/len
(let dres (call qpack_dec_decode_section dec (const u64 0) block spans))
;; dres.status: qp_ok / qp_blocked / qp_err; dres.body holds concatenated bytes
;; dres.hdr_count fields; dres.err is QPACK_DECOMPRESSION_FAILED on error
(let acks (call qpack_dec_decoder_stream dec))
(call qpack_dec_free dec)

(let enc (call qpack_enc_new (const u64 4096) (const u64 100)))
(call qpack_enc_set_huffman enc (const bool true))
(let eres (call qpack_enc_encode enc (const u64 0) body spans))
;; eres.ok / eres.data; drain encoder stream with qpack_enc_encoder_stream
(let encstream (call qpack_enc_encoder_stream enc))
(call qpack_enc_free enc)
```

The decoder supports blocked sections: `qp_blocked` stores the section against
`max_blocked`; feeding encoder-stream inserts and calling `qpack_dec_resume`
(or `qpack_dec_resume_into(..., hb)` with a caller bytes buffer) yields the
decoded fields once the Required Insert Count is available. The encoder supports
explicit insert/duplicate/name-reference APIs and optional automatic insertion
(`qpack_enc_set_auto_insert`). Caller-buffer variants
`qpack_dec_decode_section_into(..., hb)`, `qpack_dec_resume_into(..., hb)` and
`qpack_enc_encode_into(..., out_hb)` reuse a bytes handle across calls and
return the result body/data as a view valid until that handle is modified. When automatic insertion is off and the
dynamic table is empty, the encoder replays repeated fields from a bounded
256-slot cache keyed on `(name, value, huffman flag)`.

### Huffman and frame helpers

- `huffman_encode(s, off, len) -> string`,
  `huffman_decode(s, off, len) -> buf_result{ok, data}`,
  plus streaming `huffman_encode_append(hb, ...)` and
  `huffman_decode_append(hb, ...)` (append into a reusable bytes buffer; the
  encoder accepts the exact encoded length, or computes it).
- `varint_get(s, off, limit) -> u64_result{status, err, value, pos}`,
  `varint_put(hb, v) -> bool`, `frame_parse(s, off, len) -> h3_frame`,
  `settings_validate(s, off, len, role) -> error code`.

### C ABI shared library

`make lib` builds `build/libanhttp3.so` from `src/capi.anl` with the public
header [`include/anhttp3.h`](../include/anhttp3.h) (C11, `extern "C"` guards,
Linux ELF x86-64 LP64; `ldd` depends only on libc). It exposes 158 symbols
with the `anhttp3_` prefix covering varints, frame parse/build, SETTINGS
validation, Huffman encode/decode, QPACK decoder/encoder handles (static/dynamic
tables, Huffman, blocked streams/resume/cancel, encoder/decoder streams,
never-index flags), and a sans-IO HTTP/3 connection handle (feed stream bytes,
drain events, emit/send frames and control/QPACK streams, insert/encode outbound
headers, submit request/response/info/trailers/data, writev borrowing and
offsets, stream lifecycle/user data, shutdown/drain, push, ORIGIN/PRIORITY_UPDATE
and H3_DATAGRAM).
Caller-buffer APIs use size query / `ANHTTP3_ERR_BUFFER_TOO_SMALL` + required
length / optional trailing NUL; stateful stream and connection emitters do not
advance state on retry. Handles are single-threaded; the AnLang runtime uses
process-global allocation without a lock (synchronize externally or isolate per
thread). `make capi-test` runs ctypes vectors plus corpus parity against the
AnLang CLIs (2121 QPACK decoder, 885 connection, 492 encoder cases) and a
52-check C11 smoke test; new lifecycle/push/extension/datagram flows are also
covered by `tests/lifecycle_test.anl` and `tests/capi_smoke.py`.
See [`docs/C_API.md`](docs/C_API.md) for ownership, buffer semantics, event and
error APIs, threading, and the C ABI microbenchmark.

## Compliance

Functional semantics are aligned with **nghttp3 1.21.0-DEV** and RFC 9114 /
RFC 9204 strict rules. Latest local results:

- AnLang tests: `qpack_test`, `frame_test`, `conn_test`, `ctest`, `qtest`,
  `lifecycle_test` — all pass; RFC 9204 Appendix B.1–B.5 byte-exact examples
  included.
- Differential vs nghttp3 oracle: **3006 cases** (2121 QPACK + 885 connection),
  **328 differences** all in documented whitelist categories (317 fatal-error
  code reuse, 8 incomplete-SETTINGS validation timing, 3 push-control oracle
  capability gaps), **0 unexpected**.
- Encoder cross-decode: **123 cases / 1476 checks, 0 failures**.
- Split-invariance: **3771 variants** (2098 QPACK, 1638 connection, 35 blocked),
  **0 failures**.
- Fuzz/malformed inputs are part of the generated corpus (bad Huffman, EOS,
  padding, bad RIC/Base, out-of-range static/dynamic indexes, capacity
  violations, duplicate SETTINGS, truncated frames).

See [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md) for the whitelist rationale, RFC
citations and coverage details.

## Benchmarks

Four-column alternating benchmark (`ROUNDS=15`, `REPEATS=3`, `taskset -c 0`,
run with `ulimit -v 3000000`), median ns per operation (min in parentheses in
the full report). Ratio is `nghttp3 -O3 -march=native / anhttp3 --cpu native`;
>1 means anhttp3 is faster. Round 10 was measured on a shared host with load
average 7.11.

| Workload | nghttp3 native | anhttp3 native | Ratio | Verdict |
| --- | ---: | ---: | ---: | --- |
| qpack_decode_browser | 2394.7 ns | 993.2 ns | 2.41× | pass ≥2× |
| qpack_decode_100 | 27350.6 ns | 11343.7 ns | 2.41× | pass ≥2× |
| qpack_encode_browser | 1280.6 ns | 406.8 ns | 3.15× | pass ≥2× |
| qpack_encode_100 | 16895.1 ns | 3320.7 ns | 5.09× | pass ≥2× |
| huffman_decode | 21767.3 ns | 9076.1 ns | 2.40× | pass ≥2× |
| qpack_blocked_stream | 940.4 ns | 319.3 ns | 2.95× | pass ≥2× |
| qpack_encoder_stream | 10793.3 ns | 4002.5 ns | 2.70× | pass ≥2× |
| frame_parse_stream | 12683.3 ns | 3612.7 ns | 3.51× | pass ≥2× |
| request_stream | 1142.2 ns | 203.0 ns | 5.63× | pass ≥2× |
| data_stream | 11372.0 ns | 4930.5 ns | 2.31× | pass ≥2× |
| qpack_decode_never_index | 28382.7 ns | 11168.0 ns | 2.54× | pass ≥2× |
| qpack_encode_never_index | 16881.7 ns | 3424.8 ns | 4.93× | pass ≥2× |
| submit_request_writev | 3651.3 ns | 1197.0 ns | 3.05× | pass ≥2× |
| submit_response_writev | 1284.3 ns | 490.0 ns | 2.62× | pass ≥2× |
| graceful_shutdown_drain | 1672.8 ns | 310.9 ns | 5.38× | pass ≥2× |
| full_request_roundtrip | 13181.6 ns | 5359.7 ns | 2.46× | pass ≥2× |
| push_promise_stream | N/A | 2518.2 ns | N/A | nghttp3 has no push submit API |
| datagram_send_recv | N/A | 17.1 ns | N/A | nghttp3 has no DATAGRAM frame API |

All 16 workloads with an nghttp3 counterpart clear ≥2× median (and min).
The original 10 measure 2.31×-5.63×: 9 of 10 meet the earlier ≥2.33× median
bar; `data_stream` measured 2.31× median / 2.60× min in the final run and
2.43× in the preceding identical-workload run (shared-host variance on ~5 us
per run). Peak RSS median: nghttp3 native 17.8 MiB (18180 KiB), anhttp3
native 17.8 MiB (18180 KiB), anhttp3 baseline 17.7 MiB (18164 KiB) — RSS ≤
nghttp3 is met at the median. `valk` could not be built from the source-only
snapshot, so no valk numbers are claimed. Full tables (including nghttp3 `-O3`
and anhttp3 `--cpu baseline`, min values, invocation counts, payload
descriptions, callgrind Ir and remaining-gap analysis) are in
[`docs/BENCHMARKS.md`](docs/BENCHMARKS.md); raw logs are under `docs/evidence/`
and `results/`. h3spec 0.1.15 was run over the loopback UDP harness
(`tests/interop/run_h3spec.sh`, anhttp3 C ABI + anquic): 86 examples, 6
failures, 1 pending; all HTTP/3 and QPACK examples pass and the six failures
are QUIC/TLS transport checks in anquic (`docs/evidence/h3spec_run.txt`).
The in-process QUIC/TLS memory pump h3-e2e passes 13/13 with this library
(`docs/evidence/h3_e2e_new.txt`).

## Status

anhttp3 is pre-1.0 and under active development. It targets Linux x86_64 with
the AnLang toolchain snapshot described above. The codec is sans-IO and has no
runtime dependencies beyond the AnLang runtime/libc.

## Documentation

- [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md) — RFC vectors, nghttp3 differential
  protocol, whitelist categories, reference design notes.
- [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) — environment, workloads,
  measurement protocol, full results, RSS and bottleneck notes.
- [`docs/C_API.md`](docs/C_API.md) — C ABI shared library: exports, handles,
- [`docs/EVIDENCE.md`](docs/EVIDENCE.md) — raw test/benchmark evidence, h3-e2e run and h3spec loopback run.
  ownership/retention, buffer and event semantics, threading, tests and
  microbenchmark.
- [`CONTRIBUTING.md`](CONTRIBUTING.md), [`GOVERNANCE.md`](GOVERNANCE.md),
  [`AGENTS.md`](AGENTS.md), [`SECURITY.md`](SECURITY.md),
  [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md),
  [`DISCLAIMER.md`](DISCLAIMER.md), [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md),
  [`CHANGELOG.md`](CHANGELOG.md).

## License

[MIT](LICENSE) © 2026 zhuweiye.
