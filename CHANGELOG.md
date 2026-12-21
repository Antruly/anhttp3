# Changelog

All notable changes to anhttp3 are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project follows
semantic versioning; while pre-1.0, releases increment the minor version.
Entries are generated from conventional commit subjects.

## [Unreleased]

### Added

- Outbound HTTP/3 lifecycle and extension surface (AnLang + C ABI): submit
  request/response/info/trailers/data, zero-copy `writev_stream` borrowing,
  write/ack offsets, block/unblock, stream user data, close and graceful
  shutdown/GOAWAY drain; lifecycle events; full local/remote SETTINGS including
  ENABLE_CONNECT_PROTOCOL/H3_DATAGRAM/custom entries and SETTINGS-gated extended
  CONNECT; push promise submission, push stream receive/send lifecycle,
  MAX_PUSH_ID and CANCEL_PUSH; ORIGIN and PRIORITY_UPDATE/PUSH validation,
  events and submission; H3_DATAGRAM frame encode/decode with Quarter Stream ID
  context and DATAGRAM events.
- C ABI shared library: `make lib` builds `build/libanhttp3.so` from
  `src/capi.anl` with public header `include/anhttp3.h` (158 exported
  `anhttp3_*` symbols): QUIC varint/frame/SETTINGS builders and parser, RFC
  7541 Huffman codec, QPACK decoder/encoder/pair handles (static/dynamic
  tables, Huffman, blocked streams/resume/cancel, encoder/decoder streams,
  encode/decode result handles and header accessors), and a sans-IO HTTP/3
  connection handle (stream feeds, queued events with header/data/kv accessors,
  control/QPACK stream drains, frame emitters and send-frame queue). Uses the
  anjson/anhttp1 caller-buffer contract (size query, `BUFFER_TOO_SMALL` +
  required length, optional trailing NUL), state-preserving retry for stateful
  emitters, `error_name`, and documented single-threaded runtime constraints.
- C ABI tests and microbenchmark: `tests/capi_smoke.py` (ctypes vectors,
  buffer/invalid-handle checks, corpus parity: 2121/2121 QPACK decoder,
  885/885 connection and 492/492 encoder cases against the AnLang CLIs),
  `tests/capi_c_smoke.c` (52 C11 checks), `tests/lifecycle_test.anl` and
  the new lifecycle/push/extension/datagram C ABI tests, plus `make bench-capi`
  (`tests/bench/bench_capi.c` + `tests/bench/run_capi_bench.py`) over
  `tests/bench/bench_data.bin` with ns/op and Callgrind Ir/op (not an
  HttpArena result); `docs/C_API.md` documents ownership/retention, semantics,
  threading, gaps and results.
- Benchmark extension: shared benchmark data appends a never-index QPACK
  block (existing 15 sections unchanged); adds `qpack_decode_never_index`,
  `qpack_encode_never_index`, `submit_request_writev`, `submit_response_writev`,
  `graceful_shutdown_drain`, `full_request_roundtrip`, `push_promise_stream`
  and `datagram_send_recv` workloads plus C ABI `conn_submit_writev`. Round 7
  results and raw logs are recorded in `docs/BENCHMARKS.md` and
  `docs/evidence/`: original 10 remain >=2.33x; never-index and shutdown pass
  >=2x; submit/response/full-roundtrip are below 2x (0.90x/0.63x/1.06x) and
  peak RSS is 18.2 vs 17.8 MiB, recorded honestly. Round 10
  (`perf/full-http3-2x`) follows with all 16 referenced workloads >=2x:
  `submit_request_writev` 3.05x, `submit_response_writev` 2.62x,
  `full_request_roundtrip` 2.46x, never-index 2.54x/4.93x, shutdown 5.38x,
  peak RSS 17.8 MiB vs nghttp3 native 17.8 MiB (18180 vs 18180 KiB median;
  baseline 18164 KiB), original 10 median 2.31x-5.63x (`data_stream` 2.31x
  median / 2.60x min in the final run, 2.43x in the preceding run); raw
  JSON/CSV in `results/bench_round10.*`.
- Loopback h3spec harness (`tests/interop/h3_udp_server.cpp`,
  `tests/interop/run_h3spec.sh`): links the anhttp3 C ABI with anquic for
  loopback UDP tests; h3spec 0.1.15 run gives 86 examples, 6 failures, 1
  pending, with all HTTP/3 and QPACK examples passing and the 6 failures are
  QUIC/TLS transport checks in anquic (`docs/evidence/h3spec_run.txt`).
