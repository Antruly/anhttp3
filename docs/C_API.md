# anhttp3 C ABI

anhttp3 ships a C ABI shared library (`build/libanhttp3.so`) for C, C++,
Python and other runtimes that need the HTTP/3 frame/stream state machine
(RFC 9114) and QPACK codec (RFC 9204) without embedding the AnLang toolchain.
The implementation lives in [`src/capi.anl`](../src/capi.anl)
(`(module anhttp3.capi)`) and exports 158 plain C symbols with the `anhttp3_`
prefix. Public declarations are in [`include/anhttp3.h`](../include/anhttp3.h).

Scope: Linux ELF x86-64 (System V LP64 ABI), 64-bit `size_t` / pointers.
The semantics are the same as the AnLang API (`frame.anl`, `huffman.anl`,
`qpack_dec.anl`, `qpack_enc.anl`, `conn.anl`); this layer adds opaque handles,
input ownership, result handles and caller-buffer copying. It is sans-IO: no
sockets, UDP, TLS, QUIC transport, congestion/flow control or event loop.

## Build, link and test

```sh
make lib          # build/libanhttp3.so via anlangc build --shared --cpu $(CPU)
make capi-smoke   # tests/capi_smoke.py (ctypes vectors + CLI corpus parity)
make capi-test    # capi-smoke + tests/capi_c_smoke.c (C11 smoke, -Werror)
make bench-capi   # C ABI microbenchmark (tests/bench/bench_capi.c)
```

With a custom toolchain:

```sh
make lib ANLANGC=/path/to/anlangc ANLANG_STD=/path/to/std CPU=baseline
make capi-test CC=clang
```

`make lib` uses the toolchain's `--shared` output (`libanhttp3.so`); `ldd
build/libanhttp3.so` depends only on `libc.so.6` and the dynamic loader (the
AnLang runtime is linked statically). Link from C/C++:

```sh
cc -std=c11 -Iinclude app.c -Lbuild -lanhttp3 -Wl,-rpath,'$ORIGIN' -o app
```

Include `anhttp3.h` from C++ (`extern "C"` guards are present) or load the
library with `ctypes.CDLL("build/libanhttp3.so")` from Python.

## Exported symbols (158)

```text
Library/frame/huffman:
  anhttp3_abi_version, anhttp3_error_name
  anhttp3_varint_size, anhttp3_varint_encode, anhttp3_varint_decode
  anhttp3_frame_parse, anhttp3_frame_build
  anhttp3_settings_validate, anhttp3_settings_put_entry
  anhttp3_huffman_encode, anhttp3_huffman_decode

QPACK:
  anhttp3_qpack_pair_new, anhttp3_qpack_pair_free
  anhttp3_qpack_dec_new, anhttp3_qpack_dec_free
  anhttp3_qpack_dec_set_max_field_section_size
  anhttp3_qpack_dec_insert_count, anhttp3_qpack_dec_capacity
  anhttp3_qpack_dec_blocked, anhttp3_qpack_dec_blocked_count
  anhttp3_qpack_dec_cancel_stream
  anhttp3_qpack_dec_recv_encoder_stream
  anhttp3_qpack_dec_decode, anhttp3_qpack_dec_resume
  anhttp3_qpack_dec_decoder_stream
  anhttp3_qpack_decode_result_free
  anhttp3_qpack_decode_result_status, anhttp3_qpack_decode_result_err
  anhttp3_qpack_decode_result_ric, anhttp3_qpack_decode_result_header_count
  anhttp3_qpack_decode_result_header_name
  anhttp3_qpack_decode_result_header_value
  anhttp3_qpack_enc_new, anhttp3_qpack_enc_free
  anhttp3_qpack_enc_set_huffman, anhttp3_qpack_enc_set_auto_insert
  anhttp3_qpack_enc_set_base, anhttp3_qpack_enc_set_capacity
  anhttp3_qpack_enc_set_max_capacity
  anhttp3_qpack_enc_insert_literal
  anhttp3_qpack_enc_insert_name_ref_static
  anhttp3_qpack_enc_insert_name_ref_dynamic
  anhttp3_qpack_enc_duplicate, anhttp3_qpack_enc_recv_decoder_stream
  anhttp3_qpack_enc_insert_count, anhttp3_qpack_enc_known_received
  anhttp3_qpack_enc_capacity, anhttp3_qpack_enc_blocked_streams
  anhttp3_qpack_enc_encode, anhttp3_qpack_enc_encode_flat
  anhttp3_qpack_enc_encoder_stream
  anhttp3_qpack_encode_result_free
  anhttp3_qpack_encode_result_status, anhttp3_qpack_encode_result_err
  anhttp3_qpack_encode_result_len, anhttp3_qpack_encode_result_data

