# Changelog

All notable changes to anhttp3 are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project follows
semantic versioning; while pre-1.0, releases increment the minor version.
Entries are generated from conventional commit subjects.

## [Unreleased]

### Added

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
- Benchmark baseline (3×15 rounds, core 0): Stage 1 passes 8/10 workloads and
  Stage 2 passes 4/10; `qpack_encode_browser` and `data_stream` remain below
  1.20× and their remaining gaps are documented in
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
