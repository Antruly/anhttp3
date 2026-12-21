#ifndef ANHTTP3_H
#define ANHTTP3_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/*
 * anhttp3 C ABI (version 1)
 *
 * Shared library: build/libanhttp3.so (Linux ELF x86-64, System V LP64 ABI).
 * Exported symbols use the anhttp3_ prefix. The library is a sans-IO HTTP/3
 * (RFC 9114) frame/QPACK (RFC 9204) codec; it has no sockets, TLS or event
 * loop. See docs/C_API.md for integration notes, handle lifetimes and
 * threading requirements.
 *
 * Buffer semantics (all functions taking out/cap/out_len):
 *   - out_len must be non-NULL and receives the byte length excluding the
 *     optional trailing NUL.
 *   - out == NULL && cap == 0 is a size query. For a non-empty value it
 *     returns ANHTTP3_ERR_BUFFER_TOO_SMALL with *out_len = required; for an
 *     empty value it returns ANHTTP3_OK with *out_len = 0.
 *   - out == NULL && cap > 0 returns ANHTTP3_ERR_INVALID_ARGUMENT.
 *   - cap < required returns ANHTTP3_ERR_BUFFER_TOO_SMALL with *out_len =
 *     required and leaves out untouched.
 *   - cap >= required writes required bytes. If cap >= required + 1, a
 *     trailing NUL is written at out[required] (not counted in *out_len).
 *   - Stateful emitters (connection emit_* and QPACK encoder/decoder stream
 *     drains) do not advance state on a size query or BUFFER_TOO_SMALL.
 *
 * Threading: handles are single-threaded objects. The AnLang runtime uses
 * process-global allocation state without a lock; synchronize calls
 * externally or isolate runtimes per thread (dlmopen/separate .so copies).
 * Arbitrary positive integer handles are not validated; passing a corrupted
 * or freed handle is undefined behavior. Zero/negative handles are rejected.
 */

typedef int64_t anhttp3_qpack_decoder;
typedef int64_t anhttp3_qpack_encoder;
typedef int64_t anhttp3_qpack_decode_result;
typedef int64_t anhttp3_qpack_encode_result;
typedef int64_t anhttp3_conn;

/* Return codes shared by the C ABI entry points. */
typedef enum anhttp3_rc {
    ANHTTP3_OK = 0,
    ANHTTP3_MORE = 1,                  /* incomplete varint/frame input */
    ANHTTP3_BLOCKED = 2,               /* reserved (QPACK results use status) */
    ANHTTP3_ERR_INVALID_ARGUMENT = -1, /* bad handle, pointer or length */
    ANHTTP3_ERR_NO_MEMORY = -2,
    ANHTTP3_ERR_BUFFER_TOO_SMALL = -3,
    ANHTTP3_ERR_QPACK = -4,            /* QPACK operation rejected/failed */
    ANHTTP3_ERR_NO_HEADER = -5,        /* header index out of range */
    ANHTTP3_ERR_NO_EVENT = -6,         /* event index out of range */
    ANHTTP3_ERR_HUFFMAN = -7,          /* invalid Huffman input */
    ANHTTP3_ERR_FRAME = -8,            /* invalid frame */
    ANHTTP3_ERR_NO_KV = -9             /* SETTINGS key/value index out of range */
} anhttp3_rc;

/* QPACK result status values (anhttp3_qpack_decode_result_status etc.). */
typedef enum anhttp3_result_status {
    ANHTTP3_RESULT_OK = 0,
    ANHTTP3_RESULT_BLOCKED = 1,
    ANHTTP3_RESULT_ERROR = 2
} anhttp3_result_status;

/* QPACK encode result status values. */
typedef enum anhttp3_encode_status {
    ANHTTP3_ENCODE_OK = 0,
    ANHTTP3_ENCODE_ERROR = 1
} anhttp3_encode_status;

/* Connection receive result status. */
typedef enum anhttp3_recv_status {
    ANHTTP3_RECV_OK = 0,
    ANHTTP3_RECV_CONN_ERROR = 1,
    ANHTTP3_RECV_STREAM_ERROR = 2
} anhttp3_recv_status;

/* Frame parse status. */
typedef enum anhttp3_frame_status {
    ANHTTP3_FRAME_INCOMPLETE = 0,
    ANHTTP3_FRAME_COMPLETE = 1,
    ANHTTP3_FRAME_ERROR = 2
} anhttp3_frame_status;

