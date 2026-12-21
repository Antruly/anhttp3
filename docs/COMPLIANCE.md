# Compliance and nghttp3 differential testing

anhttp3 implements the HTTP/3 frame/stream layer (RFC 9114) and the QPACK
header-compression format (RFC 9204, with RFC 7541 Huffman coding) as a
sans-IO codec in AnLang. Its functional semantics are aligned with
**nghttp3 1.21.0-DEV** and cross-checked against a small C oracle linked
against a separately built `libnghttp3.a`.

This document records:

1. the RFC vectors and protocol rules covered by the AnLang tests;
2. how the nghttp3 oracle is built and run;
3. current differential, split-invariance and fuzz results;
4. every documented whitelist category in `tests/compliance.py`, with RFC
   citations, observed counts and rationale;
5. reference-implementation design notes.

The whitelist itself is the machine-readable source of truth in
[`tests/compliance.py`](../tests/compliance.py); this document is the human
explanation. A difference that is not classified by one of these categories
fails `tests/diff_test.py`.

## RFC and protocol coverage

- **RFC 9204 Appendix B examples**
  ([`tests/qpack_test.anl`](../tests/qpack_test.anl)): byte-exact checks for the
  published Appendix B examples:
  - B.1 literal field line with static name reference (`:path` / `/index.html`);
  - B.2 dynamic table insertions and `:authority` / `:path` indexing;
  - B.3 speculative insert with literal name (`custom-key` / `custom-value`);
  - B.4 blocked stream, stream cancellation and duplicate instruction;
  - B.5 dynamic table insertion with eviction.
  RFC 9204 defines Appendix B.1–B.5 (there is no B.6 section); the Huffman
  codec additionally round-trips all 256 byte values and rejects an all-ones
  EOS-prefix byte.
- **RFC 9114 frame and stream rules**
  ([`tests/frame_test.anl`](../tests/frame_test.anl),
  [`tests/conn_test.anl`](../tests/conn_test.anl)): QUIC variable-length
  integers (all four widths, incomplete input), frame headers, SETTINGS
  validation (duplicates, forbidden HTTP/2 identifiers 0x2–0x5,
  ENABLE_CONNECT_PROTOCOL range, truncated entries), mandatory first SETTINGS on
  the control stream, unidirectional stream type handling (control, push,
  QPACK encoder, QPACK decoder, ignore), request/response message order
  (HEADERS → DATA → trailers → EOF), 1xx/204/304/HEAD and CONNECT rules,
  content-length consistency, GOAWAY monotonicity, MAX_PUSH_ID, CANCEL_PUSH,
  PUSH_PROMISE, unknown frame types, connection-versus-stream error codes, and
  blocked-stream out-of-order resumption.
- **Outbound, push, extension control frames and datagrams**
  ([`tests/lifecycle_test.anl`](../tests/lifecycle_test.anl),
  [`tests/capi_smoke.py`](../tests/capi_smoke.py)): client/server request,
  response, 1xx and trailer submission; writev borrowing, write/ack offsets,
  block/unblock, stream user data and close; shutdown notice/final GOAWAY and
  drain; push promise/stream lifecycle, MAX_PUSH_ID and CANCEL_PUSH; ORIGIN
  validation/event/emit; PRIORITY_UPDATE/PRIORITY_UPDATE_PUSH_ID parsing with
  RFC 9218 field validation and event/emit; H3_DATAGRAM SETTINGS negotiation,
  RFC 9297 DATAGRAM frame encode/decode with Quarter Stream ID context and
  event delivery; extended CONNECT `:protocol` token validation gated by local
  (server receive) and remote (client submit) `ENABLE_CONNECT_PROTOCOL`;
  unknown/GREASE frames ignored while forbidden HTTP/2 frame types and
  misplaced known frames are rejected. Push streams are now accepted on
  client-received server unidirectional streams; the nghttp3 differential
  corpus still differs only in the three documented oracle-push cases below
  (nghttp3 push is not configured in the oracle).
