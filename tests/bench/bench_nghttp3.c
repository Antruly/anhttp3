/* Benchmark harness using nghttp3 1.21.0 public APIs (plus the internal
 * RFC 7541 Huffman codec symbols from the same static library for the direct
 * huffman microbenchmark). */
#define _POSIX_C_SOURCE 200809L
#include <nghttp3/nghttp3.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

/* Declarations for the internal Huffman symbols present in libnghttp3.a. */
typedef struct {
  uint16_t fstate;
  uint8_t flags;
} huff_ctx;
extern void nghttp3_qpack_huffman_decode_context_init(huff_ctx *ctx);
extern ssize_t nghttp3_qpack_huffman_decode(huff_ctx *ctx, uint8_t *dest,
                                             const uint8_t *src, size_t srclen,
                                             int fin);

static uint64_t now_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

static volatile uint64_t sink;

typedef struct {
  const uint8_t *p;
  size_t len;
} Section;

static int load_file(const char *path, uint8_t **data, size_t *len) {
  FILE *f = fopen(path, "rb");
  if (!f) return -1;
  fseek(f, 0, SEEK_END);
  long n = ftell(f);
  fseek(f, 0, SEEK_SET);
  uint8_t *buf = (uint8_t *)malloc((size_t)n);
  if (!buf) { fclose(f); return -1; }
  if (fread(buf, 1, (size_t)n, f) != (size_t)n) { free(buf); fclose(f); return -1; }
  fclose(f);
  *data = buf; *len = (size_t)n;
  return 0;
}

static uint32_t rd_u32(const uint8_t *p) {
  return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) |
         ((uint32_t)p[3] << 24);
}

static void report(const char *name, uint64_t iters, uint64_t ns) {
  printf("BENCH %s %llu %llu\n", name, (unsigned long long)iters,
         (unsigned long long)ns);
  fflush(stdout);
}

/* ------------------------- QPACK decode ------------------------- */

static int decode_one(nghttp3_qpack_decoder *dec, nghttp3_qpack_stream_context *sctx,
                      const uint8_t *block, size_t blen) {
  size_t pos = 0;
  int hc = 0;
  for (;;) {
    uint8_t flags = 0;
    nghttp3_qpack_nv qnv;
    memset(&qnv, 0, sizeof(qnv));
    nghttp3_ssize n = nghttp3_qpack_decoder_read_request(
        dec, sctx, &qnv, &flags, block + pos, blen - pos, 1);
    if (n < 0) return -1;
    pos += (size_t)n;
    if (flags & NGHTTP3_QPACK_DECODE_FLAG_BLOCKED) return -1;
    if (flags & NGHTTP3_QPACK_DECODE_FLAG_EMIT) {
      hc++;
      nghttp3_rcbuf_decref(qnv.name);
      nghttp3_rcbuf_decref(qnv.value);
    }
    if (flags & NGHTTP3_QPACK_DECODE_FLAG_FINAL) break;
    if (n == 0) return -1;
  }
  uint8_t dbufmem[2048];
  nghttp3_buf db;
  memset(&db, 0, sizeof(db));
  db.begin = db.pos = db.last = dbufmem;
  db.end = dbufmem + sizeof(dbufmem);
  nghttp3_qpack_decoder_write_decoder(dec, &db);
  return hc;
}

static void bench_qpack_decode(const char *name, const Section *prep,
                               const Section *block, uint64_t iters) {
  nghttp3_qpack_decoder *dec = NULL;
  nghttp3_qpack_stream_context *sctx = NULL;
  if (nghttp3_qpack_decoder_new(&dec, 4096, 100, nghttp3_mem_default()) != 0) exit(2);
  if (prep->len) {
    nghttp3_ssize n = nghttp3_qpack_decoder_read_encoder(dec, prep->p, prep->len);
    if (n != (nghttp3_ssize)prep->len) {
      fprintf(stderr, "prep encoder stream failed: %zd\n", n);
      exit(2);
    }
  }
  if (nghttp3_qpack_stream_context_new(&sctx, 0, nghttp3_mem_default()) != 0) exit(2);
  uint64_t t0 = now_ns();
  uint64_t acc = 0;
  for (uint64_t i = 0; i < iters; i++) {
    nghttp3_qpack_stream_context_reset(sctx);
    int hc = decode_one(dec, sctx, block->p, block->len);
    if (hc < 0) { fprintf(stderr, "decode failed %s\n", name); exit(2); }
    acc += (uint64_t)hc;
  }
  uint64_t t1 = now_ns();
  sink += acc;
  report(name, iters, t1 - t0);
  nghttp3_qpack_stream_context_del(sctx);
  nghttp3_qpack_decoder_del(dec);
}