/* Roles (conn_config.role). */
typedef enum anhttp3_role {
    ANHTTP3_ROLE_CLIENT = 0,
    ANHTTP3_ROLE_SERVER = 1
} anhttp3_role;

/* HTTP/3 frame types (RFC 9114). */
typedef enum anhttp3_frame_type {
    ANHTTP3_FRAME_DATA = 0,
    ANHTTP3_FRAME_HEADERS = 1,
    ANHTTP3_FRAME_CANCEL_PUSH = 3,
    ANHTTP3_FRAME_SETTINGS = 4,
    ANHTTP3_FRAME_PUSH_PROMISE = 5,
    ANHTTP3_FRAME_GOAWAY = 7,
    ANHTTP3_FRAME_ORIGIN = 12,
    ANHTTP3_FRAME_MAX_PUSH_ID = 13,
    ANHTTP3_FRAME_PRIORITY_UPDATE = 987631,
    ANHTTP3_FRAME_PRIORITY_UPDATE_PUSH = 987632
} anhttp3_frame_type;

/* Unidirectional stream types (RFC 9114 section 6.2, RFC 9204 section 4.2). */
typedef enum anhttp3_stream_type {
    ANHTTP3_STREAM_CONTROL = 0,
    ANHTTP3_STREAM_PUSH = 1,
    ANHTTP3_STREAM_QPACK_ENCODER = 2,
    ANHTTP3_STREAM_QPACK_DECODER = 3
} anhttp3_stream_type;

/* SETTINGS identifiers. */
typedef enum anhttp3_setting_id {
    ANHTTP3_SETTING_QPACK_MAX_TABLE_CAPACITY = 1,
    ANHTTP3_SETTING_MAX_FIELD_SECTION_SIZE = 6,
    ANHTTP3_SETTING_QPACK_BLOCKED_STREAMS = 7,
    ANHTTP3_SETTING_ENABLE_CONNECT_PROTOCOL = 8,
    ANHTTP3_SETTING_H3_DATAGRAM = 51
} anhttp3_setting_id;

/* Connection event types. */
typedef enum anhttp3_event_type {
    ANHTTP3_EVENT_HEADERS = 1,
    ANHTTP3_EVENT_DATA = 2,
    ANHTTP3_EVENT_SETTINGS = 3,
    ANHTTP3_EVENT_GOAWAY = 4,
    ANHTTP3_EVENT_MAX_PUSH_ID = 5,
    ANHTTP3_EVENT_CANCEL_PUSH = 6,
    ANHTTP3_EVENT_PUSH_PROMISE = 7,
    ANHTTP3_EVENT_FRAME = 8,
    ANHTTP3_EVENT_END_STREAM = 9,
    ANHTTP3_EVENT_STREAM_CLOSED = 10
} anhttp3_event_type;

/* Event HEADERS/PUSH_PROMISE flags. */
typedef enum anhttp3_header_flag {
    ANHTTP3_HEADER_INITIAL = 0,
    ANHTTP3_HEADER_TRAILERS = 1,
    ANHTTP3_HEADER_FIN = 2,
    ANHTTP3_HEADER_BLOCKED_RESUMED = 4,
    ANHTTP3_HEADER_INFORMATIONAL = 8
} anhttp3_header_flag;

/* HTTP/3 and QPACK error codes (RFC 9114 section 8.1, RFC 9204 section 6). */
typedef enum anhttp3_error_code {
    ANHTTP3_H3_NO_ERROR = 256,
    ANHTTP3_H3_GENERAL_PROTOCOL_ERROR = 257,
    ANHTTP3_H3_INTERNAL_ERROR = 258,
    ANHTTP3_H3_STREAM_CREATION_ERROR = 259,
    ANHTTP3_H3_CLOSED_CRITICAL_STREAM = 260,
    ANHTTP3_H3_FRAME_UNEXPECTED = 261,
    ANHTTP3_H3_FRAME_ERROR = 262,
    ANHTTP3_H3_EXCESSIVE_LOAD = 263,
    ANHTTP3_H3_ID_ERROR = 264,
    ANHTTP3_H3_SETTINGS_ERROR = 265,
    ANHTTP3_H3_MISSING_SETTINGS = 266,
    ANHTTP3_H3_REQUEST_REJECTED = 267,
    ANHTTP3_H3_REQUEST_CANCELLED = 268,
    ANHTTP3_H3_REQUEST_INCOMPLETE = 269,
    ANHTTP3_H3_MESSAGE_ERROR = 270,
    ANHTTP3_H3_CONNECT_ERROR = 271,
    ANHTTP3_H3_VERSION_FALLBACK = 272,
    ANHTTP3_QPACK_DECOMPRESSION_FAILED = 512,
    ANHTTP3_QPACK_ENCODER_STREAM_ERROR = 513,
    ANHTTP3_QPACK_DECODER_STREAM_ERROR = 514
} anhttp3_error_code;