- Caller-buffer decoder stream API `qpack_dec_decoder_stream_into(h, hb)` and
  unit coverage for matching `qpack_dec_decoder_stream` output and buffer
  reuse.
- Connection internal QPACK encoder API (C and AnLang): 13 new
  `anhttp3_conn_*` exports (`qpack_enc_set_huffman/set_auto_insert`,
  `qpack_enc_insert_literal`, `qpack_enc_insert_name_ref_static/dynamic`,
  `qpack_enc_duplicate`, `qpack_enc_insert_count/known_received/capacity/
  blocked_streams`, `encode_headers`, `encode_headers_flat`,
  `recv_decoder_stream`) plus AnLang `h3_conn_qpack_enc_*` and
  `h3_recv_decoder_stream` helpers. Callers can insert into and encode
  outbound headers with the connection's own encoder, drain queued encoder
  stream instructions via `anhttp3_conn_emit_qpack_enc`, and feed peer
  decoder-stream instructions (type `0x03` via `anhttp3_conn_recv_stream` or
  raw via `anhttp3_conn_recv_decoder_stream`) so Insert Count Increments and
  Section Acknowledgements update the same encoder state; invalid increments
  and unknown-stream ack/cancel remain `QPACK_DECODER_STREAM_ERROR` (514) per
  RFC 9204 section 4.4.3. `tests/capi_smoke.py` and `tests/capi_c_smoke.c`
  cover the flow and encoder parity with the standalone encoder.
- Reusable-buffer and fast-path APIs: `qpack_dec_resume_into`,
  `qpack_dec_decode_section_into`,
  `qpack_enc_encode_into`, `h3_recv_stream_fast` (semantics-preserving fast
  wrapper with fallback), `h3_event_pop_summary`, and `h3_events_drain` with
  `h3_drain_stats`; tests cover buffer reuse, encoder cache invalidation and
  fast/full receive + event-drain equivalence.