- **Huffman codec** ([`src/huffman.anl`](../src/huffman.anl)): a generated
  14-bit little-endian peek table with binary-trie fallback for long codes,
  strict EOS and padding validation, and batched bit-packing output. The
  encoder uses packed code/length entries and in-place prefix fixing.
- **Reference vectors and differential corpus**
  ([`tests/corpus.py`](../tests/corpus.py)): deterministic generated and mutated
  QPACK decoder/encoder-stream/decoder-stream cases, HTTP/3 stream/frame cases
  and fuzz cases modelled after the nghttp3 QPACK/connection/HTTP tests, plus
  the valk `tests/src/http3.valk` varint / QPACK prefix / static-Huffman vector
  behaviour.

## Building and running the nghttp3 oracle

The oracle is [`tests/diff/h3_oracle.c`](../tests/diff/h3_oracle.c). It consumes
the same line-oriented command scripts as `build/anhttp3` and
`build/anhttp3_conn`, and drives the nghttp3 public APIs
(`nghttp3_qpack_*`, `nghttp3_conn_*`) in memory with no sockets. It also calls
the internal Huffman decoder symbols from the nghttp3 static library for the
direct Huffman workload in `tests/bench`.

```sh
# NGHTTP3_DIR must contain lib/includes and a built build-ng/lib/libnghttp3.a
# (and build-ng/lib/includes/nghttp3/version.h for generated headers)
make oracle NGHTTP3_DIR=/path/to/nghttp3
make diff-test
```

If `libnghttp3.a` is absent, `make oracle` prints a skip and
`tests/run_tests.sh` skips the oracle-backed differential suites while still
running the AnLang tests and split-invariance suite.

The Makefile keeps nghttp3 outside this repository; only the oracle source is
checked in.

## Latest local results

Commands and observed summary (Linux x86_64, clang 18.1.3, anlangc 0.1.0):

```text
$ make check build oracle
$ ./tests/run_tests.sh
== qpack_test          ALL OK
== frame_test          frame_test: ALL OK
== conn_test           conn_test: ALL OK
== ctest               CONN OK
== qtest               ALL OK
== lifecycle_test      lifecycle_test: ALL OK
== diff_test
qpack: 2121 cases, 317 differences (317 classified, 0 unexpected)
conn: 885 cases, 11 differences (11 classified, 0 unexpected)
diff_test: 3006 cases, 328 differences, 0 unexpected
== encoder_diff_test
encoder_diff_test: 123 cases, 1476 cross-decode checks, 0 failures
== split_test
split_test: 3771 split variants (2098 qpack, 1638 conn, 35 blocked), 0 failures
```

Raw logs for this round: `docs/evidence/anlang_tests.txt`,
`docs/evidence/diff_test.txt`, `docs/evidence/encoder_diff_test.txt`,
`docs/evidence/split_test.txt`, `docs/evidence/capi_smoke.txt`,
`docs/evidence/capi_c_smoke.txt`. Tests were run as separate processes under
`ulimit -v 2000000` (binaries) / `ulimit -v 3000000` (oracle/split/C ABI);
no test process was OOM-killed in this round. The C ABI smoke suite includes
the new lifecycle/push/extension/datagram coverage and the C11 smoke is
52 checks; `run_tests.sh` supports `ANH3_ONLY=diff_test,...` for split runs.