#define ANHTTP3_VARINT_MAX UINT64_C(4611686018427387903)

/* Parsed HTTP/3 frame header information (all u64, 8-byte aligned). */
typedef struct anhttp3_frame {
    uint64_t type;
    uint64_t length;
    uint64_t payload_offset;
    uint64_t payload_length;
    uint64_t header_length;
} anhttp3_frame;

/* Per-header flags for encode_flags and decoded header accessors. */
typedef enum anhttp3_nv_flag {
    ANHTTP3_NV_FLAG_NONE = 0,
    ANHTTP3_NV_FLAG_NEVER_INDEX = 1
} anhttp3_nv_flag;

/* Result of feeding a connection stream. status: 0 ok, 1 conn error, 2 stream error. */
typedef struct anhttp3_recv_result {
    int64_t status;
    uint64_t err;
    uint64_t consumed;
    uint64_t stream_id;
} anhttp3_recv_result;

/* Header descriptor for QPACK encoding (Linux LP64 layout: four 8-byte fields). */
typedef struct anhttp3_header {
    const uint8_t *name;
    size_t name_len;
    const uint8_t *value;
    size_t value_len;
} anhttp3_header;

/* Library/version and error names. */
uint64_t anhttp3_abi_version(void);
int64_t anhttp3_error_name(int64_t code, uint8_t *out, size_t cap,
                           size_t *out_len);

/* QUIC variable-length integers (RFC 9000 section 16). */
uint64_t anhttp3_varint_size(uint64_t v);
int64_t anhttp3_varint_encode(uint64_t v, uint8_t *out, size_t cap,
                              size_t *out_len);
int64_t anhttp3_varint_decode(const uint8_t *data, size_t len,
                              uint64_t *out_value, size_t *out_consumed);

/* HTTP/3 frames and SETTINGS. */
int64_t anhttp3_frame_parse(const uint8_t *data, size_t len,
                            anhttp3_frame *out);
int64_t anhttp3_frame_build(uint64_t ftype, const uint8_t *payload,
                            size_t payload_len, uint8_t *out, size_t cap,
                            size_t *out_len);
int64_t anhttp3_settings_validate(const uint8_t *data, size_t len,
                                  uint64_t role);
int64_t anhttp3_settings_put_entry(uint64_t id, uint64_t value, uint8_t *out,
                                   size_t cap, size_t *out_len);

/* RFC 7541 Huffman codec (used by QPACK). */
int64_t anhttp3_huffman_encode(const uint8_t *data, size_t len, uint8_t *out,
                               size_t cap, size_t *out_len);
int64_t anhttp3_huffman_decode(const uint8_t *data, size_t len, uint8_t *out,
                               size_t cap, size_t *out_len);

/* QPACK decoder/encoder pair convenience. Handles returned via out pointers
 * are independent and must each be freed once (or use pair_free). */
int64_t anhttp3_qpack_pair_new(uint64_t max_capacity,
                               uint64_t max_blocked_streams,
                               int64_t *out_decoder, int64_t *out_encoder);
void anhttp3_qpack_pair_free(int64_t decoder, int64_t encoder);

/* QPACK decoder. decode/resume return an owned result handle (> 0), or 0 on
 * invalid arguments/allocation failure. A protocol/blocked outcome is a
 * result handle whose status is ANHTTP3_RESULT_* (never a 0 return). */
int64_t anhttp3_qpack_dec_new(uint64_t max_capacity,
                              uint64_t max_blocked_streams);
void anhttp3_qpack_dec_free(int64_t dec);
void anhttp3_qpack_dec_set_max_field_section_size(int64_t dec,
                                                   uint64_t limit);
