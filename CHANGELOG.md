# Changelog

All notable changes to anhttp3 are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project follows
semantic versioning; while pre-1.0, releases increment the minor version.
Entries are generated from conventional commit subjects.

## [Unreleased]

### Added

- Reusable-buffer and fast-path APIs: `qpack_dec_decode_section_into`,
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

- Huffman codec: 64-bit bit accumulators with batched `bytes.store_u64_le`
  output, redesigned 12-bit decode table (kind/bit-count in high bits),
  zero-padding from the generated table tail, and safer short-input handling.
- QPACK encoder: bounded 256-slot replay cache for repeated static-only field
  lines (keyed on name, value and Huffman flag) when auto-insert is off and the
  dynamic table is empty; dynamic-table insert/eviction batches state writes
  with `vec.set_u32_2` and `vec.fill_u32`; decoder/encoder buffer-reuse paths.
- QPACK decoder: reusable scratch buffer for Huffman strings in encoder-stream
  parsing (`dec_huff_owned`) and caller-provided decode body buffer.
- HTTP/3 connection/stream hot paths: inline same-buffer fast path for complete
  one-byte-varint DATA/unknown frames, cached DATA continuation wrapper,
  gap-aware stream record removal that avoids copying pending events, per-
  connection header decode buffer reuse, `vec.append_u32_6`/`vec.fill_u32`
  event and record writes, and batched event draining.
- Benchmark harness reuses caller buffers and fast APIs (`*_into`,
  `huffman_decode_append`, `h3_recv_stream_fast`, `h3_events_drain`) without
  changing workloads or iteration counts; peak RSS drops from 37.1 MiB to
  19.1 MiB.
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
- Benchmark (3×15 rounds, core 0): Stage 1 passes 10/10 workloads, Stage 2
  passes 10/10 (up from 8/10 and 4/10), with peak RSS 19.1 MiB vs nghttp3
  17.8 MiB; callgrind Ir deltas and remaining gaps are documented in
  `docs/BENCHMARKS.md`.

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
