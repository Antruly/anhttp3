/* C11 smoke test for the anhttp3 C ABI shared library. */
#include "anhttp3.h"

#include <stdio.h>
#include <string.h>

static int checks = 0;

#define CHECK(cond, what)                                                    \
    do {                                                                     \
        checks++;                                                            \
        if (!(cond)) {                                                       \
            fprintf(stderr, "capi_c_smoke FAIL: %s (line %d)\n", (what),     \
                    __LINE__);                                               \
            return 1;                                                        \
        }                                                                    \
    } while (0)

int main(void) {
    uint8_t out[128];
    size_t n = 0;
    CHECK(anhttp3_abi_version() == 1, "abi version");
    CHECK(anhttp3_varint_size(63) == 1 && anhttp3_varint_size(64) == 2 &&
              anhttp3_varint_size(16384) == 4 &&
              anhttp3_varint_size(UINT64_C(1073741824)) == 8,
          "varint sizes");
    CHECK(anhttp3_varint_encode(16384, out, sizeof(out), &n) == ANHTTP3_OK &&
              n == 4 && memcmp(out, "\x80\x00\x40\x00", 4) == 0 && out[4] == 0,
          "varint encode");
    uint64_t val = 0;
    size_t used = 0;
    CHECK(anhttp3_varint_decode(out, 4, &val, &used) == ANHTTP3_OK &&
              val == 16384 && used == 4,
          "varint decode");
    CHECK(anhttp3_varint_decode(out, 3, &val, &used) == ANHTTP3_MORE &&
              val == 0 && used == 0,
          "varint incomplete");

    static const uint8_t payload[] = {'a', 'b', 'c'};
    CHECK(anhttp3_frame_build(ANHTTP3_FRAME_DATA, payload, 3, out, sizeof(out),
                              &n) == ANHTTP3_OK &&
              n == 5 && memcmp(out, "\x00\x03" "abc", 5) == 0,
          "frame build");
    anhttp3_frame f;
    CHECK(anhttp3_frame_parse(out, n, &f) == ANHTTP3_FRAME_COMPLETE &&
              f.type == ANHTTP3_FRAME_DATA && f.length == 3 &&
              f.payload_offset == 2 && f.payload_length == 3 &&
              f.header_length == 2,
          "frame parse");
    CHECK(anhttp3_frame_parse(out, 3, &f) == ANHTTP3_FRAME_INCOMPLETE,
          "frame incomplete");

    static const uint8_t settings[] = {0x01, 0x50, 0x00, 0x21, 0x21};
    CHECK(anhttp3_settings_validate(settings, sizeof(settings),
                                    ANHTTP3_ROLE_SERVER) == 0,
          "settings valid");
    static const uint8_t bad_settings[] = {0x02, 0x01};
    CHECK(anhttp3_settings_validate(bad_settings, sizeof(bad_settings),
                                    ANHTTP3_ROLE_SERVER) ==
              ANHTTP3_H3_SETTINGS_ERROR,
          "settings forbidden id");

    static const uint8_t huff_in[] = "www.example.com";
    CHECK(anhttp3_huffman_encode(huff_in, 15, out, sizeof(out), &n) ==
                  ANHTTP3_OK &&
              n == 12 &&
              memcmp(out, "\xf1\xe3\xc2\xe5\xf2\x3a\x6b\xa0\xab\x90\xf4\xff",
                     12) == 0,
          "huffman encode");
    uint8_t dec[64];
    CHECK(anhttp3_huffman_decode(out, n, dec, sizeof(dec), &used) ==
                  ANHTTP3_OK &&
              used == 15 && memcmp(dec, huff_in, 15) == 0,
          "huffman decode");
    static const uint8_t bad_huff[] = {0xff, 0xff, 0xff};
    CHECK(anhttp3_huffman_decode(bad_huff, sizeof(bad_huff), dec, sizeof(dec),
                                 &used) == ANHTTP3_ERR_HUFFMAN,
          "huffman invalid");
    CHECK(anhttp3_huffman_encode(huff_in, 15, NULL, 0, &used) ==
                  ANHTTP3_ERR_BUFFER_TOO_SMALL &&
              used == 12,
          "huffman size query");
    CHECK(anhttp3_error_name(ANHTTP3_H3_MESSAGE_ERROR, out, sizeof(out), &n) ==
                  ANHTTP3_OK &&
              n == 16 && memcmp(out, "H3_MESSAGE_ERROR", 16) == 0,
          "error name");
    /* QPACK decode B.1 */
    int64_t qdec = anhttp3_qpack_dec_new(4096, 1);
    CHECK(qdec > 0, "qpack dec new");
    static const uint8_t b1[] = {0x00, 0x00, 0x51, 0x0b, 0x2f, 0x69, 0x6e,
                                 0x64, 0x65, 0x78, 0x2e, 0x68, 0x74, 0x6d,
                                 0x6c};
    int64_t qr = anhttp3_qpack_dec_decode(qdec, 0, b1, sizeof(b1));
    CHECK(qr > 0 && anhttp3_qpack_decode_result_status(qr) ==
                       ANHTTP3_RESULT_OK &&
              anhttp3_qpack_decode_result_header_count(qr) == 1,
          "qpack decode b1");
    CHECK(anhttp3_qpack_decode_result_header_name(qr, 0, out, sizeof(out),
                                                  &n) == ANHTTP3_OK &&
              n == 5 && memcmp(out, ":path", 5) == 0,
          "qpack header name");
    CHECK(anhttp3_qpack_decode_result_header_value(qr, 0, out, sizeof(out),
                                                   &n) == ANHTTP3_OK &&
              n == 11 && memcmp(out, "/index.html", 11) == 0,
          "qpack header value");
    anhttp3_qpack_decode_result_free(qr);
    anhttp3_qpack_dec_free(qdec);

    /* QPACK encode B.1 */
    int64_t enc = anhttp3_qpack_enc_new(0, 0);
    CHECK(enc > 0, "qpack enc new");
    anhttp3_qpack_enc_set_huffman(enc, false);
    static const uint8_t qn[] = ":path";
    static const uint8_t qv[] = "/index.html";
    anhttp3_header hdr = {qn, 5, qv, 11};
    int64_t er = anhttp3_qpack_enc_encode(enc, 0, &hdr, 1);
    CHECK(er > 0 && anhttp3_qpack_encode_result_status(er) ==
                        ANHTTP3_ENCODE_OK &&
              anhttp3_qpack_encode_result_len(er) == sizeof(b1) &&
              anhttp3_qpack_encode_result_data(er, out, sizeof(out), &n) ==
                  ANHTTP3_OK &&
              n == sizeof(b1) && memcmp(out, b1, sizeof(b1)) == 0,
          "qpack encode b1");
    anhttp3_qpack_encode_result_free(er);
    anhttp3_qpack_enc_free(enc);

    /* Connection: server SETTINGS + HEADERS frame + HEADERS event */
    int64_t conn = anhttp3_conn_new(ANHTTP3_ROLE_SERVER, 4096, 10,
                                    UINT64_C(0xffffffffffffffff));
    CHECK(conn > 0 && anhttp3_conn_role(conn) == ANHTTP3_ROLE_SERVER,
          "conn new");
    static const uint8_t ctrl_settings[] = {0x00, 0x04, 0x00};
    anhttp3_recv_result rr;
    CHECK(anhttp3_conn_recv_stream(conn, 2, ctrl_settings,
                                   sizeof(ctrl_settings), false,
                                   &rr) == ANHTTP3_OK &&
              rr.status == ANHTTP3_RECV_OK && rr.consumed == 3,
          "conn recv settings");
    CHECK(anhttp3_conn_event_count(conn) == 1 &&
              anhttp3_conn_event_type(conn, 0) == ANHTTP3_EVENT_SETTINGS,
          "conn settings event");
    anhttp3_conn_event_pop(conn);

    size_t need = 0;
    CHECK(anhttp3_conn_emit_settings(conn, NULL, 0, &need) ==
                  ANHTTP3_ERR_BUFFER_TOO_SMALL &&
              need == 8,
          "conn settings size query");
    uint8_t sbuf[32];
    CHECK(anhttp3_conn_emit_settings(conn, sbuf, sizeof(sbuf), &need) ==
                  ANHTTP3_OK &&
              need == 8 &&
              memcmp(sbuf, "\x00\x04\x05\x01\x50\x00\x07\x0a", 8) ==
                  0,
          "conn emit settings");
    CHECK(anhttp3_conn_emit_settings(conn, NULL, 0, &need) == ANHTTP3_OK &&
              need == 0,
          "conn emit settings consumed");

    static const uint8_t hblk[] = {0x00, 0x00, 0xc1, 0xd1, 0xd7, 0x50, 0x0b,
                                   0x65, 0x78, 0x61, 0x6d, 0x70, 0x6c, 0x65,
                                   0x2e, 0x63, 0x6f, 0x6d};
    uint8_t hframe[64];
    CHECK(anhttp3_conn_emit_headers(conn, hblk, sizeof(hblk), hframe,
                                    sizeof(hframe), &need) == ANHTTP3_OK &&
              need == sizeof(hblk) + 2 && hframe[0] == 0x01 &&
              hframe[1] == (uint8_t)sizeof(hblk),
          "conn emit headers frame");
    CHECK(anhttp3_conn_recv_stream(conn, 0, hframe, need, false, &rr) ==
                  ANHTTP3_OK &&
              rr.status == ANHTTP3_RECV_OK,
          "conn recv headers");
    CHECK(anhttp3_conn_event_count(conn) == 1 &&
              anhttp3_conn_event_type(conn, 0) == ANHTTP3_EVENT_HEADERS &&
              anhttp3_conn_event_hdr_count(conn, 0) == 4,
          "conn headers event");
    CHECK(anhttp3_conn_event_header_name(conn, 0, 3, out, sizeof(out), &n) ==
                  ANHTTP3_OK &&
              n == 10 && memcmp(out, ":authority", 10) == 0,
          "conn event header name");
    CHECK(anhttp3_conn_event_header_value(conn, 0, 3, out, sizeof(out), &n) ==
                  ANHTTP3_OK &&
              n == 11 && memcmp(out, "example.com", 11) == 0,
          "conn event header value");
    anhttp3_conn_event_pop(conn);
    anhttp3_conn_free(conn);
    anhttp3_conn_free(0);

    /* Connection internal QPACK encoder + decoder stream */
    int64_t ienc = anhttp3_conn_new(ANHTTP3_ROLE_SERVER, 4096, 10,
                                    UINT64_C(0xffffffffffffffff));
    CHECK(ienc > 0, "conn internal enc new");
    static const uint8_t peer_settings[] = {0x00, 0x04, 0x05, 0x01, 0x50,
                                            0x00, 0x07, 0x0a};
    CHECK(anhttp3_conn_recv_stream(ienc, 2, peer_settings,
                                   sizeof(peer_settings), false, &rr) ==
                  ANHTTP3_OK &&
              rr.status == ANHTTP3_RECV_OK &&
              rr.consumed == sizeof(peer_settings),
          "conn internal settings");
    anhttp3_conn_event_pop(ienc);
    uint8_t esbuf[128];
    CHECK(anhttp3_conn_emit_qpack_enc(ienc, esbuf, sizeof(esbuf), &need) ==
                  ANHTTP3_OK &&
              need == 4 && memcmp(esbuf, "\x02\x3f\xe1\x1f", 4) == 0,
          "conn internal capacity stream");
    static const uint8_t n1[] = "x-repro";
    static const uint8_t v1[] = "value";
    CHECK(anhttp3_conn_qpack_enc_insert_literal(ienc, n1, 7, v1, 5) == 0,
          "conn internal insert literal");
    CHECK(anhttp3_conn_qpack_enc_insert_count(ienc) == 1 &&
              anhttp3_conn_qpack_enc_known_received(ienc) == 0 &&
              anhttp3_conn_qpack_enc_capacity(ienc) == 4096,
          "conn internal counts");
    CHECK(anhttp3_conn_emit_qpack_enc(ienc, esbuf, sizeof(esbuf), &need) ==
                  ANHTTP3_OK &&
              need > 0,
          "conn internal insert stream");
    static const anhttp3_header ihdr = {n1, 7, v1, 5};
    int64_t ires = anhttp3_conn_encode_headers(ienc, 0, &ihdr, 1);
    CHECK(ires > 0 &&
              anhttp3_qpack_encode_result_status(ires) ==
                  ANHTTP3_ENCODE_OK &&
              anhttp3_qpack_encode_result_len(ires) > 0,
          "conn internal encode headers");
    anhttp3_qpack_encode_result_free(ires);
    static const uint8_t dec_type_incr[] = {0x03, 0x01};
    CHECK(anhttp3_conn_recv_stream(ienc, 6, dec_type_incr,
                                   sizeof(dec_type_incr), false, &rr) ==
                  ANHTTP3_OK &&
              rr.status == ANHTTP3_RECV_OK && rr.consumed == 2 &&
              anhttp3_conn_qpack_enc_known_received(ienc) == 1,
          "conn internal decoder stream increment");
    static const uint8_t bad_incr[] = {0x01};
    CHECK(anhttp3_conn_recv_stream(ienc, 6, bad_incr, sizeof(bad_incr),
                                   false, &rr) == ANHTTP3_OK &&
              rr.status == ANHTTP3_RECV_CONN_ERROR && rr.err == 514,
          "conn internal invalid increment");
    anhttp3_conn_free(ienc);

    int64_t ienc2 = anhttp3_conn_new(ANHTTP3_ROLE_SERVER, 4096, 10,
                                     UINT64_C(0xffffffffffffffff));
    CHECK(ienc2 > 0 &&
              anhttp3_conn_recv_stream(ienc2, 2, peer_settings,
                                       sizeof(peer_settings), false, &rr) ==
                  ANHTTP3_OK &&
              anhttp3_conn_qpack_enc_insert_literal(ienc2, n1, 7, v1, 5) ==
                  0,
          "conn internal direct setup");
    anhttp3_conn_event_pop(ienc2);
    static const uint8_t raw_incr[] = {0x01};
    CHECK(anhttp3_conn_recv_decoder_stream(ienc2, raw_incr, 1, &rr) ==
                  ANHTTP3_OK &&
              rr.status == ANHTTP3_RECV_OK &&
              anhttp3_conn_qpack_enc_known_received(ienc2) == 1,
          "conn internal direct decoder stream");
    anhttp3_conn_free(ienc2);

    /* Outbound submission, zero-copy writev borrow, offsets and datagram. */
    CHECK(ANHTTP3_FRAME_PRIORITY_UPDATE == 984832 &&
              ANHTTP3_FRAME_PRIORITY_UPDATE_PUSH == 984833 &&
              ANHTTP3_FRAME_DATAGRAM == 48 &&
              ANHTTP3_EVENT_DATAGRAM == 11 &&
              ANHTTP3_EVENT_CONN_READY == 15,
          "extension constants");
    int64_t oc = anhttp3_conn_new(ANHTTP3_ROLE_CLIENT, 4096, 10,
                                  UINT64_C(0xffffffffffffffff));
    CHECK(oc > 0 && anhttp3_conn_set_lifecycle_events(oc, true) == 0 &&
              anhttp3_conn_state(oc) == ANHTTP3_CONN_INIT &&
              anhttp3_conn_set_local_setting(oc, 51, 1) == 0 &&
              anhttp3_conn_local_setting(oc, 51) == 1,
          "conn lifecycle settings");
    static const uint8_t nm[] = ":method";
    static const uint8_t nv[] = "GET";
    static const uint8_t sn[] = ":scheme";
    static const uint8_t sv[] = "https";
    static const uint8_t pn[] = ":path";
    static const uint8_t pv[] = "/";
    static const uint8_t an[] = ":authority";
    static const uint8_t av[] = "example.com";
    anhttp3_header req[4] = {
        {nm, sizeof(nm) - 1, nv, sizeof(nv) - 1},
        {sn, sizeof(sn) - 1, sv, sizeof(sv) - 1},
        {pn, sizeof(pn) - 1, pv, sizeof(pv) - 1},
        {an, sizeof(an) - 1, av, sizeof(av) - 1},
    };
    CHECK(anhttp3_conn_submit_request(oc, 0, req, 4, true,
                                      UINT64_C(0xA1)) == 0 &&
              anhttp3_conn_is_stream_writable(oc, 0) &&
              anhttp3_conn_set_stream_user_data(oc, 0, 0xB2) == 0 &&
              anhttp3_conn_get_stream_user_data(oc, 0) == 0xB2,
          "conn submit request");
    anhttp3_write_result wr;
    CHECK(anhttp3_conn_writev_stream(oc, &wr) == ANHTTP3_OK &&
              wr.status == 0 && wr.stream_id == 0 && wr.user_data == 0xB2 &&
              wr.data != NULL && wr.len > 0 && wr.data[0] == 1,
          "conn writev borrow");
    CHECK(anhttp3_conn_add_write_offset(oc, 0, wr.len) == 0 &&
              anhttp3_conn_stream_write_offset(oc, 0) == wr.len &&
              anhttp3_conn_is_stream_flushed(oc, 0) &&
              anhttp3_conn_add_ack_offset(oc, 0, wr.len) == 0 &&
              anhttp3_conn_stream_ack_offset(oc, 0) == wr.len &&
              anhttp3_conn_update_ack_offset(oc, 0, 0) == -1,
          "conn offsets");
    uint8_t dg[32];
    CHECK(anhttp3_conn_send_datagram(oc, 0, (const uint8_t *)"x", 1, dg,
                                     sizeof(dg), &n) ==
              ANHTTP3_H3_FRAME_UNEXPECTED,
          "datagram requires peer setting");
    CHECK(anhttp3_conn_submit_shutdown_notice(oc) == 0 &&
              anhttp3_conn_submit_shutdown_notice(oc) == 0,
          "shutdown notice");
    CHECK(anhttp3_conn_shutdown(oc) == 0 &&
              anhttp3_conn_shutdown_started(oc) &&
              anhttp3_conn_state(oc) == ANHTTP3_CONN_CLOSING,
          "conn shutdown");
    CHECK(anhttp3_conn_close(oc, ANHTTP3_H3_NO_ERROR) == 0 &&
              anhttp3_conn_is_closed(oc),
          "conn close");
    anhttp3_conn_free(oc);

    printf("capi_c_smoke: %d checks PASS\n", checks);
    return 0;
}