uint64_t anhttp3_qpack_dec_insert_count(int64_t dec);
uint64_t anhttp3_qpack_dec_capacity(int64_t dec);
bool anhttp3_qpack_dec_blocked(int64_t dec, uint64_t stream_id);
uint64_t anhttp3_qpack_dec_blocked_count(int64_t dec);
void anhttp3_qpack_dec_cancel_stream(int64_t dec, uint64_t stream_id);
int64_t anhttp3_qpack_dec_recv_encoder_stream(int64_t dec,
                                              const uint8_t *data,
                                              size_t len);
int64_t anhttp3_qpack_dec_decode(int64_t dec, uint64_t stream_id,
                                 const uint8_t *block, size_t block_len);
int64_t anhttp3_qpack_dec_resume(int64_t dec, uint64_t stream_id);
int64_t anhttp3_qpack_dec_decoder_stream(int64_t dec, uint8_t *out,
                                         size_t cap, size_t *out_len);

/* QPACK decode result accessors. */
void anhttp3_qpack_decode_result_free(int64_t result);
int64_t anhttp3_qpack_decode_result_status(int64_t result);
uint64_t anhttp3_qpack_decode_result_err(int64_t result);
uint64_t anhttp3_qpack_decode_result_ric(int64_t result);
uint64_t anhttp3_qpack_decode_result_header_count(int64_t result);
int64_t anhttp3_qpack_decode_result_header_name(int64_t result, size_t idx,
                                                uint8_t *out, size_t cap,
                                                size_t *out_len);
int64_t anhttp3_qpack_decode_result_header_value(int64_t result, size_t idx,
                                                 uint8_t *out, size_t cap,
                                                 size_t *out_len);
int64_t anhttp3_qpack_decode_result_header_flag(int64_t result, size_t idx);

/* QPACK encoder. Set/insert/duplicate/recv_decoder_stream return 0 on
 * success, an HTTP/3/QPACK error code (positive, e.g. 514) or a negative C
 * return code on bad arguments. encode returns an owned result handle. */
int64_t anhttp3_qpack_enc_new(uint64_t max_capacity,
                              uint64_t max_blocked_streams);
void anhttp3_qpack_enc_free(int64_t enc);
void anhttp3_qpack_enc_set_huffman(int64_t enc, bool on);
void anhttp3_qpack_enc_set_auto_insert(int64_t enc, bool on);
void anhttp3_qpack_enc_set_base(int64_t enc, uint64_t base);
int64_t anhttp3_qpack_enc_set_capacity(int64_t enc, uint64_t capacity);
int64_t anhttp3_qpack_enc_set_max_capacity(int64_t enc, uint64_t capacity,
                                           uint64_t max_blocked_streams);
int64_t anhttp3_qpack_enc_insert_literal(int64_t enc, const uint8_t *name,
                                         size_t name_len,
                                         const uint8_t *value,
                                         size_t value_len);
int64_t anhttp3_qpack_enc_insert_name_ref_static(int64_t enc, uint64_t index,
                                                 const uint8_t *value,
                                                 size_t value_len);
int64_t anhttp3_qpack_enc_insert_name_ref_dynamic(int64_t enc, uint64_t rel,
                                                  const uint8_t *value,
                                                  size_t value_len);
int64_t anhttp3_qpack_enc_duplicate(int64_t enc, uint64_t rel);
int64_t anhttp3_qpack_enc_recv_decoder_stream(int64_t enc,
                                              const uint8_t *data,
                                              size_t len);
uint64_t anhttp3_qpack_enc_insert_count(int64_t enc);
uint64_t anhttp3_qpack_enc_known_received(int64_t enc);
uint64_t anhttp3_qpack_enc_capacity(int64_t enc);
uint64_t anhttp3_qpack_enc_blocked_streams(int64_t enc);
int64_t anhttp3_qpack_enc_encode(int64_t enc, uint64_t stream_id,
                                 const anhttp3_header *headers,
                                 size_t header_count);
int64_t anhttp3_qpack_enc_encode_flags(int64_t enc, uint64_t stream_id,
                                       const anhttp3_header *headers,
                                       size_t header_count,
                                       const uint8_t *flags,
                                       size_t flag_count);
int64_t anhttp3_qpack_enc_encode_flat(int64_t enc, uint64_t stream_id,
                                      const uint8_t *body, size_t body_len,
                                      const uint32_t *spans,
                                      size_t span_count);