**h3spec:** run as loopback UDP evidence with h3spec 0.1.15 (linux-x86_64
release binary, sha256
`c3c5f497153f4ba81f82023791ba7f9a4bc46d4141211e614196f141c5996830`) via
`tests/interop/run_h3spec.sh`: `tests/interop/h3_udp_server.cpp` links the
anhttp3 C ABI with anquic (QUIC v1/TLS 1.3 sans-IO) and runs a loopback UDP
server; anhttp3 itself still links no sockets, TLS or QUIC transport. Result:
**86 examples, 6 failures, 1 pending** (pending is the 0-RTT not-selected
note). All HTTP/3 and QPACK examples pass; the six failures are QUIC/TLS
transport checks in the anquic layer (PROTOCOL_VIOLATION on no frames
[Transport 12.4], reserved bits in Handshake/Short [17.2/17.3.1],
STREAM_STATE_ERROR on STOP_SENDING for a non-existing stream [19.5], and
missing/draft-only quic_transport_parameters TLS alerts [TLS 8.2]). Raw log:
`docs/evidence/h3spec_run.txt`; note `docs/evidence/h3spec_note.txt`. This is
loopback UDP with a third-party h3spec client, not an independent external
network interoperability claim; the anquic transport layer was not modified.
The in-process QUIC/TLS memory pump `docs/evidence/h3_e2e_new.txt` (13/13 PASS
with this library) plus the nghttp3 differential and split suites above remain
additional evidence (not a substitute for real-network tests).

The differential harness compares verdict/error codes, decoded header lists and
outbound byte sequences for each command script. The buffer-reuse/fast APIs added
in this round (`qpack_dec_decode_section_into`, `qpack_enc_encode_into`,
`h3_recv_stream_fast`, `h3_event_pop_summary`, `h3_events_drain`) are
semantics-preserving: the fast receive wrapper delegates every non-fast-path
input to `h3_recv_stream_full`, `h3_events_drain` returns the same aggregate
event/header/data counts as popping each event (and preserves `h3_event_id` on
DATA/HEADERS), and the encoder field cache is keyed on the exact field name,
value and Huffman flag and is only used when automatic insertion is off and the
dynamic table is empty. The oracle CLI tests, whitelist classification, RFC
vectors, deterministic corpus and split-invariance results below are unchanged;
unit tests `test_buffer_reuse_and_cache` and `test_fast_and_drain` cover the new
paths. The encoder differential runs
both directions: anhttp3 encoder → nghttp3 decoder and nghttp3 encoder →
anhttp3 decoder. Split-invariance feeds encoder-stream/decoder-stream and
stream bytes at byte boundaries (every boundary up to 16 bytes, sampled for
longer inputs) and checks identical final verdicts, including blocked streams.
The deterministic corpus includes malformed Huffman (bad codes, EOS, padding),
out-of-range static/dynamic indexes, bad RIC/Delta Base, capacity limits,
duplicate SETTINGS, truncated frames and random mutations.

## Whitelist categories

### `qpack_fatal_error_reuse` — 317 cases

**RFC:** RFC 9204 §2.1.1 and §4.2 classify QPACK decompression / encoder-stream
errors as connection errors; after a fatal error the connection is unusable.

**nghttp3:** after a QPACK decoder or encoder enters a fatal state, later calls
return `NGHTTP3_ERR_QPACK_FATAL` (the oracle maps this to error code `514` /
`0x202` in script output).

**anhttp3:** the QPACK handle records the original error code
(`QPACK_DECOMPRESSION_FAILED` 0x200 or `QPACK_ENCODER_STREAM_ERROR` 0x201) and
repeats that original code on subsequent calls.

**Why whitelisted:** both implementations fail closed and stop decoding; only
the code reported on *subsequent* calls after the first fatal error differs.
The first error code and final connection outcome match. The harness cannot
reuse one nghttp3 decoder after fatal errors (it maps to the generic fatal
sentinel), so this affects 317 generated/mutated cases that issue further
commands after an error.

### `nghttp3_field_length_limit` — 0 cases observed (retained category)

**RFC:** RFC 9204 §4.1.2 places no fixed 256-byte limit on field names.

**nghttp3:** enforces an internal `MAX_NAMELEN = 256` (`H3_EXCESSIVE_LOAD` /
263) while buffering an incomplete literal field name.