HTTP/3 connection:
  anhttp3_conn_new, anhttp3_conn_free
  anhttp3_conn_role, anhttp3_conn_stream_count
  anhttp3_conn_qpack_insert_count
  anhttp3_conn_set_request_method
  anhttp3_conn_recv_stream, anhttp3_conn_fin_stream
  anhttp3_conn_recv_encoder_stream
  anhttp3_conn_recv_decoder_stream, anhttp3_conn_cancel_stream
  anhttp3_conn_qpack_enc_set_huffman
  anhttp3_conn_qpack_enc_set_auto_insert
  anhttp3_conn_qpack_enc_insert_literal
  anhttp3_conn_qpack_enc_insert_name_ref_static
  anhttp3_conn_qpack_enc_insert_name_ref_dynamic
  anhttp3_conn_qpack_enc_duplicate
  anhttp3_conn_qpack_enc_insert_count
  anhttp3_conn_qpack_enc_known_received
  anhttp3_conn_qpack_enc_capacity
  anhttp3_conn_qpack_enc_blocked_streams
  anhttp3_conn_encode_headers, anhttp3_conn_encode_headers_flat
  anhttp3_conn_event_count, anhttp3_conn_event_type
  anhttp3_conn_event_stream_id, anhttp3_conn_event_flags
  anhttp3_conn_event_id, anhttp3_conn_event_hdr_count
  anhttp3_conn_event_kv_count, anhttp3_conn_event_kv_id
  anhttp3_conn_event_kv_value, anhttp3_conn_event_data
  anhttp3_conn_event_header_name, anhttp3_conn_event_header_value
  anhttp3_conn_event_pop, anhttp3_conn_event_clear
  anhttp3_conn_events_drain
  anhttp3_conn_emit_headers, anhttp3_conn_emit_data
  anhttp3_conn_emit_goaway, anhttp3_conn_emit_cancel_push
  anhttp3_conn_emit_max_push_id, anhttp3_conn_emit_push_promise
  anhttp3_conn_emit_settings, anhttp3_conn_emit_qpack_enc
  anhttp3_conn_emit_qpack_dec, anhttp3_conn_emit
  anhttp3_conn_send_frame, anhttp3_conn_send_headers,
  anhttp3_conn_send_data
  anhttp3_conn_encode_headers_flags
  anhttp3_qpack_enc_encode_flags, anhttp3_qpack_decode_result_header_flag
  anhttp3_conn_set_lifecycle_events, anhttp3_conn_state
  anhttp3_conn_is_ready, anhttp3_conn_is_closed, anhttp3_conn_close
  anhttp3_conn_set_local_setting, anhttp3_conn_local_setting,
  anhttp3_conn_remote_setting
  anhttp3_conn_bind_control_stream, anhttp3_conn_bind_qpack_streams
  anhttp3_conn_submit_request, anhttp3_conn_submit_response,
  anhttp3_conn_submit_info, anhttp3_conn_submit_trailers,
  anhttp3_conn_submit_data, anhttp3_conn_end_stream
  anhttp3_conn_writev_stream, anhttp3_conn_add_write_offset,
  anhttp3_conn_add_ack_offset, anhttp3_conn_update_ack_offset,
  anhttp3_conn_stream_write_offset, anhttp3_conn_stream_ack_offset,
  anhttp3_conn_stream_queued_len, anhttp3_conn_is_stream_flushed,
  anhttp3_conn_is_stream_writable, anhttp3_conn_block_stream,
  anhttp3_conn_unblock_stream, anhttp3_conn_shutdown_stream_write,
  anhttp3_conn_shutdown_stream_read, anhttp3_conn_set_stream_user_data,
  anhttp3_conn_get_stream_user_data, anhttp3_conn_close_stream
  anhttp3_conn_emit_control, anhttp3_conn_submit_shutdown_notice,
  anhttp3_conn_shutdown, anhttp3_conn_is_drained,
  anhttp3_conn_shutdown_started, anhttp3_conn_goaway_id,
  anhttp3_conn_bidi_stream_count
  anhttp3_conn_submit_push_promise, anhttp3_conn_cancel_push,
  anhttp3_conn_push_stream_id, anhttp3_conn_push_state,
  anhttp3_conn_submit_max_push_id
  anhttp3_conn_submit_origin, anhttp3_conn_submit_priority_update,
  anhttp3_conn_send_datagram, anhttp3_conn_recv_datagram