/* ------------------------- QPACK encode ------------------------- */

typedef struct {
  const unsigned char *name;
  size_t namelen;
  const unsigned char *value;
  size_t valuelen;
  uint8_t flags;
} nv_in;

static void bench_qpack_encode(const char *name, const Section *body,
                               const Section *spans, uint64_t nvlen,
                               uint64_t iters) {
  nghttp3_nv *nva = (nghttp3_nv *)calloc(nvlen, sizeof(nghttp3_nv));
  for (uint64_t i = 0; i < nvlen; i++) {
    const uint8_t *s = spans->p + i * 16;
    uint32_t noff = rd_u32(s), nlen = rd_u32(s + 4);
    uint32_t voff = rd_u32(s + 8), vlen = rd_u32(s + 12);
    nva[i].name = body->p + noff; nva[i].namelen = nlen;
    nva[i].value = body->p + voff; nva[i].valuelen = vlen;
    nva[i].flags = 0;
  }
  nghttp3_qpack_encoder *enc = NULL;
  if (nghttp3_qpack_encoder_new(&enc, 4096, nghttp3_mem_default()) != 0) exit(2);
  nghttp3_qpack_encoder_set_max_dtable_capacity(enc, 4096);
  nghttp3_qpack_encoder_set_max_blocked_streams(enc, 100);
  nghttp3_qpack_encoder_set_indexing_strat(enc, NGHTTP3_QPACK_INDEXING_STRAT_NONE);
  nghttp3_buf pbuf, rbuf, ebuf;
  nghttp3_buf_init(&pbuf); nghttp3_buf_init(&rbuf); nghttp3_buf_init(&ebuf);
  uint64_t t0 = now_ns();
  uint64_t acc = 0;
  for (uint64_t i = 0; i < iters; i++) {
    int rv = nghttp3_qpack_encoder_encode(enc, &pbuf, &rbuf, &ebuf, (int64_t)(i & 3) * 4,
                                          nva, nvlen);
    if (rv != 0) { fprintf(stderr, "encode failed %s: %d\n", name, rv); exit(2); }
    acc += (uint64_t)(nghttp3_buf_len(&pbuf) + nghttp3_buf_len(&rbuf));
    nghttp3_buf_reset(&pbuf); nghttp3_buf_reset(&rbuf); nghttp3_buf_reset(&ebuf);
  }
  uint64_t t1 = now_ns();
  sink += acc;
  report(name, iters, t1 - t0);
  nghttp3_buf_free(&ebuf, nghttp3_mem_default());
  nghttp3_buf_free(&rbuf, nghttp3_mem_default());
  nghttp3_buf_free(&pbuf, nghttp3_mem_default());
  nghttp3_qpack_encoder_del(enc);
  free(nva);
}

/* ------------------------- Huffman ------------------------- */

static void bench_huffman(const Section *enc, uint64_t iters) {
  uint8_t out[8192];
  uint64_t t0 = now_ns();
  uint64_t acc = 0;
  for (uint64_t i = 0; i < iters; i++) {
    huff_ctx ctx;
    nghttp3_qpack_huffman_decode_context_init(&ctx);
    ssize_t n = nghttp3_qpack_huffman_decode(&ctx, out, enc->p, enc->len, 1);
    if (n <= 0) { fprintf(stderr, "huffman decode failed\n"); exit(2); }
    acc += (uint64_t)n + out[0];
  }
  uint64_t t1 = now_ns();
  sink += acc;
  report("huffman_decode", iters, t1 - t0);
}

