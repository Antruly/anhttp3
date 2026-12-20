# Changelog

All notable changes to anhttp3 are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project follows
semantic versioning; while pre-1.0, releases increment the minor version.
Entries are generated from conventional commit subjects.

## [Unreleased]

### Added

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
  (fourth round: `qpack_decode_100` 1.77x, `qpack_encoder_stream` 1.88x,
  `data_stream` 2.02x), with peak RSS 17.7 MiB vs nghttp3 17.8 MiB; callgrind Ir
  deltas and remaining gaps are documented in `docs/BENCHMARKS.md`.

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