```

## Return codes and constants

`anhttp3_rc`:

| Value | Constant | Meaning |
| ---: | --- | --- |
| 0 | `ANHTTP3_OK` | success |
| 1 | `ANHTTP3_MORE` | incomplete varint/frame input |
| 2 | `ANHTTP3_BLOCKED` | reserved |
| -1 | `ANHTTP3_ERR_INVALID_ARGUMENT` | bad handle, NULL pointer or invalid length |
| -2 | `ANHTTP3_ERR_NO_MEMORY` | allocation failure |
| -3 | `ANHTTP3_ERR_BUFFER_TOO_SMALL` | `cap` too small; `*out_len` has required size |
| -4 | `ANHTTP3_ERR_QPACK` | QPACK error result data access |
| -5 | `ANHTTP3_ERR_NO_HEADER` | header index out of range |
| -6 | `ANHTTP3_ERR_NO_EVENT` | event index out of range |
| -7 | `ANHTTP3_ERR_HUFFMAN` | invalid Huffman input |
| -8 | `ANHTTP3_ERR_FRAME` | reserve |
| -9 | `ANHTTP3_ERR_NO_KV` | reserve (kv accessors return 0 for invalid index) |

QPACK decode result status (`anhttp3_qpack_decode_result_status`):
`ANHTTP3_RESULT_OK = 0`, `ANHTTP3_RESULT_BLOCKED = 1`,
`ANHTTP3_RESULT_ERROR = 2` (invalid handle returns `-1`). This maps the
internal `qp_ok`/`qp_blocked`/`qp_err` values; `err` holds the HTTP/3/QPACK
error code (e.g. 512 `QPACK_DECOMPRESSION_FAILED`, 513
`QPACK_ENCODER_STREAM_ERROR`, 514 `QPACK_DECODER_STREAM_ERROR`, 263
`H3_EXCESSIVE_LOAD` for a field-section size limit).

QPACK encode result status: `ANHTTP3_ENCODE_OK = 0`,
`ANHTTP3_ENCODE_ERROR = 1`; `err` is the encoder error (1 generic failure or
514). Connection receive status (`anhttp3_recv_result.status`):
`ANHTTP3_RECV_OK = 0`, `ANHTTP3_RECV_CONN_ERROR = 1`,
`ANHTTP3_RECV_STREAM_ERROR = 2`; `err` is the HTTP/3/QPACK error code,
`consumed` the bytes consumed from the feed, `stream_id` the affected stream.

Frame parse returns `0` incomplete, `1` complete frame, `2` error (or a
negative C return code on invalid arguments). `anhttp3_conn_recv_*` and
`anhttp3_conn_fin_stream` return `0`/negative for the C call itself; the
protocol outcome is in `anhttp3_recv_result`.

`anhttp3_error_name(code, out, cap, out_len)` maps C error codes (`-1..-9`),
HTTP/3 codes `256..272`, QPACK codes `512..514`, and `0` (`"ok"`) to a
NUL-terminated optional name; other codes return `"unknown error"`.

Header constants mirror `src/model.anl`: roles (`ANHTTP3_ROLE_CLIENT/SERVER`),
frame types (`ANHTTP3_FRAME_*`), uni-stream types (`ANHTTP3_STREAM_*`),
settings identifiers (`ANHTTP3_SETTING_*`), event types
(`ANHTTP3_EVENT_*`), header flags (`ANHTTP3_HEADER_*`), and HTTP/3/QPACK
error codes (`ANHTTP3_H3_*`, `ANHTTP3_QPACK_*`). `ANHTTP3_VARINT_MAX` is
`2^62 - 1`.

## Caller buffer semantics

All functions taking `(out, cap, out_len)` follow the same two-phase contract
used by the anjson/anhttp1 C ABIs:

1. `out_len` must be non-NULL and receives the byte length excluding any NUL.
2. `out == NULL && cap == 0` is a size query. For non-empty output it returns
   `ANHTTP3_ERR_BUFFER_TOO_SMALL` with `*out_len = required`; for empty output
   it returns `ANHTTP3_OK` with `*out_len = 0`.
3. `out == NULL && cap > 0` returns `ANHTTP3_ERR_INVALID_ARGUMENT`.
4. `cap < required` returns `ANHTTP3_ERR_BUFFER_TOO_SMALL`, sets `*out_len =
   required`, and leaves `out` untouched.
5. `cap >= required` writes `required` bytes. If `cap >= required + 1`, a
   trailing NUL is written at `out[required]` (not included in `*out_len`).
6. Bytes may contain embedded NUL; always trust `*out_len`.

Stateful emitters (`anhttp3_qpack_enc_encoder_stream`,
`anhttp3_qpack_dec_decoder_stream`, `anhttp3_conn_emit_settings`,
`anhttp3_conn_emit_qpack_enc`, `anhttp3_conn_emit_qpack_dec`,
`anhttp3_conn_emit`, and `anhttp3_conn_emit_max_push_id` on the client)
**do not advance state on a size query or `BUFFER_TOO_SMALL`**; the caller can
retry with the required capacity. QPACK encode returns an owned result handle
instead of a caller buffer, so a size query never re-encodes; copy the result
with `anhttp3_qpack_encode_result_data`.

## Handles, ownership and lifetimes

All handles are opaque `int64_t` values holding native AnLang handles (64-bit
pointers on LP64; never truncate to 32 bits). `<= 0` handles are rejected as
no-ops/defaults or `ANHTTP3_ERR_INVALID_ARGUMENT`. Arbitrary positive,
corrupted, reused or double-freed handles are undefined behavior (same as the
anhttp1 C ABI). Each handle is a single-threaded object.

- **Input copying:** every C entry point that accepts raw input bytes copies
  them into private AnLang buffers for the duration of the call (or longer
  when noted below). Caller input buffers may be reused or freed immediately
  after the call returns.
- **Result handles:** `anhttp3_qpack_dec_decode` / `_resume` return a decode
  result handle (`> 0`, or `0` on invalid args/allocation). A blocked or
  QPACK error outcome is a normal result handle with status/err set; free it
  with `anhttp3_qpack_decode_result_free`. `anhttp3_qpack_enc_encode` /
  `_encode_flat` return an encode result handle; free it with
  `anhttp3_qpack_encode_result_free`.
- **Pair handles:** `anhttp3_qpack_pair_new()` writes two independent handles
  through out pointers; `anhttp3_qpack_pair_free(dec, enc)` frees each. They
  may also be freed individually with `anhttp3_qpack_dec_free` /
  `anhttp3_qpack_enc_free`.
- **Wrapper retention:** the underlying AnLang codec pins zero-copy string
  views into the caller-provided encoder/decoder-stream bytes and into
  encoded/inserted header buffers. The C ABI therefore keeps copies of these
  inputs alive inside the opaque handle wrapper and frees them when the
  handle is freed:
  - a QPACK decoder retains encoder-stream input copies until
    `anhttp3_qpack_dec_free`. Dynamic-table entries stay valid across calls;
  - a QPACK encoder retains inputs to `insert_*` and `encode*` (the header
    list bytes) and decoder-stream inputs until `anhttp3_qpack_enc_free`;
  - a connection retains unidirectional-stream input copies (including QPACK
    encoder/decoder stream data) until `anhttp3_conn_free`; bidirectional
    input copies referenced by queued DATA events are retained until the event
    queue becomes empty (all events popped, cleared, or drained).
  Callers that encode/insert very large unique header lists on one long-lived
  encoder should create a fresh encoder periodically or accept the retained
  memory until free.
- **Connection events:** events are queued in arrival order (`idx 0` is
  oldest). `anhttp3_conn_event_pop()` advances the queue; `event_clear()`
  discards all events; `events_drain()` discards all events and returns
  aggregate counts. Event header/data payload memory is valid until the event
  is popped/cleared/drained or the connection is freed.
- **Connection configuration:** `anhttp3_conn_new(role, max_table_capacity,
  max_blocked_streams, max_field_section_size)` creates the sans-IO
  connection (local receiver limits). `role` is only 0 (client) or 1 (server).

## Varints, frames, SETTINGS and Huffman

- `anhttp3_varint_size(v) -> u64` returns 1/2/4/8 (the formula returns 8 for
  values above `ANHTTP3_VARINT_MAX`; `varint_encode` rejects them with
  `ANHTTP3_ERR_INVALID_ARGUMENT`).
- `anhttp3_varint_encode(v, out, cap, out_len)` uses caller-buffer semantics.
- `anhttp3_varint_decode(data, len, &value, &consumed)` returns `0` with the
  decoded value and consumed byte count, `1` (`ANHTTP3_MORE`) with value 0 and
  consumed 0 when the input is truncated, or a negative code for invalid
  arguments.
- `anhttp3_frame_parse(data, len, &frame)` parses at offset 0 and fills
  `anhttp3_frame` (`type`, `length`, `payload_offset`, `payload_length`,
  `header_length`, all `uint64_t`). Returns 0 incomplete, 1 frame, 2 error;
  incomplete headers/fields are zeroed first. The caller passes a pointer to
  an 8-byte-aligned `anhttp3_frame`.
- `anhttp3_frame_build(ftype, payload, payload_len, out, cap, out_len)` builds
  a complete frame for any type (DATA, HEADERS, CANCEL_PUSH, SETTINGS,
  PUSH_PROMISE, GOAWAY, MAX_PUSH_ID, unknown) with caller-buffer semantics.
- `anhttp3_settings_validate(data, len, role)` validates a SETTINGS payload
  and returns `0`, `262` (`H3_FRAME_ERROR`) or `265` (`H3_SETTINGS_ERROR`).
- `anhttp3_settings_put_entry(id, value, out, cap, out_len)` encodes one
  SETTINGS id+value varint pair.
- `anhttp3_huffman_encode` / `anhttp3_huffman_decode` use caller-buffer
  semantics. Invalid Huffman input (bad code, EOS or padding) returns
  `ANHTTP3_ERR_HUFFMAN` (-7). The Huffman codec is the same RFC 7541 codec
  used by QPACK (all 256 byte values round-trip; empty input returns OK/0).

## QPACK

The decoder and encoder correspond to `qpack_dec.anl` / `qpack_enc.anl`:

```c
int64_t dec = anhttp3_qpack_dec_new(4096, 10);
int64_t res = anhttp3_qpack_dec_decode(dec, stream_id, block, block_len);
if (res > 0) {
    if (anhttp3_qpack_decode_result_status(res) == ANHTTP3_RESULT_OK) {
        for (size_t i = 0; i < anhttp3_qpack_decode_result_header_count(res); i++) {
            uint8_t nb[256], vb[1024];
            size_t nl = 0, vl = 0;
            anhttp3_qpack_decode_result_header_name(res, i, nb, sizeof nb, &nl);
            anhttp3_qpack_decode_result_header_value(res, i, vb, sizeof vb, &vl);
            /* ... */
        }
    }
    anhttp3_qpack_decode_result_free(res);
}
```

- **Decoder:** `new/free`, `set_max_field_section_size`, `insert_count`,
  `capacity` (current dynamic table capacity; `dt_capacity`), `blocked`,
  `blocked_count`, `cancel_stream` (queues a Stream Cancellation and drops the
  pending section), `recv_encoder_stream` (returns 0 or 513), `decode`,
  `resume`, and `decoder_stream` (copies queued Stream Cancellation / Insert
  Count Increment bytes; state-preserving retry).
- **Decode results:** `status` (0 ok, 1 blocked, 2 error), `err`, `ric`
  (Required Insert Count), `header_count`, and `header_name` / `header_value`
  accessors (caller-buffer semantics; `ANHTTP3_ERR_NO_HEADER` when `idx >=
  header_count`). Blocked sections are stored inside the decoder and resumed
  when encoder-stream inserts arrive; `resume` for a stream with no pending
  section returns status error with `err = 0` (matching the AnLang API).
  Never-indexed/sensitive fields, static/dynamic tables, Huffman strings,
  capacity updates and eviction follow the AnLang/nghttp3 strict behavior.
- **Encoder:** `new/free`, `set_huffman`, `set_auto_insert`, `set_base`,
  `set_capacity`, `set_max_capacity`, `insert_literal`,
  `insert_name_ref_static`, `insert_name_ref_dynamic`, `duplicate`,
  `recv_decoder_stream` (returns 0 or 514), `insert_count`, `known_received`,
  `capacity`, `blocked_streams`, `encode` (array of `anhttp3_header`),
  `encode_flat` (concatenated body + 4-u32 spans, mirroring the AnLang API),
  and `encoder_stream` (state-preserving drain). Set/insert/duplicate/
  recv_decoder_stream return 0 on success, a positive HTTP/3/QPACK error code
  (e.g. 514) or a negative C argument code. `encode*` return an owned encode
  result; `encode_result_data` copies the block with caller-buffer semantics
  and `encode_result_len` reports its length. `set_capacity` returns 0 on
  success, 1 when the requested capacity cannot be applied.
- **`anhttp3_header`:** `{const uint8_t *name; size_t name_len; const uint8_t
  *value; size_t value_len;}` (Linux LP64: four 8-byte fields). The C ABI
  copies the referenced bytes into an internal body buffer before encoding.
  NULL pointers are valid only for zero-length names/values.

## HTTP/3 connection

`anhttp3_conn_new(role, max_table_capacity, max_blocked_streams,
max_field_section_size)` wraps `h3_conn_new`; it owns an internal QPACK
decoder/encoder and stream table. Feed incoming stream bytes with:

```c
anhttp3_recv_result rr;
anhttp3_conn_recv_stream(conn, stream_id, data, len, fin, &rr);
/* rr.status: 0 ok, 1 connection error, 2 stream error; rr.err is H3/QPACK code */
```

- `anhttp3_conn_fin_stream(conn, stream_id, &rr)` signals FIN with no bytes.
- `anhttp3_conn_recv_encoder_stream(conn, data, len, &rr)` feeds peer QPACK
  encoder-stream bytes directly (when not using stream IDs).
- `anhttp3_conn_recv_decoder_stream(conn, data, len, &rr)` feeds peer QPACK
  decoder-stream bytes directly into the connection internal encoder, without
  the `0x03` uni-stream type prefix (see below).
- `anhttp3_conn_set_request_method(conn, stream_id, is_head, is_connect)`
  records HEAD/CONNECT response body rules before the response arrives.
- `anhttp3_conn_cancel_stream(conn, stream_id)` queues QPACK Stream
  Cancellation and drops the stream record; returns 0/negative.
- `anhttp3_conn_role`, `stream_count`, `qpack_insert_count` return state;
  invalid handles return `UINT64_MAX` (role) or 0.

The connection handles HTTP/3 frames and streams: SETTINGS/control stream,
GOAWAY, MAX_PUSH_ID, CANCEL_PUSH, PUSH_PROMISE, unknown frames, request/response
stream sequencing (HEADERS, DATA, trailers, FIN), 1xx/204/304/HEAD/CONNECT and
content-length rules, QPACK blocked streams, and stream errors. It does **not**
implement QUIC transport, flow control, stream scheduling/priorities, TLS,
or connection-level packetization; callers drive QUIC and supply/consume stream
bytes and control-stream bytes.

### Connection internal QPACK encoder and decoder stream

Each connection owns one QPACK decoder for inbound field sections and one
QPACK encoder for outbound field sections. The C ABI exposes the same
operations as the standalone `anhttp3_qpack_enc_*` API on that internal encoder
so outbound dynamic-table inserts, encoded header blocks and peer decoder-stream
updates all refer to the same encoder state (no split state):

- **Configuration:** peer `SETTINGS` (`QPACK_MAX_TABLE_CAPACITY`,
  `QPACK_BLOCKED_STREAMS`) received on the control stream are applied to the
  internal encoder automatically and queue a Set Dynamic Table Capacity
  instruction when the capacity changes. Until those SETTINGS arrive the
  internal encoder capacity is 0, so dynamic-table inserts fail with error `1`
  and `insert_count` stays 0. `anhttp3_conn_qpack_enc_set_huffman` and
  `anhttp3_conn_qpack_enc_set_auto_insert` toggle the same encoder flags as the
  standalone API.
- **Dynamic-table insertion:** `anhttp3_conn_qpack_enc_insert_literal`,
  `_insert_name_ref_static`, `_insert_name_ref_dynamic`, and `_duplicate`
  return `0` on success, a positive QPACK/generic error code (e.g. `1`,
  `514`), or a negative C argument code, mirroring the standalone encoder.
  Input bytes are copied and retained until `anhttp3_conn_free`. Insert
  instructions are queued in the encoder stream; drain them with
  `anhttp3_conn_emit_qpack_enc` (which prepends stream type `0x02` on the first
  call) and send the bytes on the peer-decoder-facing QPACK encoder
  unidirectional stream.
- **Encoding headers:** `anhttp3_conn_encode_headers(conn, stream_id, headers,
  header_count)` and `anhttp3_conn_encode_headers_flat(conn, stream_id, body,
  body_len, spans, span_count)` return an owned
  `anhttp3_qpack_encode_result` handle exactly like `anhttp3_qpack_enc_encode`
  (same status/err/len/data accessors and `*_free`). They encode with the
  connection internal encoder for `stream_id`, track pending sections (so
  `anhttp3_conn_qpack_enc_blocked_streams` counts sections awaiting
  acknowledgement), and may queue automatic insertion instructions when
  auto-insert is enabled. Emit the returned block with
  `anhttp3_conn_emit_headers` or queue it with `anhttp3_conn_send_headers`, and
  drain the encoder stream after insert/encode. `anhttp3_conn_emit_headers`
  and `anhttp3_conn_send_headers` keep their existing raw-block behaviour.
- **State queries:** `anhttp3_conn_qpack_enc_insert_count`,
  `_known_received`, `_capacity`, and `_blocked_streams` report the internal
  encoder state (`anhttp3_conn_qpack_insert_count` remains the inbound QPACK
  decoder insert count). Invalid handles return 0.
- **Decoder stream (peer decoder -> our encoder):** RFC 9204 section 4.4
  instructions are Insert Count Increment (`00xxxxxx`), Section Acknowledgment
  (`1xxxxxxx`) and Stream Cancellation (`01xxxxxx`). Feed raw peer
  unidirectional stream bytes, including the initial stream type `0x03`, to
  `anhttp3_conn_recv_stream(conn, stream_id, data, len, fin, &rr)`; the
  connection validates the critical stream type once and routes subsequent
  payload bytes (including instructions and varints split across calls) to the
  internal encoder. Alternatively feed payload bytes without the type prefix
  via `anhttp3_conn_recv_decoder_stream(conn, data, len, &rr)`, mirroring
  `anhttp3_conn_recv_encoder_stream`. Both return the protocol outcome in
  `anhttp3_recv_result`: `status=0` and `consumed=N` on success, or
  `status=1`, `err=514` (`QPACK_DECODER_STREAM_ERROR`), `consumed=0` on a
  decoder-stream error (the connection becomes fatal with code 514). A
  Section Acknowledgment removes the pending section for its stream ID and
  raises `known_received` to the section's Required Insert Count; an Insert
  Count Increment raises `known_received` by the increment when
  `insert_count - known_received` allows it (RFC 9204 section 4.4.3).
  Zero increments, increments that would make Known Received Count exceed
  Insert Count, and acknowledgements/cancellations for unknown streams are
  rejected with `status=1 err=514`.
- **Why the h3-e2e gap repro reported 514:** that repro inserted into a
  standalone `anhttp3_qpack_enc` and then fed the peer decoder stream's
  Increment `1` into a connection whose internal encoder had `insert_count=0`;
  incrementing past `insert_count - known_received = 0` is a decoder-stream
  error by RFC 9204 section 4.4.3, so `err=514` was correct for that split
  state. Using the connection's own insert/encode entry points keeps the
  insert count and the received increments on the same encoder; the migrated
  reproduction in `tests/capi_smoke.py` inserts `x-repro:value` through
  `anhttp3_conn_qpack_enc_insert_literal`, feeds `0x03` then `0x01` (and also
  `0x03 0x01` in one call) via `anhttp3_conn_recv_stream`, and observes
  `status=0`, `consumed` matching, and `known_received=1`.
- **h3-e2e integration:** receive peer SETTINGS first, then use
  `anhttp3_conn_qpack_enc_insert_*` / `anhttp3_conn_encode_headers` for
  outbound field sections instead of a standalone encoder. Drain
  `anhttp3_conn_emit_qpack_enc` and write it on the QPACK encoder uni stream
  (first drain carries the `0x02` type byte), and route the peer decoder uni
  stream bytes (with the `0x03` type byte, e.g. stream 11 for a client
  connection) to `anhttp3_conn_recv_stream`. Do not route the same decoder
  stream to both the connection and a standalone encoder, and do not create a
  second outbound encoder for the same connection.

### Outbound submission, lifecycle, push, extensions and datagrams

The connection owns an outbound stream map keyed by stream id. `submit_*`
functions return `0` on success, a negative `anhttp3_rc` for local/argument
errors, or a positive HTTP/3 error code when headers or state violate RFC
9114/9220/9297 (for example `270` invalid headers, `264` bad push id,
`261` DATAGRAM not negotiated).

- `submit_request(conn, stream_id, headers, header_count, has_body, user_data)`
  is client-only and validates request headers, encodes them with the internal
  QPACK encoder, and queues HEADERS on the stream; `has_body == false` queues
  FIN. `submit_response`, `submit_info` (1xx), and `submit_trailers` are the
  server response counterparts; `submit_data` queues a DATA frame and optional
  FIN; `end_stream` queues FIN.
- `writev_stream(conn, &wr)` selects the next writable stream and returns a
  zero-copy borrowed view in `wr.data`/`wr.len` (`wr.fin`, `wr.user_data`);
  the pointer is valid until the next outbound queue mutation or conn free.
  Call `add_write_offset(conn, sid, n)` after QUIC accepts bytes (or 0 for a
  zero-length FIN) and `add_ack_offset`/`update_ack_offset` for acknowledged
  offsets. Offset/flushed/writable/block/unblock/shutdown-stream-write/read,
  `set/get_stream_user_data`, and `close_stream` expose the stream ledger.
  `state` is 0 init, 1 ready (peer SETTINGS received), 2 closing, 3 closed;
  `set_lifecycle_events(true)` enables CONN_READY/CONN_CLOSED/STREAM_CLOSED
  events (disabled by default for legacy output).
- `set_local_setting`/`local_setting`/`remote_setting` configure and query
  SETTINGS (QPACK capacity/blocked, max field section size,
  ENABLE_CONNECT_PROTOCOL, H3_DATAGRAM, and unknown ids). `emit_settings`
  includes configured extended/custom settings. `bind_control_stream` and
  `bind_qpack_streams` register local unidirectional stream ids; queued control
  frames (SETTINGS/GOAWAY/ORIGIN/PRIORITY_UPDATE/CANCEL_PUSH/MAX_PUSH_ID) drain
  through `writev_stream` when a control stream is bound, or through
  `emit_control` otherwise.
- `submit_shutdown_notice` and `shutdown` queue shutdown-notice and final
  GOAWAY frames and move state to closing; `is_drained` becomes true once all
  bidi streams are gone and all outbound/control queues are flushed
  (`shutdown_started`, `goaway_id`, `bidi_stream_count` also exposed).
- Push: `submit_push_promise(conn, parent_sid, push_id, headers, count)`
  validates server role, peer MAX_PUSH_ID, parent stream, request headers and
  duplicate push ids, queues PUSH_PROMISE on the parent and allocates the next
  free server-unidirectional stream id (skipping bound control/QPACK ids).
  The push stream starts with stream type `0x01` + push id. `push_stream_id`/
  `push_state` (0 promised, 1 opened, 2 closed, 3 cancelled) query the map;
  `cancel_push` queues CANCEL_PUSH and closes the push stream;
  `submit_max_push_id` queues MAX_PUSH_ID on clients.
- Extensions: `submit_origin(conn, origins, origin_count)` queues ORIGIN
  (server only; each origin is taken from `anhttp3_header.name/name_len`).
  `submit_priority_update(conn, target_id, is_push, field, field_len)` queues
  PRIORITY_UPDATE/PRIORITY_UPDATE_PUSH_ID with RFC 9218 field validation.
  Inbound ORIGIN/PRIORITY_UPDATE emit ORIGIN/PRIORITY_UPDATE events with the
  raw payload in `event_data`.
- H3_DATAGRAM (RFC 9297): `send_datagram(conn, stream_id, data, data_len,
  out, cap, out_len)` builds one HTTP/3 DATAGRAM frame (type `0x30`, length,
  Quarter Stream ID, payload) for a QUIC DATAGRAM payload and requires both
  local and remote `H3_DATAGRAM=1`. `recv_datagram(conn, data, data_len, &rr)`
  parses one frame, emits an `ANHTTP3_EVENT_DATAGRAM` event with `stream_id =
  qsid * 4`, `event_id = Quarter Stream ID` (the context id), and
  `event_data = payload`. The library does not own QUIC datagram transport;
  the caller maps frames to/from QUIC DATAGRAM frames.

### Events

`anhttp3_conn_event_count(conn)` returns the queue length. For a given `idx`:

| Event | Type value | Accessors |
| --- | ---: | --- |
| HEADERS | 1 | `stream_id`, `flags` (`ANHTTP3_HEADER_*`: initial=0, trailers=1, fin=2, blocked_resumed=4, informational=8), `hdr_count`, `header_name/value`, `event_data` (decoded concatenated field body) |
| DATA | 2 | `stream_id`, `event_data` (payload bytes) |
| SETTINGS | 3 | `kv_count`, `kv_id`, `kv_value` |
| GOAWAY | 4 | `event_id` |
| MAX_PUSH_ID | 5 | `event_id` |
| CANCEL_PUSH | 6 | `event_id` |
| PUSH_PROMISE | 7 | `stream_id`, `event_id` (push ID), `hdr_count`, `header_name/value` |
| FRAME | 8 | reserved/internal |
| END_STREAM | 9 | `stream_id` |
| STREAM_CLOSED | 10 | `stream_id` |
| DATAGRAM | 11 | `stream_id` (`qsid*4`), `event_id` (Quarter Stream ID), `event_data` (payload) |
| ORIGIN | 12 | `event_id` (origin count), `event_data` (raw length-prefixed payload) |
| PRIORITY_UPDATE | 13 | `stream_id` (target for request updates, 0 for push), `flags` bit0 = push variant, `event_id` (target id), `event_data` (priority field) |
| SHUTDOWN | 14 | reserved for local shutdown signalling |
| CONN_READY | 15 | emitted on first valid peer SETTINGS when lifecycle events enabled |
| CONN_CLOSED | 16 | `event_id` (32-bit error code) when `close` is called |

Copy accessors (`event_data`, `event_header_name`, `event_header_value`) use
caller-buffer semantics and return `ANHTTP3_ERR_NO_EVENT` for an out-of-range
event index, `ANHTTP3_ERR_NO_HEADER` for an out-of-range header index, or
`ANHTTP3_ERR_INVALID_ARGUMENT` for invalid handles. Scalar accessors return
`-1`/0 sentinels for invalid handles/indices (`event_kv_id/value` return 0 for
invalid indices). `event_pop` advances one event; `event_clear` drops all;
`events_drain(conn, &events, &headers, &data_bytes)` drops all and fills any
non-NULL out pointers with aggregate event/header-field/data-byte counts.

### Outbound frames and queues

- Pure frame emitters (caller-buffer semantics): `emit_headers(conn, block,
  block_len, ...)`, `emit_data(conn, data, data_len, ...)`, `emit_goaway(conn,
  id, ...)`, `emit_cancel_push(conn, id, ...)`, `emit_push_promise(conn,
  push_id, block, block_len, ...)`.
- Stateful emitters (retry-safe):
  - `emit_settings` emits the first SETTINGS frame including control stream
    type `0x00`; later calls return empty. Settings come from the local
    configuration (QPACK max table capacity, blocked streams, max field section
    size when not `UINT64_MAX`, ENABLE_CONNECT_PROTOCOL, H3_DATAGRAM and custom
    entries configured by `set_local_setting`), in the same order as
    `h3_emit_settings`; size queries do not consume the frame.
  - `emit_qpack_enc` drains the encoder stream and prepends type `0x02` on the
    first call.
  - `emit_qpack_dec` drains the decoder stream and prepends type `0x03` on the
    first call.
  - `emit_max_push_id` emits on clients (updating MAX_PUSH_ID state); on
    servers it returns empty output, matching `h3_emit_max_push_id`.
  - `send_frame(conn, ftype, payload, payload_len)`, `send_headers`, and
    `send_data` append to the connection's generic outbound buffer; `emit`
    drains it. Each returns 0 or a negative C error.
- Emit outputs are built directly into temporary bytes buffers and copied to
  caller buffers; no output string is leaked per emit call. IDs/frame types/
  payload lengths above `ANHTTP3_VARINT_MAX` are rejected.

## Threading and runtime isolation

Like the anjson/anhttp1 C ABIs, handles are independent single-threaded
objects, but the underlying AnLang runtime uses process-global allocation
state without a lock. Concurrent calls from multiple threads must be
synchronized externally with a mutex, or each thread must run an isolated
runtime (for example load the shared library into a fresh namespace with
`dlmopen(LM_ID_NEWLM, "libanhttp3.so", RTLD_NOW | RTLD_LOCAL)`, or use
separate `.so` copies with separate namespaces). The C ABI has no mutable
global state of its own beyond the AnLang runtime; do not share a handle
across threads. Runtime isolation via `dlmopen` is documented but not
exercised by the test suite.

## Tests

`tests/capi_smoke.py` (ctypes) and `tests/capi_c_smoke.c` (C11) cover:

- varints at all width boundaries, frame parse/build round-trips and partial
  headers/payloads, SETTINGS validation/encoding, Huffman RFC 7541 vectors and
  invalid input, error names, buffer too small/size query/NUL/invalid handles;
- RFC 9204 Appendix B.1–B.5 decoder/encoder vectors, blocked/resume/cancel,
  capacity updates, static/dynamic/Huffman/never-indexed fields, encoder
  stream/decoder stream drains, pair/free, error codes (512/513/514/263);
- connection server/client flows, SETTINGS/HEADERS/DATA/END_STREAM events,
  blocked streams and encoder-stream resume, emit/settings/qpack stream
  outputs, send-frame queue drain, and error/status paths;
- connection internal QPACK encoder: dynamic-table insert/encoder-stream
  parity with a standalone encoder, header encode (array and flat) parity
  across Huffman/auto-insert settings, pending-section acknowledgement with
  multi-byte/partial instructions, Insert Count Increment through
  `anhttp3_conn_recv_stream` (type `0x03`, split or combined) and
  `anhttp3_conn_recv_decoder_stream`, `known_received` updates, and rejection
  of zero increments, increments past insert count, and unknown-stream
  ack/cancel with 514;
- corpus parity against the existing AnLang CLIs (`build/anhttp3`,
  `build/anhttp3_conn`): 2121/2121 generated QPACK decoder cases, 885/885
  connection cases, and 492/492 encoder (123 field sets × Huffman/auto-insert)
  encode+stream cases match the AnLang CLI output line-for-line;
- outbound lifecycle/push/extensions/datagram flows in
  `test_conn_lifecycle`: extended/custom SETTINGS, bind control/qpack streams,
  request/response/1xx/trailers, writev zero-copy borrow and offsets,
  block/unblock, stream user data, shutdown/drain, push promise/stream/cancel,
  ORIGIN, PRIORITY_UPDATE, H3_DATAGRAM send/receive and negotiated gating,
  extended CONNECT accept/reject, and push error codes;
- `tests/lifecycle_test.anl` exercises the same new AnLang connection surface
  (outbound writev/offsets, shutdown drain, push, datagram, ORIGIN, priority,
  extended CONNECT) as a standalone AnLang test binary;
- C11 smoke: 52 checks (including QPACK decode/encode, connection events,
  internal encoder/decoder-stream flow, extended settings, submit_request +
  writev borrow + offsets, shutdown/close and datagram negotiation error).

Latest local results (`make capi-test` after `make build`):

```text
capi_smoke: varint 10 values ok
capi_smoke: frames/settings ok
capi_smoke: huffman/error_name ok
capi_smoke: qpack decoder vectors/errors ok
capi_smoke: qpack encoder vectors/errors ok
capi_smoke: conn basic/emit/events ok
capi_smoke: conn blocked/resume ok
capi_smoke: conn internal qpack encoder/decoder stream ok
capi_smoke: conn lifecycle/push/extension/datagram ok
capi_smoke: qpack corpus parity 2121/2121 cases match CLI
capi_smoke: conn corpus parity 885/885 cases match CLI
capi_smoke: encoder parity 492/492 encode+stream cases match CLI
capi_smoke: ALL OK
capi_c_smoke: 52 checks PASS
```

If `build/anhttp3` or `build/anhttp3_conn` is absent, the corresponding CLI
parity check prints a skip; the unit/vector tests still run. The existing
AnLang/nghttp3 differential and split suites are unchanged by the C ABI layer.

## Microbenchmark (not an HttpArena result)

`make bench-capi` builds `tests/bench/bench_capi.c` and runs
`tests/bench/run_capi_bench.py` over the same
`tests/bench/bench_data.bin` payloads as the four-column benchmark, linking
`build/libanhttp3.so` (built with `--cpu native`). Measurements are C →
libanhttp3 C ABI microbenchmarks, 9 pinned rounds (`taskset -c 0`), median/min
ns per operation; values are from one shared-host run and are not HttpArena
throughput/latency. `qpack_decode_100_copy` additionally copies all 100 header
names/values through the result accessors; all rows include the C ABI input
copy, owned result handle allocation/free, and caller-buffer output copies
where applicable. Ir is Callgrind Ir per op collected inside the named workload
helper (one-time setup amortised over the workload's iteration count).

| workload | median ns/op | min ns/op | Ir/op | notes |
| --- | ---: | ---: | ---: | --- |
| qpack_decode_browser | 1194.6 | 1147.0 | 10016 | prep encoder stream + decode + decoder-stream drain |
| qpack_decode_100 | 11421.8 | 10934.2 | 93322 | decode 100-header block + free result |
| qpack_decode_100_copy | 14025.9 | 13446.6 | 119829 | decode + copy all 100 names/values via accessors |
| qpack_encode_100 | 8626.4 | 8399.9 | 52904 | encode_flat 100 headers + copy block + free result |
| qpack_encoder_stream | 4515.6 | 4417.9 | 51554 | feed encoder-stream section |
| huffman_decode | 9727.5 | 9652.7 | 46517 | 4 KiB Huffman text decode via C ABI |
| frame_parse_headers | 37.6 | 36.1 | 473 | parse single HEADERS frame (input-copy included) |
| frame_parse_data | 36.6 | 36.0 | 454 | parse single 5-byte DATA frame (input-copy included) |
| conn_frame_stream | 4373.9 | 4274.2 | 52163 | new conn + SETTINGS + request stream + events drain + free |
| conn_submit_writev | 2035.8 | 2010.2 | 24222 | new conn + submit_request + writev borrow + write/ack offsets + free |

Measured on a shared host with load average ~7.1 (18 CPUs); Ir/op is
load-independent. Raw log: `docs/evidence/bench_capi.txt`. Round 10 updates
the C ABI path for the new QPACK optimizations (single-byte varint fast paths,
decoder-stream queue reuse, no pending string pins); `conn_submit_writev`
dropped from 8216.2 ns / 65784 Ir to 2035.8 ns / 24222 Ir through the
hash-indexed stream/outbound lookups and lazy/reused connection buffers.

Compared with the native AnLang benchmark in `docs/BENCHMARKS.md`, the
C ABI rows are slightly higher because every call copies the input into an
AnLang buffer and returns owned handles/copies. The C ABI adds no new AnLang
compiler/stdlib primitives.

## Limitations and not verified

- Only Linux ELF x86-64 is built by `anlangc build --shared` (LP64 layouts
  for `anhttp3_header`, `anhttp3_frame`, `anhttp3_recv_result` assume 8-byte
  pointers/size_t and 8-byte alignment). Windows/macOS/32-bit ABIs are not
  built or verified.
- The AnLang runtime's immutable string allocator does not free intermediate
  strings during process lifetime; functions that return AnLang strings
  (notably `qpack_dec_decoder_stream` when it emits a new decoder-stream
  value and some internal connection event paths) may retain AnLang string
  memory until process exit. The C ABI avoids string allocation for frame
  emitters, encoder-stream drains, generic connection emits, and decode/encode
  result bodies (using caller-provided bytes handles), but this runtime
  limitation cannot be removed from pure AnLang.
- Handles retain input copies as described above until handle free/event
  drain; very long-lived encoders with unique large header lists will grow
  until the encoder is recreated.
- Internal `stream.anl` helpers are not exported independently; stream
  state/reassembly is driven through the connection API. There are no direct
  C exports for `http_validate`, event summary pop, or sorter/flow-control
  (not present in AnLang either); the connection's internal QPACK encoder is
  used through the `anhttp3_conn_qpack_enc_*` and `anhttp3_conn_encode_*`
  functions rather than an independent handle. The connection internal
  encoder's capacity/limits follow peer SETTINGS; direct `set_capacity` /
  `set_base` overrides are not exposed on the connection. `anhttp3_conn_event_data`
  on a HEADERS event returns the decoded header body bytes; use header
  accessors for fields.
- Arbitrary/reused handles are not validated (UB); only `<= 0` handles are
  safely rejected. Double free is UB. Pointers must be valid for the supplied
  lengths; `anhttp3_header` pointer fields must be NULL only for zero-length
  fields.
- Multi-threaded runtime isolation (`dlmopen`/separate `.so` namespaces) is
  documented but not exercised by the test suite; all smoke tests are
  single-threaded.
- Microbenchmark numbers are from one shared host run (load average ~7.1);
  no HttpArena or libuvcpp integration benchmark was performed in this change,
  and libuvcpp / HttpArena were not modified.
- Outbound `writev_stream` borrows a pointer into the connection outbound
  bytes queue; it is invalidated by the next outbound queue mutation, offset
  advance or `conn_free`. Event data/header copy accessors remain copy-based;
  there is no borrowed event pointer API because AnLang exposes no raw string
  data pointer primitive.
- H3_DATAGRAM covers HTTP/3 DATAGRAM frame encoding/decoding and event
  delivery over caller-supplied QUIC DATAGRAM payloads; no QUIC transport,
  congestion/Ecn/datagram acknowledgement or WebTransport session layer is
  implemented (nghttp3 1.20.90 also has no DATAGRAM frame API). Push and
  ORIGIN/PRIORITY_UPDATE have no nghttp3 public-API counterparts in the
  bundled reference, so those benchmarks are anhttp3-only (N/A ratios).
- h3spec 0.1.15 was run only through the loopback UDP harness
  (`tests/interop/run_h3spec.sh`, server `tests/interop/h3_udp_server.cpp`
  linking this C ABI with anquic): 86 examples, 6 failures, 1 pending; all
  HTTP/3 and QPACK examples pass and the six failures are QUIC/TLS transport
  checks in anquic (anhttp3 itself links no sockets/TLS/QUIC). Raw log
  `docs/evidence/h3spec_run.txt`; this is not an independent external-network
  interoperability claim. The in-process QUIC/TLS pump h3-e2e also passes
  13/13 with this library (`docs/evidence/h3_e2e_new.txt`).