/* ------------------------- QPACK blocked stream ------------------------- */

#define POOL 512

static void bench_blocked(const Section *block, const Section *es, uint64_t iters) {
  if (iters > POOL) iters = POOL;
  nghttp3_qpack_decoder **decs = (nghttp3_qpack_decoder **)calloc(POOL, sizeof(*decs));
  nghttp3_qpack_stream_context **sctxs = (nghttp3_qpack_stream_context **)calloc(POOL, sizeof(*sctxs));
  for (uint64_t i = 0; i < iters; i++) {
    if (nghttp3_qpack_decoder_new(&decs[i], 4096, 100, nghttp3_mem_default()) != 0) exit(2);
    if (nghttp3_qpack_stream_context_new(&sctxs[i], (int64_t)i * 4, nghttp3_mem_default()) != 0) exit(2);
  }
  uint64_t t0 = now_ns();
  uint64_t acc = 0;
  for (uint64_t i = 0; i < iters; i++) {
    nghttp3_qpack_decoder *dec = decs[i];
    nghttp3_qpack_stream_context *sctx = sctxs[i];
    uint8_t flags = 0;
    nghttp3_qpack_nv qnv;
    memset(&qnv, 0, sizeof(qnv));
    nghttp3_ssize n = nghttp3_qpack_decoder_read_request(
        dec, sctx, &qnv, &flags, block->p, block->len, 1);
    if (n < 0 || !(flags & NGHTTP3_QPACK_DECODE_FLAG_BLOCKED)) {
      fprintf(stderr, "blocked phase1 failed\n"); exit(2);
    }
    size_t pos = (size_t)n;
    nghttp3_ssize nr = nghttp3_qpack_decoder_read_encoder(dec, es->p, es->len);
    if (nr != (nghttp3_ssize)es->len) { fprintf(stderr, "blocked insert failed\n"); exit(2); }
    for (;;) {
      flags = 0;
      memset(&qnv, 0, sizeof(qnv));
      n = nghttp3_qpack_decoder_read_request(dec, sctx, &qnv, &flags,
                                             block->p + pos, block->len - pos, 1);
      if (n < 0) { fprintf(stderr, "blocked resume failed\n"); exit(2); }
      pos += (size_t)n;
      if (flags & NGHTTP3_QPACK_DECODE_FLAG_EMIT) {
        acc++;
        nghttp3_rcbuf_decref(qnv.name);
        nghttp3_rcbuf_decref(qnv.value);
      }
      if (flags & NGHTTP3_QPACK_DECODE_FLAG_FINAL) break;
      if (n == 0) break;
    }
    uint8_t dbufmem[512];
    nghttp3_buf db;
    memset(&db, 0, sizeof(db));
    db.begin = db.pos = db.last = dbufmem;
    db.end = dbufmem + sizeof(dbufmem);
    nghttp3_qpack_decoder_write_decoder(dec, &db);
  }
  uint64_t t1 = now_ns();
  sink += acc;
  report("qpack_blocked_stream", iters, t1 - t0);
  for (uint64_t i = 0; i < iters; i++) {
    nghttp3_qpack_stream_context_del(sctxs[i]);
    nghttp3_qpack_decoder_del(decs[i]);
  }
  free(sctxs); free(decs);
}

/* ------------------------- QPACK encoder stream ------------------------- */

static void bench_encoder_stream(const Section *es, uint64_t iters) {
  nghttp3_qpack_decoder *dec = NULL;
  if (nghttp3_qpack_decoder_new(&dec, 4096, 100, nghttp3_mem_default()) != 0) exit(2);
  uint64_t t0 = now_ns();
  uint64_t acc = 0;
  for (uint64_t i = 0; i < iters; i++) {
    nghttp3_ssize n = nghttp3_qpack_decoder_read_encoder(dec, es->p, es->len);
    if (n != (nghttp3_ssize)es->len) { fprintf(stderr, "es failed %zd\n", n); exit(2); }
    acc += (uint64_t)n;
  }
  uint64_t t1 = now_ns();
  sink += acc;
  report("qpack_encoder_stream", iters, t1 - t0);
  nghttp3_qpack_decoder_del(dec);
}

