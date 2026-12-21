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
    printf("capi_c_smoke: %d checks PASS\n", checks);
    return 0;
}