int64_t anhttp3_qpack_enc_encoder_stream(int64_t enc, uint8_t *out,
                                         size_t cap, size_t *out_len);

/* QPACK encode result accessors. */
void anhttp3_qpack_encode_result_free(int64_t result);
int64_t anhttp3_qpack_encode_result_status(int64_t result);
uint64_t anhttp3_qpack_encode_result_err(int64_t result);
uint64_t anhttp3_qpack_encode_result_len(int64_t result);
int64_t anhttp3_qpack_encode_result_data(int64_t result, uint8_t *out,
                                         size_t cap, size_t *out_len);

/* HTTP/3 connection state machine (sans-IO). recv calls copy input; the
 * returned anhttp3_recv_result.status is 0 ok, 1 connection error, 2 stream
 * error; the C function itself returns 0 or a negative argument/memory error. */
int64_t anhttp3_conn_new(uint64_t role, uint64_t max_table_capacity,
                         uint64_t max_blocked_streams,
                         uint64_t max_field_section_size);
void anhttp3_conn_free(int64_t conn);
uint64_t anhttp3_conn_role(int64_t conn);
uint64_t anhttp3_conn_stream_count(int64_t conn);
uint64_t anhttp3_conn_qpack_insert_count(int64_t conn);
int64_t anhttp3_conn_set_request_method(int64_t conn, uint64_t stream_id,
                                        bool is_head, bool is_connect);
int64_t anhttp3_conn_recv_stream(int64_t conn, uint64_t stream_id,
                                 const uint8_t *data, size_t len, bool fin,
                                 anhttp3_recv_result *res);
int64_t anhttp3_conn_fin_stream(int64_t conn, uint64_t stream_id,
                                anhttp3_recv_result *res);
int64_t anhttp3_conn_recv_encoder_stream(int64_t conn, const uint8_t *data,
                                         size_t len,
                                         anhttp3_recv_result *res);
int64_t anhttp3_conn_recv_decoder_stream(int64_t conn, const uint8_t *data,
                                         size_t len,
                                         anhttp3_recv_result *res);
int64_t anhttp3_conn_cancel_stream(int64_t conn, uint64_t stream_id);

/* Connection internal QPACK encoder (outbound field sections). Peer SETTINGS
 * must be received first so the peer's QPACK_MAX_TABLE_CAPACITY /
 * QPACK_BLOCKED_STREAMS limits are applied to the internal encoder.
 * insert/encode queue encoder-stream instructions drained by
 * anhttp3_conn_emit_qpack_enc (type 0x02 prefix on first call). Encoded
 * headers return an owned anhttp3_qpack_encode_result handle. Peer decoder
 * stream bytes are applied by anhttp3_conn_recv_stream on the type-0x03
 * unidirectional stream (type prefix included) or directly, without the type
 * prefix, by anhttp3_conn_recv_decoder_stream. */
void anhttp3_conn_qpack_enc_set_huffman(int64_t conn, bool on);
void anhttp3_conn_qpack_enc_set_auto_insert(int64_t conn, bool on);
int64_t anhttp3_conn_qpack_enc_insert_literal(int64_t conn,
                                              const uint8_t *name,
                                              size_t name_len,
                                              const uint8_t *value,
                                              size_t value_len);
int64_t anhttp3_conn_qpack_enc_insert_name_ref_static(int64_t conn,
                                                      uint64_t index,
                                                      const uint8_t *value,
                                                      size_t value_len);
int64_t anhttp3_conn_qpack_enc_insert_name_ref_dynamic(int64_t conn,
                                                       uint64_t rel,
                                                       const uint8_t *value,
                                                       size_t value_len);
int64_t anhttp3_conn_qpack_enc_duplicate(int64_t conn, uint64_t rel);
uint64_t anhttp3_conn_qpack_enc_insert_count(int64_t conn);
uint64_t anhttp3_conn_qpack_enc_known_received(int64_t conn);
uint64_t anhttp3_conn_qpack_enc_capacity(int64_t conn);
uint64_t anhttp3_conn_qpack_enc_blocked_streams(int64_t conn);
int64_t anhttp3_conn_encode_headers(int64_t conn, uint64_t stream_id,
                                    const anhttp3_header *headers,
                                    size_t header_count);