/* ------------------------- HTTP/3 connection ------------------------- */

typedef struct {
  uint64_t headers;
  uint64_t data_bytes;
  uint64_t end_streams;
} Counts;

static int cb_recv_header(nghttp3_conn *conn, int64_t sid, int32_t token,
                          nghttp3_rcbuf *name, nghttp3_rcbuf *value,
                          uint8_t flags, void *ud, void *su) {
  (void)conn; (void)sid; (void)token; (void)name; (void)value; (void)flags; (void)su;
  ((Counts *)ud)->headers++;
  return 0;
}
static int cb_recv_data(nghttp3_conn *conn, int64_t sid, const uint8_t *data,
                        size_t datalen, void *ud, void *su) {
  (void)conn; (void)sid; (void)data; (void)su;
  ((Counts *)ud)->data_bytes += datalen;
  return 0;
}
static int cb_end_stream(nghttp3_conn *conn, int64_t sid, void *ud, void *su) {
  (void)conn; (void)sid; (void)su;
  ((Counts *)ud)->end_streams++;
  return 0;
}

static nghttp3_conn *new_server_conn(nghttp3_callbacks *cbs, Counts *counts) {
  nghttp3_settings settings;
  nghttp3_settings_default(&settings);
  settings.qpack_max_dtable_capacity = 4096;
  settings.qpack_blocked_streams = 100;
  memset(cbs, 0, sizeof(*cbs));
  cbs->recv_header = cb_recv_header;
  cbs->recv_data = cb_recv_data;
  cbs->end_stream = cb_end_stream;
  nghttp3_conn *conn = NULL;
  if (nghttp3_conn_server_new(&conn, cbs, &settings, nghttp3_mem_default(), counts) != 0)
    exit(2);
  nghttp3_conn_set_max_client_streams_bidi(conn, 1000000);
  nghttp3_conn_bind_control_stream(conn, 3);
  nghttp3_conn_bind_qpack_streams(conn, 7, 11);
  return conn;
}

static nghttp3_conn *new_client_conn(nghttp3_callbacks *cbs, Counts *counts) {
  nghttp3_settings settings;
  nghttp3_settings_default(&settings);
  settings.qpack_max_dtable_capacity = 4096;
  settings.qpack_blocked_streams = 100;
  memset(cbs, 0, sizeof(*cbs));
  cbs->recv_header = cb_recv_header;
  cbs->recv_data = cb_recv_data;
  cbs->end_stream = cb_end_stream;
  nghttp3_conn *conn = NULL;
  if (nghttp3_conn_client_new(&conn, cbs, &settings, nghttp3_mem_default(),
                              counts) != 0)
    exit(2);
  nghttp3_conn_set_max_concurrent_streams(conn, 1000000);
  nghttp3_conn_bind_control_stream(conn, 2);
  nghttp3_conn_bind_qpack_streams(conn, 6, 10);
  return conn;
}

static void feed_checked(nghttp3_conn *conn, int64_t sid, const uint8_t *p,
                         size_t len, int fin) {
  nghttp3_ssize n = nghttp3_conn_read_stream2(conn, sid, p, len, fin, 0);
  if (n < 0) {
    fprintf(stderr, "conn read failed sid=%lld err=%zd\n", (long long)sid, n);
    exit(2);
  }
}

static void bench_frame_stream(const Section *settings, const Section *fs,
                               uint64_t iters) {
  uint64_t t0 = now_ns();
  uint64_t acc = 0;
  nghttp3_callbacks cbs;
  for (uint64_t i = 0; i < iters; i++) {
    Counts counts;
    memset(&counts, 0, sizeof(counts));
    nghttp3_conn *conn = new_server_conn(&cbs, &counts);
    feed_checked(conn, 2, settings->p, settings->len, 0);
    feed_checked(conn, 0, fs->p, fs->len, 1);
    acc += counts.headers + counts.data_bytes + counts.end_streams;
    nghttp3_conn_del(conn);
  }
  uint64_t t1 = now_ns();
  sink += acc;
  report("frame_parse_stream", iters, t1 - t0);
}