- Repository rules and documentation: `README.md` / `README.zh-CN.md`,
  `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `GOVERNANCE.md`,
  `DISCLAIMER.md`, `AGENTS.md`, `THIRD_PARTY_NOTICES.md`,
  `docs/COMPLIANCE.md`, `docs/BENCHMARKS.md`, CI and PR-title workflows.
- AnLang test binaries and drivers: `tests/run_tests.sh`, `diff_test.sh`,
  `split_test.sh`, `bench/run_bench.sh`, plus bounded timeouts and
  address-space limits for test binaries.
- Differential test harness against a C oracle linked with nghttp3
  (`tests/diff/h3_oracle.c`): 3006 generated/mutated QPACK and HTTP/3 stream
  cases with 328 classified whitelist differences and 0 unexpected; encoder
  cross-decode differential: 123 cases / 1476 checks, 0 failures;
  split-invariance: 3771 variants (2098 QPACK, 1638 connection, 35 blocked),
  0 failures.
- Four-column alternating benchmark protocol: nghttp3 `-O3`, nghttp3
  `-O3 -march=native`, anhttp3 `--cpu native`, anhttp3 `--cpu baseline`, with
  3×15 alternated rounds, pinned core, median/min, and peak RSS reporting.

### Changed

- Connection and QPACK lookups and allocation (round 10): stream and
  outbound-record lookup tables are hash-indexed with a writable worklist;
  QPACK encoder/decoder output buffers and state are compacted/reused, decoder
  flags are lazy, control frames are queued directly, pending blocked-section
  records keep only their owned bytes handle and length (no string pin), the
  decoder-stream queue vector is reused until free, duplicate dynamic-table
  name/value lookups are removed, and indexed/name-ref/base field decoders
  use single-byte prefixed-integer fast paths. C ABI microbenchmark
  `conn_submit_writev` drops from 8216.2 ns / 65784 Ir to 2035.8 ns /
  24222 Ir; `qpack_blocked_stream` rises to 2.95x.
- Benchmark harness (round 10): the 16 MiB DATA frame stays in a bytes handle
  and is freed after the timed loop instead of becoming a process-lifetime
  AnLang string; `qpack_blocked_stream` drains through
  `qpack_dec_decoder_stream_into` with one reusable bytes buffer. Workload
  payloads, iteration counts and the four-column protocol are unchanged; this
  removes the post-`data_stream` retention that caused the round 7 RSS gap
  (median 17.8 MiB vs nghttp3 native 17.8 MiB, baseline 17.7 MiB).
- Huffman decoder (round 6): the 14-bit peek loop decodes two symbols per
  iteration while `nbits >= 28` (falling back to the single-peek loop on a trie
  entry), caches the output base once per call for direct overlapping 8-byte
  stores, loads the remaining 1-3 input bytes in one tail refill, and inlines
  `huffman_decode_append` plus the QPACK string/name readers into their hot
  callers. Huffman Ir drops 9.0% (round 5 -> 6), `qpack_decode_100` Ir drops
  16.3%, and `qpack_decode_browser` drops 10.5%; wall ratios reach 2.39x /
  2.44x / 2.34x.
- QPACK dynamic table and decoder/encoder paths (round 6): entries start at
  word 34 so 64-bit entry/state fields are 8-byte aligned and use the existing
  `ptr`-based `model.mem_get_u64/mem_set_u64` helpers, eliminating
  store-forwarding stalls; single-byte static indexed and static name-reference
  field lines take a direct fast path; unchanged-capacity updates skip queuing a
  duplicate instruction; unused encoder/connection vectors are lazy. The
  encoder stream ratio rises 2.35x -> 2.66x (`qpack_blocked_stream` 2.55x).
- Connection and HTTP/3 hot paths (round 6): inline DATA events are stored in
  connection state words with aligned 64-bit pin/stream-id access (removing the
  16-byte scratch bytes handle and its allocation), DATA fast paths and event
  drain cache the connection vector base, span copies use reserve plus raw word
  copy, unused connection k/v and output vectors are allocated lazily, complete
  one-byte HEADERS frames skip the byte-at-a-time frame state machine, and
  header validation uses scalar state helpers instead of a per-message vector.
  `data_stream` Ir drops 22.2% and its wall ratio rises 2.02x -> 2.49x;
  `request_stream` reaches 4.76x and `frame_parse_stream` 3.40x.
- Benchmark (round 6, 3x15 alternating rounds, core 0, host load ~7.2-7.4):
  all 10 workloads clear >=2.0x and >=2.2x in both median and min ratios
  (weakest medians `qpack_decode_browser` 2.34x, `huffman_decode` 2.39x,
  `qpack_decode_100` 2.44x; weakest min ratio 2.33x), with peak RSS 17.7 MiB
  vs nghttp3 17.8 MiB. Callgrind Ir per op, Ir ratios against nghttp3 and
  remaining gaps are documented in `docs/BENCHMARKS.md`.
- Huffman decoder (round 5): repacked the 14-bit peek table so the consumed
  bit count occupies the top nibble (single-shift extraction, zero marks trie
  fallback, output length in bits 16..17), refills the left-aligned bit window
  with 8-byte loads in masked 6/7-byte steps, writes decoded symbols through
  one overlapping unchecked 8-byte store instead of a 4-byte accumulator flush,
  drops the redundant main-loop bit-count check, validates all-ones padding
  <=7 bits before table lookup, and derives the bit count in place after the
  payload store. `huffman_decode_append` Ir drops 34.5% and
  `qpack_decode_100` reaches 2.21x over nghttp3 (2.19x for `huffman_decode`).
- QPACK dynamic table/decoder stream (round 5): cached vector-base raw word
  access (`model.mem_get_u32/mem_set_u32/mem_get64/mem_set64` over the existing
  `vec.data_addr_u32` + `ptr.load`/`ptr.store`), register-resident eviction state
  with one writeback, cached pooled buffer handle/pooling flag, and per-field
  owned-buffer flags (bit0 name, bit1 value) that skip `str.pin`/`str.unpin` for
  owned strings and reconstruct views from their bytes buffers; decoder string
  and encoder-stream parsers add single-byte and two-byte prefixed-integer fast
  paths, unchecked byte loads, and cached state-slot access. The encoder stream
  workload reaches 2.35x over nghttp3 (`qpack_decode_browser` 2.19x).
- Huffman codec: 64-bit bit accumulators with batched output through
  `bytes.set_len` + unchecked 8-byte stores, 14-bit little-endian decode peek
  table (kind/bit-count/payload in each u32) with trie fallback, unchecked
  input/table loads after bounds checks, and no per-call scratch strings.
- QPACK encoder: bounded 256-slot replay cache for repeated static-only field
  lines (keyed on name, value and Huffman flag) when auto-insert is off and the
  dynamic table is empty; dynamic-table insert/eviction batches state writes
  with `vec.set_u32_2` and `vec.fill_u32`; decoder/encoder buffer-reuse paths.
- QPACK decoder: owned Huffman buffers pooled/freed on eviction or decoder free,
  10-word dynamic-table entries with compact state layout, lazy/released
  pending and decoder-stream queues, a 1-byte static slice fast path and
  cached multi-byte outputs, caller-provided decode/resume buffers, and
  unchecked state accessors wrapped in `model.st_*`.
- HTTP/3 connection/stream hot paths: compact 8-word event records, inline
  DATA-event scratch storage and unchecked 4-word event appends, direct
  processing of complete frame payloads without per-stream staging buffers,
  stream-buffer handle reuse/free on removal, cached DATA continuation fast
  path with `str.slice_unchecked`, gap-aware stream records, per-connection
  header buffer reuse, and single-event accessor/drain fast paths.
- Benchmark harness reuses caller buffers and fast APIs (`*_into`,
  `huffman_decode_append`, `h3_recv_stream_fast`, `h3_events_drain`,
  `qpack_dec_resume_into`), builds the DATA frame with `bytes.set_len` +
  `bytes.xor_pattern` at exact size, and inlines the drain wrapper without
  changing workloads or iteration counts; peak RSS drops from 19.1 MiB to
  17.7 MiB (nghttp3 17.8 MiB).
- Event records are stored directly in the connection vector (no nested event
  vector handle), with deferred span/kv clearing and single-event accessor fast
  paths; stream lookup uses a 32-bit id cache; DATA/unknown frame payloads use
  fast state paths and 32-bit remaining lengths for frames up to 4 GiB.
- QPACK encoder writes Huffman strings through an in-place prefix placeholder,
  removing the encoded-length pre-pass, uses generated combined code/length
  tables, static-name hashing with 32-bit word loads, and fast 1/2-byte prefix
  writes.
- QPACK decoder writes decoded fields directly into the section body buffer and
  uses a 12-bit Huffman peek table with trie fallback instead of the nibble FSA
  hot loop.
- Benchmark (3×15 rounds, core 0): Stage 1 and Stage 2 pass 10/10 workloads
  (fifth round: `qpack_decode_100` 2.21x, `qpack_encoder_stream` 2.35x,
  `huffman_decode` and `qpack_decode_browser` 2.19x, `data_stream` 2.02x),
  with peak RSS 17.7 MiB vs nghttp3 17.8 MiB; callgrind Ir deltas and remaining
  gaps are documented in `docs/BENCHMARKS.md`.

### Fixed

- Benchmark and blocked-stream string/pin retention (round 10): free the
  16 MiB DATA frame bytes handle after the timed loop, drop the redundant
  string pin from pending blocked-section records by reconstructing views from
  the owned bytes handle + stored length, and keep the decoder-stream queue
  vector until `qpack_dec_free` instead of malloc/free per decode.
- Connection QPACK decoder-stream updates: a peer decoder stream fed to
  `anhttp3_conn_recv_stream` on a type-`0x03` unidirectional stream was
  routed to the connection internal encoder, which had no insert API in the
  C ABI and therefore kept `insert_count=0` when callers used a standalone
  encoder; a valid Insert Count Increment was then rejected with 514. The
  connection now exposes its internal encoder for inserts and header
  encoding (keeping encoder and decoder-stream state on one object), and
  documents that increments are validated against that encoder's
  `insert_count - known_received` per RFC 9204 section 4.4.3.

## [0.1.0] - 2026-12-20

Initial implementation of the sans-IO HTTP/3 and QPACK codec library in AnLang.

### Added

- RFC 9114 frame layer: QUIC variable-length integers, frame headers and parser
  for DATA/HEADERS/CANCEL_PUSH/SETTINGS/PUSH_PROMISE/GOAWAY/MAX_PUSH_ID and
  unknown frame types; SETTINGS validation (duplicates, forbidden HTTP/2
  identifiers, value ranges).
- HTTP/3 stream layer: unidirectional stream types (control, push, QPACK
  encoder/decoder, ignore), bidirectional request/response message state
  machine (HEADERS→DATA→trailers→EOF), 1xx/204/304/HEAD/CONNECT rules,
  content-length consistency, GOAWAY and push-control validation, error-code
  classification and event queue.
- Complete QPACK (RFC 9204): 99-entry static table, FIFO dynamic table with
  capacity/eviction/pinning/duplicate, field-line representations (indexed,
  post-base, literal name reference, literal literal, never-indexed),
  required-insert-count and delta-base encoding/decoding, blocked-stream
  management with resume/cancel, encoder/decoder stream instructions and
  section acknowledgements.
- RFC 7541 Huffman encoder/decoder with strict EOS/padding validation.
- AnLang API facade plus test/differential CLIs (`build/anhttp3`,
  `build/anhttp3_conn`) and `tests/bench/` harnesses for nghttp3 and anhttp3.