int64_t anhttp3_conn_encode_headers_flags(int64_t conn, uint64_t stream_id,
                                          const anhttp3_header *headers,
                                          size_t header_count,
                                          const uint8_t *flags,
                                          size_t flag_count);
int64_t anhttp3_conn_encode_headers_flat(int64_t conn, uint64_t stream_id,
                                         const uint8_t *body, size_t body_len,
                                         const uint32_t *spans,
                                         size_t span_count);

/* Queued connection events (idx 0 is the oldest; pop advances). */
uint64_t anhttp3_conn_event_count(int64_t conn);
int64_t anhttp3_conn_event_type(int64_t conn, size_t idx);
uint64_t anhttp3_conn_event_stream_id(int64_t conn, size_t idx);
uint64_t anhttp3_conn_event_flags(int64_t conn, size_t idx);
uint64_t anhttp3_conn_event_id(int64_t conn, size_t idx);
uint64_t anhttp3_conn_event_hdr_count(int64_t conn, size_t idx);
uint64_t anhttp3_conn_event_kv_count(int64_t conn, size_t idx);
uint64_t anhttp3_conn_event_kv_id(int64_t conn, size_t idx, size_t j);
uint64_t anhttp3_conn_event_kv_value(int64_t conn, size_t idx, size_t j);
int64_t anhttp3_conn_event_data(int64_t conn, size_t idx, uint8_t *out,
                                size_t cap, size_t *out_len);
int64_t anhttp3_conn_event_header_name(int64_t conn, size_t idx, size_t j,
                                       uint8_t *out, size_t cap,
                                       size_t *out_len);
int64_t anhttp3_conn_event_header_value(int64_t conn, size_t idx, size_t j,
                                        uint8_t *out, size_t cap,
                                        size_t *out_len);
void anhttp3_conn_event_pop(int64_t conn);
void anhttp3_conn_event_clear(int64_t conn);
int64_t anhttp3_conn_events_drain(int64_t conn, uint64_t *out_events,
                                  uint64_t *out_headers,
                                  uint64_t *out_data);

/* Outbound frames. emit_* use caller-buffer semantics; stateful emitters do
 * not advance state on size query/BUFFER_TOO_SMALL. send_* queues into the
 * connection outbound buffer drained by anhttp3_conn_emit (returns 0/negative). */
int64_t anhttp3_conn_emit_headers(int64_t conn, const uint8_t *block,
                                  size_t block_len, uint8_t *out, size_t cap,
                                  size_t *out_len);
int64_t anhttp3_conn_emit_data(int64_t conn, const uint8_t *data,
                               size_t data_len, uint8_t *out, size_t cap,
                               size_t *out_len);
int64_t anhttp3_conn_emit_goaway(int64_t conn, uint64_t id, uint8_t *out,
                                 size_t cap, size_t *out_len);
int64_t anhttp3_conn_emit_cancel_push(int64_t conn, uint64_t id, uint8_t *out,
                                      size_t cap, size_t *out_len);
int64_t anhttp3_conn_emit_max_push_id(int64_t conn, uint64_t id,
                                      uint8_t *out, size_t cap,
                                      size_t *out_len);
int64_t anhttp3_conn_emit_push_promise(int64_t conn, uint64_t push_id,
                                       const uint8_t *block, size_t block_len,
                                       uint8_t *out, size_t cap,
                                       size_t *out_len);
int64_t anhttp3_conn_emit_settings(int64_t conn, uint8_t *out, size_t cap,
                                   size_t *out_len);
int64_t anhttp3_conn_emit_qpack_enc(int64_t conn, uint8_t *out, size_t cap,
                                    size_t *out_len);
int64_t anhttp3_conn_emit_qpack_dec(int64_t conn, uint8_t *out, size_t cap,
                                    size_t *out_len);
int64_t anhttp3_conn_emit(int64_t conn, uint8_t *out, size_t cap,
                          size_t *out_len);
int64_t anhttp3_conn_send_frame(int64_t conn, uint64_t ftype,
                                const uint8_t *payload, size_t payload_len);
int64_t anhttp3_conn_send_headers(int64_t conn, const uint8_t *block,
                                  size_t block_len);
int64_t anhttp3_conn_send_data(int64_t conn, const uint8_t *data,
                               size_t data_len);

#ifdef __cplusplus
}
#endif

#endif /* ANHTTP3_H */