static void bench_request_stream(const Section *settings, const Section *hdrs,
                                 const Section *data, uint64_t runs) {
  uint64_t t0 = now_ns();
  uint64_t acc = 0;
  nghttp3_callbacks cbs;
  for (uint64_t r = 0; r < runs; r++) {
    Counts counts;
    memset(&counts, 0, sizeof(counts));
    nghttp3_conn *conn = new_server_conn(&cbs, &counts);
    feed_checked(conn, 2, settings->p, settings->len, 0);
    for (uint64_t i = 0; i < 1000; i++) {
      int64_t sid = (int64_t)i * 4;
      feed_checked(conn, sid, hdrs->p, hdrs->len, 0);
      feed_checked(conn, sid, data->p, data->len, 1);
    }
    acc += counts.headers + counts.data_bytes + counts.end_streams;
    nghttp3_conn_del(conn);
  }
  uint64_t t1 = now_ns();
  sink += acc;
  report("request_stream", runs * 1000, t1 - t0);
}

static void bench_data_stream(const Section *settings, const Section *hdrs,
                              uint8_t *frame, size_t frame_len, size_t data_bytes,
                              uint64_t runs) {
  const size_t CHUNK = 65536;
  uint64_t t0 = now_ns();
  uint64_t acc = 0;
  nghttp3_callbacks cbs;
  for (uint64_t r = 0; r < runs; r++) {
    Counts counts;
    memset(&counts, 0, sizeof(counts));
    nghttp3_conn *conn = new_server_conn(&cbs, &counts);
    feed_checked(conn, 2, settings->p, settings->len, 0);
    feed_checked(conn, 0, hdrs->p, hdrs->len, 0);
    size_t off = 0;
    while (off < frame_len) {
      size_t take = frame_len - off < CHUNK ? frame_len - off : CHUNK;
      feed_checked(conn, 0, frame + off, take, 0);
      off += take;
    }
    acc += counts.data_bytes;
    nghttp3_conn_del(conn);
  }
  uint64_t t1 = now_ns();
  sink += acc;
  report("data_stream", runs, t1 - t0);
}


static uint64_t drain_only(nghttp3_conn *conn) {
  uint64_t acc = 0;
  for (int guard = 0; guard < 1024; guard++) {
    int64_t sid = -1;
    int fin = 0;
    nghttp3_vec vec[16];
    nghttp3_ssize nv = nghttp3_conn_writev_stream(conn, &sid, &fin, vec, 16);
    if (nv < 0) exit(2);
    if (sid == -1) break;
    size_t tot = 0;
    for (nghttp3_ssize k = 0; k < nv; k++) tot += vec[k].len;
    if (nghttp3_conn_add_write_offset(conn, sid, tot) != 0) exit(2);
    acc += tot;
  }
  return acc;
}

static void free_nva(nghttp3_nv *nva) { free(nva); }

static nghttp3_nv *build_nva(const Section *body, const Section *spans,
                             uint64_t nvlen, uint8_t flags) {
  nghttp3_nv *nva = (nghttp3_nv *)calloc(nvlen, sizeof(nghttp3_nv));
  if (!nva) exit(2);
  for (uint64_t i = 0; i < nvlen; i++) {
    const uint8_t *s = spans->p + i * 16;
    uint32_t noff = rd_u32(s), nlen = rd_u32(s + 4);
    uint32_t voff = rd_u32(s + 8), vlen = rd_u32(s + 12);
    nva[i].name = body->p + noff;
    nva[i].value = body->p + voff;
    nva[i].namelen = nlen;
    nva[i].valuelen = vlen;
    nva[i].flags = flags;
  }
  return nva;
}