**anhttp3:** buffers and validates the literal according to the caller's
configured field-section/stream bounds.

**Why whitelisted:** documented in `tests/compliance.py` for completeness; the
current corpus does not trigger it (0 differences), because the generated names
stay below the limit. A future difference with error 263 on the nghttp3 side
only would be classified here.

### `nghttp3_push_not_supported` — 3 cases

**RFC:** RFC 9114 §4.6 and §7.2.3/§7.2.6 define `MAX_PUSH_ID` and
`CANCEL_PUSH`; they are valid control-stream frames with push-id range rules.

**nghttp3:** in the oracle configurations (server role with push not enabled
through the public API), peer push-control frames (`CANCEL_PUSH`, and in one
fuzz case the same sequence) are rejected with `H3_FRAME_UNEXPECTED` (261).

**anhttp3:** validates and processes push-control frames, emitting `MAX_PUSH_ID`
/ `CANCEL_PUSH` events; when a cancel references an id not yet advertised by the
local `MAX_PUSH_ID`, it returns `H3_ID_ERROR` (264) per RFC 9114 §4.6.

**Why whitelisted:** the oracle does not configure nghttp3's push support or
callbacks; the difference is a capability/configuration gap in the oracle, not
an RFC divergence. Affected cases: `cancel_push_no_max`, `cancel_push_ok`,
`conn_fuzz_506`.

### `incomplete_settings_validation_timing` — 8 cases

**RFC:** RFC 9114 §7.2.4 requires SETTINGS entries to be a valid varint
identifier/value sequence and forbids duplicates and HTTP/2-only identifiers;
`H3_SETTINGS_ERROR` is the connection error for invalid settings.

**nghttp3:** validates entries incrementally as bytes arrive and reports
`H3_SETTINGS_ERROR` (265) as soon as an invalid/duplicate entry is parsed, even
while the declared SETTINGS frame payload is still incomplete.

**anhttp3:** waits until the complete SETTINGS frame payload is buffered, then
validates it and returns the same `H3_SETTINGS_ERROR`.

**Why whitelisted:** on complete input the verdict and error code are identical;
only the call at which the error is surfaced differs. Affected cases:
`conn_fuzz_039`, `conn_fuzz_101`, `conn_fuzz_333`, `conn_fuzz_393` and four
related mutations.

No other differences were observed; unexpected differences fail `diff_test.py`.

## Reference design notes

- **nghttp3**: frame dispatch state machines, QPACK dynamic-table entry layout
  (name/value/pinned buffers, insert-count / known-received accounting), and the
  Huffman decode FSA/encoder tables are the functional oracle. anhttp3 replaces
  the hot Huffman decode loop with a 14-bit little-endian root table over the same
  canonical code tree and a trie fallback so long non-ASCII codes remain exact.
- **valk** (`tests/src/http3.valk`, `lib/src/http/h3-{frame,client,server}.valk`):
  reviewed for framing/varint fast paths, stream-type handling, bounded SETTINGS
  validation (entry count cap), and QPACK integration in its client/server.
  Its test vectors for varints, QPACK prefix integers, static-indexed and Huffman
  decoding are reflected in `tests/frame_test.anl` / `qpack_test.anl` and the
  generated corpus. The snapshot under `http3-refs/valk` contains sources and
  tests only, with no valk compiler or build system, so `bench_valk` could not
  be built and no valk numbers are claimed.
- The HTTP Arena leaderboard projects mentioned in the task brief (Proa,
  genhttp-ioxide, bun, flare, libuvcpp, h2o-mruby, rama, trillium-tuned, tako)
  were not cloned or benchmarked in this pass; their HTTP/3 stacks build on
  quiche/quinn/h3 rather than exposing standalone AnLang-compatible codecs. The
  zero-copy span/event and table-lookup ideas in anhttp3 follow valk/nghttp3 and
  the anhttp1/anhttp2 AnLang house style.
