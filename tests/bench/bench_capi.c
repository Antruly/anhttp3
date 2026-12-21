/* C ABI microbenchmark for libanhttp3 (not an HttpArena measurement).
 *
 * Uses the same tests/bench/bench_data.bin payloads as the four-column
 * AnLang/nghttp3 benchmark. Every call goes through the C ABI, so input
 * buffers are copied into AnLang bytes handles and results are owned handles
 * or caller-buffer copies.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "anhttp3.h"

static volatile uint64_t g_sink;

static uint64_t now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * UINT64_C(1000000000) + (uint64_t)ts.tv_nsec;
}

static uint32_t rd32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

typedef struct {
    const uint8_t *p;
    size_t n;
} Sec;

static Sec g_sec[16];
static uint32_t g_nsec;

static int load_data(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (sz < 4) { fclose(f); return -1; }
    uint8_t *buf = (uint8_t *)malloc((size_t)sz);
    if (!buf) { fclose(f); return -1; }
    if (fread(buf, 1, (size_t)sz, f) != (size_t)sz) { free(buf); fclose(f); return -1; }
    fclose(f);
    uint32_t n = rd32(buf);
    if (n > 16) { free(buf); return -1; }
    size_t off = 4;
    for (uint32_t i = 0; i < n; i++) {
        if (off + 4 > (size_t)sz) { free(buf); return -1; }
        uint32_t len = rd32(buf + off);
        off += 4;
        if (off + len > (size_t)sz) { free(buf); return -1; }
        g_sec[i].p = buf + off;
        g_sec[i].n = len;
        off += len;
    }
    g_nsec = n;
    return 0;
}

__attribute__((noinline))
static uint64_t bench_qpack_decode_browser(uint64_t iters) {
    const Sec *es = &g_sec[0], *block = &g_sec[1];
    int64_t dec = anhttp3_qpack_dec_new(4096, 100);
    if (dec <= 0) abort();
    if (anhttp3_qpack_dec_recv_encoder_stream(dec, es->p, es->n) != 0) abort();
    uint8_t dbuf[4096];
    uint64_t acc = 0;
    for (uint64_t i = 0; i < iters; i++) {
        int64_t res = anhttp3_qpack_dec_decode(dec, 0, block->p, block->n);
        if (res <= 0 || anhttp3_qpack_decode_result_status(res) != 0) abort();
        acc += anhttp3_qpack_decode_result_header_count(res);
        anhttp3_qpack_decode_result_free(res);
        size_t dn = 0;
        if (anhttp3_qpack_dec_decoder_stream(dec, dbuf, sizeof(dbuf), &dn) != 0)
            abort();
        acc += dn;
    }
    anhttp3_qpack_dec_free(dec);
    return acc;
}

__attribute__((noinline))
static uint64_t bench_qpack_decode_100(uint64_t iters) {
    const Sec *block = &g_sec[2];
    int64_t dec = anhttp3_qpack_dec_new(4096, 100);
    if (dec <= 0) abort();
    uint64_t acc = 0;
    for (uint64_t i = 0; i < iters; i++) {
        int64_t res = anhttp3_qpack_dec_decode(dec, 0, block->p, block->n);
        if (res <= 0 || anhttp3_qpack_decode_result_status(res) != 0) abort();
        acc += anhttp3_qpack_decode_result_header_count(res);
        anhttp3_qpack_decode_result_free(res);
    }
    anhttp3_qpack_dec_free(dec);
    return acc;
}

__attribute__((noinline))
static uint64_t bench_qpack_decode_100_copy(uint64_t iters) {
    const Sec *block = &g_sec[2];
    int64_t dec = anhttp3_qpack_dec_new(4096, 100);
    if (dec <= 0) abort();
    uint8_t buf[512];
    uint64_t acc = 0;
    for (uint64_t i = 0; i < iters; i++) {
        int64_t res = anhttp3_qpack_dec_decode(dec, 0, block->p, block->n);
        if (res <= 0 || anhttp3_qpack_decode_result_status(res) != 0) abort();
        size_t hc = (size_t)anhttp3_qpack_decode_result_header_count(res);
        for (size_t j = 0; j < hc; j++) {
            size_t n = 0;
            if (anhttp3_qpack_decode_result_header_name(res, j, buf, sizeof(buf),
                                                        &n) != 0) abort();
            acc += n;
            if (anhttp3_qpack_decode_result_header_value(res, j, buf, sizeof(buf),
                                                         &n) != 0) abort();
            acc += n;
        }
        anhttp3_qpack_decode_result_free(res);
    }
    anhttp3_qpack_dec_free(dec);
    return acc;
}

__attribute__((noinline))
static uint64_t bench_qpack_encode_100(uint64_t iters) {
    const Sec *body = &g_sec[6], *spans = &g_sec[7];
    size_t span_words = spans->n / 4;
    int64_t enc = anhttp3_qpack_enc_new(4096, 100);
    if (enc <= 0) abort();
    uint8_t out[65536];
    uint64_t acc = 0;
    for (uint64_t i = 0; i < iters; i++) {
        int64_t res = anhttp3_qpack_enc_encode_flat(
            enc, 0, body->p, body->n,
            (const uint32_t *)(const void *)spans->p, span_words);
        if (res <= 0 || anhttp3_qpack_encode_result_status(res) != 0) abort();
        size_t n = 0;
        if (anhttp3_qpack_encode_result_data(res, out, sizeof(out), &n) != 0)
            abort();
        if (n != anhttp3_qpack_encode_result_len(res)) abort();
        acc += n;
        anhttp3_qpack_encode_result_free(res);
    }
    anhttp3_qpack_enc_free(enc);
    return acc;
}

__attribute__((noinline))
static uint64_t bench_qpack_encoder_stream(uint64_t iters) {
    const Sec *es = &g_sec[14];
    int64_t dec = anhttp3_qpack_dec_new(4096, 100);
    if (dec <= 0) abort();
    uint64_t acc = 0;
    for (uint64_t i = 0; i < iters; i++) {
        if (anhttp3_qpack_dec_recv_encoder_stream(dec, es->p, es->n) != 0)
            abort();
        acc += es->n;
    }
    anhttp3_qpack_dec_free(dec);
    return acc;
}

__attribute__((noinline))
static uint64_t bench_huffman_decode(uint64_t iters) {
    const Sec *huff = &g_sec[3];
    uint8_t out[8192];
    uint64_t acc = 0;
    for (uint64_t i = 0; i < iters; i++) {
        size_t n = 0;
        if (anhttp3_huffman_decode(huff->p, huff->n, out, sizeof(out), &n) != 0)
            abort();
        acc += n + out[0];
    }
    return acc;
}

__attribute__((noinline))
static uint64_t bench_frame_parse_headers(uint64_t iters) {
    const Sec *hdr = &g_sec[11];
    uint64_t acc = 0;
    for (uint64_t i = 0; i < iters; i++) {
        anhttp3_frame f;
        int64_t st = anhttp3_frame_parse(hdr->p, hdr->n, &f);
        if (st != 1) abort();
        acc += f.type + f.length + f.payload_offset + f.payload_length;
    }
    return acc;
}

__attribute__((noinline))
static uint64_t bench_frame_parse_data(uint64_t iters) {
    const Sec *data = &g_sec[12];
    uint64_t acc = 0;
    for (uint64_t i = 0; i < iters; i++) {
        anhttp3_frame f;
        int64_t st = anhttp3_frame_parse(data->p, data->n, &f);
        if (st != 1) abort();
        acc += f.type + f.length + f.header_length;
    }
    return acc;
}

__attribute__((noinline))
static uint64_t bench_conn_frame_stream(uint64_t iters) {
    const Sec *settings = &g_sec[10], *fs = &g_sec[13];
    uint64_t acc = 0;
    for (uint64_t i = 0; i < iters; i++) {
        int64_t conn = anhttp3_conn_new(ANHTTP3_ROLE_SERVER, 4096, 100,
                                        UINT64_MAX);
        if (conn <= 0) abort();
        anhttp3_recv_result rr;
        if (anhttp3_conn_recv_stream(conn, 2, settings->p, settings->n, false,
                                     &rr) != 0 || rr.status != 0) abort();
        if (anhttp3_conn_recv_stream(conn, 0, fs->p, fs->n, true, &rr) != 0 ||
            rr.status != 0)
            abort();
        uint64_t ev = 0, hc = 0, db = 0;
        if (anhttp3_conn_events_drain(conn, &ev, &hc, &db) != 0) abort();
        acc += ev + hc + db;
        anhttp3_conn_free(conn);
    }
    return acc;
}

__attribute__((noinline))
static uint64_t bench_conn_submit_writev(uint64_t iters) {
    const Sec *body = &g_sec[4], *spans = &g_sec[5];
    size_t nfields = spans->n / 16;
    anhttp3_header hv[32];
    if (nfields > 32) abort();
    for (size_t i = 0; i < nfields; i++) {
        const uint8_t *s = spans->p + i * 16;
        uint32_t noff = rd32(s), nlen = rd32(s + 4);
        uint32_t voff = rd32(s + 8), vlen = rd32(s + 12);
        hv[i].name = body->p + noff;
        hv[i].name_len = nlen;
        hv[i].value = body->p + voff;
        hv[i].value_len = vlen;
    }
    uint64_t acc = 0;
    for (uint64_t i = 0; i < iters; i++) {
        int64_t conn = anhttp3_conn_new(ANHTTP3_ROLE_CLIENT, 4096, 100,
                                        UINT64_MAX);
        if (conn <= 0) abort();
        if (anhttp3_conn_submit_request(conn, 0, hv, nfields, false,
                                        UINT64_C(0x1234)) != 0)
            abort();
        anhttp3_write_result wr;
        if (anhttp3_conn_writev_stream(conn, &wr) != 0 || wr.status != 0 ||
            wr.stream_id != 0 || wr.len == 0 || !wr.data)
            abort();
        size_t n = (size_t)wr.len;
        if (anhttp3_conn_add_write_offset(conn, 0, n) != 0) abort();
        if (anhttp3_conn_add_ack_offset(conn, 0, n) != 0) abort();
        acc += n + wr.data[0];
        anhttp3_conn_free(conn);
    }
    return acc;
}

typedef struct {
    const char *name;
    const char *func;
    uint64_t (*fn)(uint64_t);
    uint64_t iters;
} Workload;

static const Workload k_workloads[] = {
    {"qpack_decode_browser", "bench_qpack_decode_browser",
     bench_qpack_decode_browser, 4000},
    {"qpack_decode_100", "bench_qpack_decode_100", bench_qpack_decode_100, 400},
    {"qpack_decode_100_copy", "bench_qpack_decode_100_copy",
     bench_qpack_decode_100_copy, 400},
    {"qpack_encode_100", "bench_qpack_encode_100", bench_qpack_encode_100, 400},
    {"qpack_encoder_stream", "bench_qpack_encoder_stream",
     bench_qpack_encoder_stream, 140},
    {"huffman_decode", "bench_huffman_decode", bench_huffman_decode, 1000},
    {"frame_parse_headers", "bench_frame_parse_headers",
     bench_frame_parse_headers, 10000},
    {"frame_parse_data", "bench_frame_parse_data", bench_frame_parse_data,
     100000},
    {"conn_frame_stream", "bench_conn_frame_stream",
     bench_conn_frame_stream, 200},
    {"conn_submit_writev", "bench_conn_submit_writev",
     bench_conn_submit_writev, 200},
};

int main(int argc, char **argv) {
    const char *path = "tests/bench/bench_data.bin";
    const char *only = NULL;
    uint64_t override_iters = 0;
    int warmup = 1;
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--only") == 0 && i + 1 < argc) {
            only = argv[++i];
        } else if (strcmp(argv[i], "--iters") == 0 && i + 1 < argc) {
            override_iters = strtoull(argv[++i], NULL, 10);
        } else if (strcmp(argv[i], "--warmup") == 0 && i + 1 < argc) {
            warmup = atoi(argv[++i]);
        } else if (argv[i][0] != '-') {
            path = argv[i];
        } else {
            fprintf(stderr, "unknown argument %s\n", argv[i]);
            return 2;
        }
    }
    if (load_data(path) != 0) {
        fprintf(stderr, "cannot load %s\n", path);
        return 2;
    }
    size_t nw = sizeof(k_workloads) / sizeof(k_workloads[0]);
    for (size_t w = 0; w < nw; w++) {
        const Workload *wl = &k_workloads[w];
        if (only && strcmp(only, wl->name) != 0) continue;
        uint64_t iters = override_iters ? override_iters : wl->iters;
        if (warmup) {
            uint64_t wi = iters / 10;
            if (wi == 0) wi = 1;
            g_sink ^= wl->fn(wi);
        }
        uint64_t t0 = now_ns();
        uint64_t acc = wl->fn(iters);
        uint64_t t1 = now_ns();
        g_sink ^= acc;
        printf("BENCH %s %llu %llu\n", wl->name, (unsigned long long)iters,
               (unsigned long long)(t1 - t0));
        fflush(stdout);
    }
    return 0;
}