static uint64_t drain_to_peer(nghttp3_conn *src, nghttp3_conn *dst) {
  uint64_t acc = 0;
  for (int guard = 0; guard < 1024; guard++) {
    int64_t sid = -1;
    int fin = 0;
    nghttp3_vec vec[16];
    nghttp3_ssize nv = nghttp3_conn_writev_stream(src, &sid, &fin, vec, 16);
    if (nv < 0) { fprintf(stderr, "writev_stream failed %zd\n", nv); exit(2); }
    if (sid == -1) break;
    size_t tot = 0;
    for (nghttp3_ssize k = 0; k < nv; k++) {
      int last_fin = (fin && k == nv - 1) ? 1 : 0;
      nghttp3_ssize r = nghttp3_conn_read_stream2(
          dst, sid, vec[k].base, vec[k].len, last_fin, 0);
      if (r < 0) {
        fprintf(stderr, "peer read failed sid=%lld r=%zd\n", (long long)sid, r);
        exit(2);
      }
      tot += vec[k].len;
    }
    if (nv == 0 && fin) {
      nghttp3_ssize r = nghttp3_conn_read_stream2(dst, sid, NULL, 0, 1, 0);
      if (r < 0) exit(2);
    }
    int rv = nghttp3_conn_add_write_offset(src, sid, tot);
    if (rv != 0) exit(2);
    acc += tot;
  }
  return acc;
}

static void bench_qpack_encode_never(const char *name, const Section *body,
                                     const Section *spans, uint64_t nvlen,
                                     uint64_t iters) {
  nghttp3_nv *nva = build_nva(body, spans, nvlen, NGHTTP3_NV_FLAG_NEVER_INDEX);
  nghttp3_qpack_encoder *enc = NULL;
  if (nghttp3_qpack_encoder_new(&enc, 4096, nghttp3_mem_default()) != 0) exit(2);
  nghttp3_qpack_encoder_set_max_dtable_capacity(enc, 4096);
  nghttp3_qpack_encoder_set_max_blocked_streams(enc, 100);
  nghttp3_qpack_encoder_set_indexing_strat(enc, NGHTTP3_QPACK_INDEXING_STRAT_NONE);
  nghttp3_buf pbuf, rbuf, ebuf;
  nghttp3_buf_init(&pbuf); nghttp3_buf_init(&rbuf); nghttp3_buf_init(&ebuf);
  uint64_t t0 = now_ns();
  uint64_t acc = 0;
  for (uint64_t i = 0; i < iters; i++) {
    int rv = nghttp3_qpack_encoder_encode(enc, &pbuf, &rbuf, &ebuf,
                                          (int64_t)(i & 3) * 4, nva, nvlen);
    if (rv != 0) { fprintf(stderr, "never encode failed %d\n", rv); exit(2); }
    acc += (uint64_t)(nghttp3_buf_len(&pbuf) + nghttp3_buf_len(&rbuf));
    nghttp3_buf_reset(&pbuf); nghttp3_buf_reset(&rbuf); nghttp3_buf_reset(&ebuf);
  }
  uint64_t t1 = now_ns();
  sink += acc;
  report(name, iters, t1 - t0);
  nghttp3_buf_free(&ebuf, nghttp3_mem_default());
  nghttp3_buf_free(&rbuf, nghttp3_mem_default());
  nghttp3_buf_free(&pbuf, nghttp3_mem_default());
  nghttp3_qpack_encoder_del(enc);
  free_nva(nva);
}

static void bench_submit_writev(const Section *body, const Section *spans,
                                uint64_t nvlen, uint64_t iters) {
  nghttp3_nv *nva = build_nva(body, spans, nvlen, 0);
  nghttp3_callbacks cbs;
  Counts counts;
  memset(&counts, 0, sizeof(counts));
  nghttp3_conn *conn = new_client_conn(&cbs, &counts);
  uint64_t t0 = now_ns();
  uint64_t acc = 0;
  for (uint64_t i = 0; i < iters; i++) {
    int64_t sid = (int64_t)i * 4;
    int rv = nghttp3_conn_submit_request(conn, sid, nva, nvlen, NULL, NULL);
    if (rv != 0) { fprintf(stderr, "submit_request failed %d\n", rv); exit(2); }
    acc += drain_only(conn);
  }
  nghttp3_conn_del(conn);
  uint64_t t1 = now_ns();
  sink += acc;
  report("submit_request_writev", iters, t1 - t0);
  free_nva(nva);
}

static void bench_submit_response(const Section *settings, const Section *hdrs,
                                  uint64_t iters) {
  nghttp3_nv resp[1];
  memset(resp, 0, sizeof(resp));
  const char *sn = ":status", *sv = "200";
  resp[0].name = (const uint8_t *)sn;
  resp[0].value = (const uint8_t *)sv;
  resp[0].namelen = 7;
  resp[0].valuelen = 3;
  nghttp3_callbacks cbs;
  Counts counts;
  memset(&counts, 0, sizeof(counts));
  nghttp3_conn *conn = new_server_conn(&cbs, &counts);
  feed_checked(conn, 2, settings->p, settings->len, 0);
  uint64_t t0 = now_ns();
  uint64_t acc = 0;
  for (uint64_t i = 0; i < iters; i++) {
    int64_t sid = (int64_t)i * 4;
    feed_checked(conn, sid, hdrs->p, hdrs->len, 0);
    int rv = nghttp3_conn_submit_response(conn, sid, resp, 1, NULL);
    if (rv != 0) { fprintf(stderr, "submit_response failed %d\n", rv); exit(2); }
    acc += drain_only(conn);
  }
  nghttp3_conn_del(conn);
  uint64_t t1 = now_ns();
  sink += acc;
  report("submit_response_writev", iters, t1 - t0);
}

static void bench_shutdown_drain(uint64_t iters) {
  nghttp3_callbacks cbs;
  uint64_t t0 = now_ns();
  uint64_t acc = 0;
  for (uint64_t i = 0; i < iters; i++) {
    Counts counts;
    memset(&counts, 0, sizeof(counts));
    nghttp3_conn *conn = new_server_conn(&cbs, &counts);
    if (nghttp3_conn_submit_shutdown_notice(conn) != 0) exit(2);
    if (nghttp3_conn_shutdown(conn) != 0) exit(2);
    int64_t sid = -1;
    int fin = 0;
    for (int guard = 0; guard < 1024; guard++) {
      nghttp3_vec vec[16];
      nghttp3_ssize nv = nghttp3_conn_writev_stream(conn, &sid, &fin, vec, 16);
      if (nv < 0) exit(2);
      if (sid == -1) break;
      size_t tot = 0;
      for (nghttp3_ssize k = 0; k < nv; k++) tot += vec[k].len;
      if (nghttp3_conn_add_write_offset(conn, sid, tot) != 0) exit(2);
      acc += tot;
    }
    if (!nghttp3_conn_is_drained(conn)) {
      fprintf(stderr, "nghttp3 not drained after shutdown\n");
      exit(2);
    }
    nghttp3_conn_del(conn);
  }
  uint64_t t1 = now_ns();
  sink += acc;
  report("graceful_shutdown_drain", iters, t1 - t0);
}

static void bench_full_roundtrip(const Section *body, const Section *spans,
                                 uint64_t nvlen, uint64_t iters) {
  nghttp3_nv *req = build_nva(body, spans, nvlen, 0);
  nghttp3_nv resp[1];
  memset(resp, 0, sizeof(resp));
  const char *sn = ":status", *sv = "200";
  resp[0].name = (const uint8_t *)sn;
  resp[0].value = (const uint8_t *)sv;
  resp[0].namelen = 7;
  resp[0].valuelen = 3;
  nghttp3_callbacks cbs;
  uint64_t t0 = now_ns();
  uint64_t acc = 0;
  for (uint64_t i = 0; i < iters; i++) {
    Counts cc, sc;
    memset(&cc, 0, sizeof(cc));
    memset(&sc, 0, sizeof(sc));
    nghttp3_conn *cli = new_client_conn(&cbs, &cc);
    nghttp3_conn *srv = new_server_conn(&cbs, &sc);
    int rv = nghttp3_conn_submit_request(cli, 0, req, nvlen, NULL, NULL);
    if (rv != 0) { fprintf(stderr, "rt submit req %d\n", rv); exit(2); }
    uint64_t b1 = drain_to_peer(cli, srv);
    rv = nghttp3_conn_submit_response(srv, 0, resp, 1, NULL);
    if (rv != 0) { fprintf(stderr, "rt submit resp %d\n", rv); exit(2); }
    uint64_t b2 = drain_to_peer(srv, cli);
    acc += b1 + b2 + sc.headers + sc.end_streams + cc.headers + cc.end_streams;
    nghttp3_conn_del(cli);
    nghttp3_conn_del(srv);
  }
  uint64_t t1 = now_ns();
  sink += acc;
  report("full_request_roundtrip", iters, t1 - t0);
  free_nva(req);
}

int main(int argc, char **argv) {
  const char *path = argc > 1 ? argv[1] : "tests/bench/bench_data.bin";
  uint8_t *raw = NULL;
  size_t rawlen = 0;
  if (load_file(path, &raw, &rawlen) != 0) {
    fprintf(stderr, "cannot read %s\n", path);
    return 2;
  }
  if (rawlen < 4) return 2;
  uint32_t nsec = rd_u32(raw);
  Section sec[32];
  size_t pos = 4;
  if (nsec > 32) return 2;
  for (uint32_t i = 0; i < nsec; i++) {
    if (pos + 4 > rawlen) return 2;
    uint32_t len = rd_u32(raw + pos);
    pos += 4;
    if (pos + len > rawlen) return 2;
    sec[i].p = raw + pos;
    sec[i].len = len;
    pos += len;
  }

  bench_qpack_decode("qpack_decode_browser", &sec[0], &sec[1], 4000);
  bench_qpack_decode("qpack_decode_100", &(Section){NULL, 0}, &sec[2], 400);
  bench_qpack_encode("qpack_encode_browser", &sec[4], &sec[5], 15, 4000);
  bench_qpack_encode("qpack_encode_100", &sec[6], &sec[7], 100, 400);
  bench_huffman(&sec[3], 1000);
  bench_blocked(&sec[8], &sec[9], 512);
  bench_encoder_stream(&sec[14], 140);
  bench_frame_stream(&sec[10], &sec[13], 200);
  bench_request_stream(&sec[10], &sec[11], &sec[12], 5);
  /* 16 MiB DATA stream frame */
  size_t DATA_BYTES = 16u * 1024 * 1024;
  uint8_t hd[16];
  size_t hn = 0;
  hd[hn++] = 0x00; /* DATA type */
  if (DATA_BYTES < 16384) { hd[hn++] = (uint8_t)(0x40 | (DATA_BYTES >> 8)); hd[hn++] = (uint8_t)DATA_BYTES; }
  else if (DATA_BYTES < (1u << 30)) {
    hd[hn++] = (uint8_t)(0x80 | (DATA_BYTES >> 24));
    hd[hn++] = (uint8_t)(DATA_BYTES >> 16);
    hd[hn++] = (uint8_t)(DATA_BYTES >> 8);
    hd[hn++] = (uint8_t)DATA_BYTES;
  }
  size_t frame_len = hn + DATA_BYTES;
  uint8_t *frame = (uint8_t *)malloc(frame_len);
  if (!frame) return 2;
  memcpy(frame, hd, hn);
  memset(frame + hn, 0x5a, DATA_BYTES);
  bench_data_stream(&sec[10], &sec[11], frame, frame_len, DATA_BYTES, 4);
  free(frame);
  bench_qpack_decode("qpack_decode_never_index", &(Section){NULL, 0}, &sec[15], 400);
  bench_qpack_encode_never("qpack_encode_never_index", &sec[6], &sec[7], 100, 400);
  bench_submit_writev(&sec[4], &sec[5], 15, 200);
  bench_submit_response(&sec[10], &sec[11], 200);
  bench_shutdown_drain(500);
  bench_full_roundtrip(&sec[4], &sec[5], 15, 100);
  free(raw);
  return 0;
}
