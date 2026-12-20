/* Differential oracle for anhttp3. Links against the local nghttp3 static
 * library and exposes a line protocol mirroring the anhttp3 test CLIs.
 * Only nghttp3 public APIs are used. */
#include <nghttp3/nghttp3.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_OBJ 64
#define MAX_FIELDS 1024

static int hexval(int c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return 0;
}

static uint8_t *hex_decode(const char *s, size_t *plen) {
  if (strcmp(s, "-") == 0 || s[0] == '\0') {
    *plen = 0;
    return (uint8_t *)malloc(1);
  }
  size_t n = strlen(s) / 2;
  uint8_t *out = (uint8_t *)malloc(n ? n : 1);
  for (size_t i = 0; i < n; i++) {
    out[i] = (uint8_t)((hexval(s[2 * i]) << 4) | hexval(s[2 * i + 1]));
  }
  *plen = n;
  return out;
}

static void print_hex(const uint8_t *p, size_t len) {
  static const char *d = "0123456789abcdef";
  for (size_t i = 0; i < len; i++) {
    putchar(d[p[i] >> 4]);
    putchar(d[p[i] & 15]);
  }
}

static void print_hex_str(const char *p, size_t len) {
  static const char *d = "0123456789abcdef";
  for (size_t i = 0; i < len; i++) {
    unsigned char c = (unsigned char)p[i];
    putchar(d[c >> 4]);
    putchar(d[c & 15]);
  }
}

static void map_err(int rv, int *status, uint64_t *code) {
  *status = 1;
  *code = 258; /* H3_INTERNAL_ERROR */
  switch (rv) {
  case NGHTTP3_ERR_MALFORMED_HTTP_HEADER:
  case NGHTTP3_ERR_MALFORMED_HTTP_MESSAGING:
    *status = 2; *code = 0x10e; break;
  case NGHTTP3_ERR_MAX_FIELD_SECTION_SIZE_EXCEEDED:
  case NGHTTP3_ERR_QPACK_HEADER_TOO_LARGE:
    *status = 2; *code = 0x107; break;
  case NGHTTP3_ERR_QPACK_DECOMPRESSION_FAILED:
    *code = 0x200; break;
  case NGHTTP3_ERR_QPACK_ENCODER_STREAM_ERROR:
    *code = 0x201; break;
  case NGHTTP3_ERR_QPACK_DECODER_STREAM_ERROR:
  case NGHTTP3_ERR_QPACK_FATAL:
    *code = 0x202; break;
  case NGHTTP3_ERR_H3_FRAME_UNEXPECTED: *code = 0x105; break;
  case NGHTTP3_ERR_H3_FRAME_ERROR: *code = 0x106; break;
  case NGHTTP3_ERR_H3_MISSING_SETTINGS: *code = 0x10a; break;
  case NGHTTP3_ERR_H3_INTERNAL_ERROR: *code = 0x102; break;
  case NGHTTP3_ERR_H3_CLOSED_CRITICAL_STREAM: *code = 0x104; break;
  case NGHTTP3_ERR_H3_GENERAL_PROTOCOL_ERROR: *code = 0x101; break;
  case NGHTTP3_ERR_H3_ID_ERROR: *code = 0x108; break;
  case NGHTTP3_ERR_H3_SETTINGS_ERROR: *code = 0x109; break;
  case NGHTTP3_ERR_H3_STREAM_CREATION_ERROR: *code = 0x103; break;
  case NGHTTP3_ERR_H3_EXCESSIVE_LOAD: *code = 0x107; break;
  default: break;
  }
}

/* -------------------------- QPACK decoder -------------------------- */

typedef struct {
  int used;
  int64_t sid;
  nghttp3_qpack_stream_context *sctx;
  uint8_t *rem;
  size_t remlen;
} BlockedS;

typedef struct {
  nghttp3_qpack_decoder *dec;
  BlockedS blocked[64];
  uint8_t *es_rem;
  size_t es_remlen;
} QDec;

static void qdec_free(QDec *d) {
  if (!d) return;
  for (int i = 0; i < 64; i++) {
    if (d->blocked[i].sctx) {
      nghttp3_qpack_stream_context_del(d->blocked[i].sctx);
    }
    free(d->blocked[i].rem);
  }
  free(d->es_rem);
  nghttp3_qpack_decoder_del(d->dec);
  free(d);
}

typedef struct {
  char *buf;
  size_t len;
  size_t cap;
  int count;
} FieldOut;

static void fo_append(FieldOut *fo, const char *s, size_t n) {
  if (fo->len + n + 1 > fo->cap) {
    size_t nc = fo->cap ? fo->cap * 2 : 256;
    while (nc < fo->len + n + 1) nc *= 2;
    fo->buf = (char *)realloc(fo->buf, nc);
    fo->cap = nc;
  }
  memcpy(fo->buf + fo->len, s, n);
  fo->len += n;
  fo->buf[fo->len] = 0;
}

static void fo_append_hex(FieldOut *fo, const uint8_t *p, size_t len) {
  static const char *d = "0123456789abcdef";
  if (len == 0) { fo_append(fo, "-", 1); return; }
  char tmp[2];
  for (size_t i = 0; i < len; i++) {
    tmp[0] = d[p[i] >> 4]; tmp[1] = d[p[i] & 15];
    fo_append(fo, tmp, 2);
  }
}

/* returns 0 ok, 1 blocked, 2 error (err in *perr) */
static int qdec_loop(QDec *d, nghttp3_qpack_stream_context *sctx,
                     const uint8_t *buf, size_t len, size_t *ppos,
                     FieldOut *fo, uint64_t *perr) {
  size_t pos = *ppos;
  for (;;) {
    uint8_t flags = 0;
    nghttp3_qpack_nv qnv;
    memset(&qnv, 0, sizeof(qnv));
    nghttp3_ssize n = nghttp3_qpack_decoder_read_request(
        d->dec, sctx, &qnv, &flags, buf + pos, len - pos, 1);
    if (n < 0) {
      *perr = (uint64_t)(-n);
      int st; map_err((int)n, &st, perr);
      *ppos = pos;
      return 2;
    }
    pos += (size_t)n;
    if (flags & NGHTTP3_QPACK_DECODE_FLAG_BLOCKED) {
      *ppos = pos;
      return 1;
    }
    if (flags & NGHTTP3_QPACK_DECODE_FLAG_EMIT) {
      nghttp3_vec nm = nghttp3_rcbuf_get_buf(qnv.name);
      nghttp3_vec vl = nghttp3_rcbuf_get_buf(qnv.value);
      fo_append(fo, " ", 1);
      fo_append_hex(fo, nm.base, nm.len);
      fo_append(fo, ":", 1);
      fo_append_hex(fo, vl.base, vl.len);
      fo->count++;
      nghttp3_rcbuf_decref(qnv.name);
      nghttp3_rcbuf_decref(qnv.value);
    }
    if (flags & NGHTTP3_QPACK_DECODE_FLAG_FINAL) {
      *ppos = pos;
      return 0;
    }
    if (n == 0) {
      /* Should not happen for valid input; treat as decompression failure. */
      *perr = 0x200;
      *ppos = pos;
      return 2;
    }
  }
}

static void cmd_qdec_new(int slot, int objs_ty[], void *objs[], const char *t2,
                         const char *t3) {
  (void)objs_ty;
  size_t cap = strtoull(t2, NULL, 10);
  size_t blk = strtoull(t3, NULL, 10);
  QDec *d = (QDec *)calloc(1, sizeof(QDec));
  if (nghttp3_qpack_decoder_new(&d->dec, cap, blk, nghttp3_mem_default()) != 0) {
    free(d);
    printf("ERR\n");
    return;
  }
  objs[slot] = d;
  printf("OK\n");
}

static void cmd_qdec_es(QDec *d, const char *hex) {
  size_t len;
  uint8_t *chunk = hex_decode(hex, &len);
  size_t total = d->es_remlen + len;
  uint8_t *buf = (uint8_t *)malloc(total ? total : 1);
  if (d->es_remlen) memcpy(buf, d->es_rem, d->es_remlen);
  if (len) memcpy(buf + d->es_remlen, chunk, len);
  free(chunk);
  nghttp3_ssize n = nghttp3_qpack_decoder_read_encoder(d->dec, buf, total);
  if (n < 0) {
    int st; uint64_t code; map_err((int)n, &st, &code);
    free(d->es_rem); d->es_rem = NULL; d->es_remlen = 0;
    free(buf);
    printf("ERR %llu\n", (unsigned long long)code);
    return;
  }
  size_t consumed = (size_t)n;
  free(d->es_rem);
  d->es_remlen = total - consumed;
  if (d->es_remlen) {
    d->es_rem = (uint8_t *)malloc(d->es_remlen);
    memcpy(d->es_rem, buf + consumed, d->es_remlen);
  } else {
    d->es_rem = NULL;
  }
  free(buf);
  printf("OK %llu\n", (unsigned long long)nghttp3_qpack_decoder_get_icnt(d->dec));
}

static void cmd_qdec_enc(QDec *d, int64_t sid, const char *hex) {
  size_t len;
  uint8_t *buf = hex_decode(hex, &len);
  nghttp3_qpack_stream_context *sctx = NULL;
  if (nghttp3_qpack_stream_context_new(&sctx, sid, nghttp3_mem_default()) != 0) {
    free(buf); printf("ERR 258\n"); return;
  }
  FieldOut fo = {0};
  size_t pos = 0;
  uint64_t err = 0;
  int r = qdec_loop(d, sctx, buf, len, &pos, &fo, &err);
  if (r == 0) {
    uint64_t ric = nghttp3_qpack_stream_context_get_ricnt2(sctx);
    printf("OK %llu %d%s\n", (unsigned long long)ric, fo.count, fo.buf ? fo.buf : "");
    nghttp3_qpack_stream_context_del(sctx);
  } else if (r == 1) {
    uint64_t ric = nghttp3_qpack_stream_context_get_ricnt2(sctx);
    /* store pending context and remaining bytes */
    int slot = -1;
    for (int i = 0; i < 64; i++) {
      if (d->blocked[i].used && d->blocked[i].sid == sid) { slot = i; break; }
    }
    if (slot < 0) {
      for (int i = 0; i < 64; i++) {
        if (!d->blocked[i].sctx) { slot = i; break; }
      }
    }
    if (slot < 0) slot = 0;
    if (d->blocked[slot].sctx) nghttp3_qpack_stream_context_del(d->blocked[slot].sctx);
    free(d->blocked[slot].rem);
    d->blocked[slot].used = 1;
    d->blocked[slot].sid = sid;
    d->blocked[slot].sctx = sctx;
    d->blocked[slot].remlen = len - pos;
    d->blocked[slot].rem = (uint8_t *)malloc(d->blocked[slot].remlen + 1);
    if (d->blocked[slot].remlen) memcpy(d->blocked[slot].rem, buf + pos, len - pos);
    printf("BLOCK %llu\n", (unsigned long long)ric);
  } else {
    printf("ERR %llu\n", (unsigned long long)(err >= 0x100 ? err : 0x200));
    nghttp3_qpack_stream_context_del(sctx);
  }
  free(fo.buf);
  free(buf);
}

static void cmd_qdec_resume(QDec *d, int64_t sid) {
  int slot = -1;
  for (int i = 0; i < 64; i++) {
    if (d->blocked[i].used && d->blocked[i].sid == sid) { slot = i; break; }
  }
  if (slot < 0) { printf("ERR 0\n"); return; }
  FieldOut fo = {0};
  size_t pos = 0;
  uint64_t err = 0;
  BlockedS *bs = &d->blocked[slot];
  int r = qdec_loop(d, bs->sctx, bs->rem, bs->remlen, &pos, &fo, &err);
  if (r == 0) {
    uint64_t ric = nghttp3_qpack_stream_context_get_ricnt2(bs->sctx);
    printf("OK %llu %d%s\n", (unsigned long long)ric, fo.count, fo.buf ? fo.buf : "");
    nghttp3_qpack_stream_context_del(bs->sctx);
    free(bs->rem);
    memset(bs, 0, sizeof(*bs));
  } else if (r == 1) {
    uint64_t ric = nghttp3_qpack_stream_context_get_ricnt2(bs->sctx);
    if (pos > 0) {
      memmove(bs->rem, bs->rem + pos, bs->remlen - pos);
      bs->remlen -= pos;
    }
    printf("BLOCK %llu\n", (unsigned long long)ric);
  } else {
    printf("ERR %llu\n", (unsigned long long)(err >= 0x100 ? err : 0x200));
    nghttp3_qpack_stream_context_del(bs->sctx);
    free(bs->rem);
    memset(bs, 0, sizeof(*bs));
  }
  free(fo.buf);
}

static void cmd_qdec_ds(QDec *d) {
  size_t len = nghttp3_qpack_decoder_get_decoder_streamlen2(d->dec);
  uint8_t *buf = (uint8_t *)malloc(len + 1);
  nghttp3_buf b;
  memset(&b, 0, sizeof(b));
  b.begin = b.pos = b.last = buf;
  b.end = buf + len;
  if (len) nghttp3_qpack_decoder_write_decoder(d->dec, &b);
  printf("OK ");
  print_hex(buf, (size_t)(b.last - buf));
  printf("\n");
  free(buf);
}

/* -------------------------- QPACK encoder -------------------------- */

typedef struct {
  nghttp3_qpack_encoder *enc;
  nghttp3_buf ebuf;
  uint8_t *ds_rem;
  size_t ds_remlen;
} QEnc;

static void qenc_free(QEnc *e) {
  if (!e) return;
  free(e->ds_rem);
  nghttp3_qpack_encoder_del(e->enc);
  nghttp3_buf_free(&e->ebuf, nghttp3_mem_default());
  free(e);
}

static void cmd_qenc_new(int slot, void *objs[], const char *t2, const char *t3) {
  size_t cap = strtoull(t2, NULL, 10);
  size_t blk = strtoull(t3, NULL, 10);
  QEnc *e = (QEnc *)calloc(1, sizeof(QEnc));
  if (nghttp3_qpack_encoder_new(&e->enc, cap, nghttp3_mem_default()) != 0) {
    free(e); printf("ERR\n"); return;
  }
  nghttp3_qpack_encoder_set_max_dtable_capacity(e->enc, cap);
  nghttp3_qpack_encoder_set_max_blocked_streams(e->enc, blk);
  nghttp3_buf_init(&e->ebuf);
  objs[slot] = e;
  printf("OK\n");
}

static void cmd_qenc_enc(QEnc *e, int64_t sid, int argc, char **argv, int first) {
  int nh = atoi(argv[first]);
  nghttp3_nv *nva = (nghttp3_nv *)calloc(nh ? nh : 1, sizeof(nghttp3_nv));
  uint8_t **allocs = (uint8_t **)calloc((nh ? nh : 1) * 2, sizeof(uint8_t *));
  for (int i = 0; i < nh; i++) {
    size_t nl, vl;
    uint8_t *nm = hex_decode(argv[first + 1 + 2 * i], &nl);
    uint8_t *vlp = hex_decode(argv[first + 2 + 2 * i], &vl);
    nva[i].name = nm; nva[i].namelen = nl;
    nva[i].value = vlp; nva[i].valuelen = vl;
    nva[i].flags = 0;
    allocs[2 * i] = nm; allocs[2 * i + 1] = vlp;
  }
  nghttp3_buf pbuf, rbuf;
  nghttp3_buf_init(&pbuf); nghttp3_buf_init(&rbuf);
  int rv = nghttp3_qpack_encoder_encode(e->enc, &pbuf, &rbuf, &e->ebuf, sid, nva, nh);
  if (rv != 0) {
    printf("ERR %d\n", rv);
  } else {
    printf("OK ");
    print_hex(pbuf.pos, nghttp3_buf_len(&pbuf));
    print_hex(rbuf.pos, nghttp3_buf_len(&rbuf));
    printf("\n");
  }
  nghttp3_buf_free(&pbuf, nghttp3_mem_default());
  nghttp3_buf_free(&rbuf, nghttp3_mem_default());
  for (int i = 0; i < nh * 2; i++) free(allocs[i]);
  free(allocs); free(nva);
}

static void cmd_qenc_stream(QEnc *e) {
  printf("OK ");
  print_hex(e->ebuf.pos, nghttp3_buf_len(&e->ebuf));
  printf("\n");
  nghttp3_buf_reset(&e->ebuf);
}

static void cmd_qenc_dec(QEnc *e, const char *hex) {
  size_t len;
  uint8_t *chunk = hex_decode(hex, &len);
  size_t total = e->ds_remlen + len;
  uint8_t *buf = (uint8_t *)malloc(total ? total : 1);
  if (e->ds_remlen) memcpy(buf, e->ds_rem, e->ds_remlen);
  if (len) memcpy(buf + e->ds_remlen, chunk, len);
  free(chunk);
  nghttp3_ssize n = nghttp3_qpack_encoder_read_decoder(e->enc, buf, total);
  if (n < 0) {
    int st; uint64_t code; map_err((int)n, &st, &code);
    free(e->ds_rem); e->ds_rem = NULL; e->ds_remlen = 0;
    free(buf);
    printf("ERR %llu\n", (unsigned long long)code);
    return;
  }
  size_t consumed = (size_t)n;
  free(e->ds_rem);
  e->ds_remlen = total - consumed;
  if (e->ds_remlen) {
    e->ds_rem = (uint8_t *)malloc(e->ds_remlen);
    memcpy(e->ds_rem, buf + consumed, e->ds_remlen);
  } else {
    e->ds_rem = NULL;
  }
  free(buf);
  printf("OK\n");
}

/* -------------------------- HTTP/3 connection -------------------------- */

typedef struct {
  char *nh;
  char *vh;
} FieldPair;

typedef struct {
  nghttp3_conn *conn;
  int role;
  int dead;
  uint64_t dead_code;
  struct {
    int64_t sid;
    int head;
    int connect;
    int submitted;
  } streams[512];
  int nstreams;
  int in_trailers;
  int hcount;
  FieldPair fields[MAX_FIELDS];
  char status[8];
  int status_len;
} CObj;

static void fields_clear(CObj *o) {
  for (int i = 0; i < o->hcount; i++) {
    free(o->fields[i].nh);
    free(o->fields[i].vh);
  }
  o->hcount = 0;
}

static char *to_hex_alloc(const uint8_t *p, size_t len) {
  static const char *d = "0123456789abcdef";
  char *out = (char *)malloc(len * 2 + 2);
  if (len == 0) { strcpy(out, "-"); return out; }
  for (size_t i = 0; i < len; i++) {
    out[2 * i] = d[p[i] >> 4];
    out[2 * i + 1] = d[p[i] & 15];
  }
  out[2 * len] = 0;
  return out;
}

static int cb_begin_headers(nghttp3_conn *conn, int64_t sid, void *ud, void *su) {
  (void)conn; (void)sid; (void)su;
  CObj *o = (CObj *)ud;
  fields_clear(o);
  o->in_trailers = 0;
  o->status_len = 0;
  return 0;
}
static int cb_begin_trailers(nghttp3_conn *conn, int64_t sid, void *ud, void *su) {
  (void)conn; (void)sid; (void)su;
  CObj *o = (CObj *)ud;
  fields_clear(o);
  o->in_trailers = 1;
  o->status_len = 0;
  return 0;
}
static int cb_recv_header(nghttp3_conn *conn, int64_t sid, int32_t token,
                          nghttp3_rcbuf *name, nghttp3_rcbuf *value, uint8_t flags,
                          void *ud, void *su) {
  (void)conn; (void)sid; (void)token; (void)flags; (void)su;
  CObj *o = (CObj *)ud;
  if (o->hcount >= MAX_FIELDS) return 0;
  nghttp3_vec nm = nghttp3_rcbuf_get_buf(name);
  nghttp3_vec vl = nghttp3_rcbuf_get_buf(value);
  o->fields[o->hcount].nh = to_hex_alloc(nm.base, nm.len);
  o->fields[o->hcount].vh = to_hex_alloc(vl.base, vl.len);
  if (nm.len == 7 && memcmp(nm.base, ":status", 7) == 0 && vl.len == 3) {
    memcpy(o->status, vl.base, 3);
    o->status_len = 3;
  }
  o->hcount++;
  return 0;
}
static int cb_end_headers(nghttp3_conn *conn, int64_t sid, int fin, void *ud, void *su) {
  (void)conn; (void)fin; (void)su;
  CObj *o = (CObj *)ud;
  int flags = o->in_trailers ? 1 : ((o->status_len == 3 && o->status[0] == '1') ? 8 : 0);
  printf("EV H %lld %d %d", (long long)sid, flags, o->hcount);
  for (int i = 0; i < o->hcount; i++) {
    printf(" %s:%s", o->fields[i].nh, o->fields[i].vh);
  }
  printf("\n");
  fields_clear(o);
  return 0;
}
static int cb_end_trailers(nghttp3_conn *conn, int64_t sid, int fin, void *ud, void *su) {
  return cb_end_headers(conn, sid, fin, ud, su);
}
static int cb_recv_data(nghttp3_conn *conn, int64_t sid, const uint8_t *data,
                        size_t datalen, void *ud, void *su) {
  (void)conn; (void)ud; (void)su;
  printf("EV D %lld ", (long long)sid);
  print_hex(data, datalen);
  printf("\n");
  return 0;
}
static int cb_end_stream(nghttp3_conn *conn, int64_t sid, void *ud, void *su) {
  (void)conn; (void)ud; (void)su;
  printf("EV E %lld\n", (long long)sid);
  return 0;
}
static int cb_shutdown(nghttp3_conn *conn, int64_t id, void *ud) {
  (void)conn; (void)ud;
  printf("EV G %lld\n", (long long)id);
  return 0;
}
static int cb_recv_settings2(nghttp3_conn *conn, const nghttp3_proto_settings *s, void *ud) {
  (void)conn; (void)s; (void)ud;
  printf("EV S\n");
  return 0;
}

static void conn_free(CObj *o) {
  if (!o) return;
  fields_clear(o);
  nghttp3_conn_del(o->conn);
  free(o);
}

static void cmd_conn_new(int slot, void *objs[], const char *t2, const char *t3,
                         const char *t4, const char *t5) {
  int role = atoi(t2);
  size_t cap = strtoull(t3, NULL, 10);
  size_t blk = strtoull(t4, NULL, 10);
  uint64_t mfs = strtoull(t5, NULL, 10);
  if (mfs > ((1ULL << 62) - 1)) mfs = (1ULL << 62) - 1;
  nghttp3_settings settings;
  nghttp3_settings_default(&settings);
  settings.qpack_max_dtable_capacity = cap;
  settings.qpack_blocked_streams = blk;
  settings.max_field_section_size = mfs;
  nghttp3_callbacks callbacks;
  memset(&callbacks, 0, sizeof(callbacks));
  callbacks.begin_headers = cb_begin_headers;
  callbacks.recv_header = cb_recv_header;
  callbacks.end_headers = cb_end_headers;
  callbacks.begin_trailers = cb_begin_trailers;
  callbacks.recv_trailer = cb_recv_header;
  callbacks.end_trailers = cb_end_trailers;
  callbacks.recv_data = cb_recv_data;
  callbacks.end_stream = cb_end_stream;
  callbacks.shutdown = cb_shutdown;
  callbacks.recv_settings2 = cb_recv_settings2;
  CObj *o = (CObj *)calloc(1, sizeof(CObj));
  o->role = role;
  int rv = role == 0
    ? nghttp3_conn_client_new(&o->conn, &callbacks, &settings, nghttp3_mem_default(), o)
    : nghttp3_conn_server_new(&o->conn, &callbacks, &settings, nghttp3_mem_default(), o);
  if (rv != 0) { free(o); printf("ERR\n"); return; }
  if (role == 1) nghttp3_conn_set_max_client_streams_bidi(o->conn, 1000000);
  nghttp3_conn_bind_control_stream(o->conn, role == 1 ? 3 : 2);
  nghttp3_conn_bind_qpack_streams(o->conn, role == 1 ? 7 : 6, role == 1 ? 11 : 10);
  objs[slot] = o;
  printf("OK\n");
}

static int cobj_stream_idx(CObj *o, int64_t sid, int create) {
  for (int i = 0; i < o->nstreams; i++) {
    if (o->streams[i].sid == sid) return i;
  }
  if (!create || o->nstreams >= 512) return -1;
  int i = o->nstreams++;
  o->streams[i].sid = sid;
  o->streams[i].head = 0;
  o->streams[i].connect = 0;
  o->streams[i].submitted = 0;
  return i;
}

static void cobj_submit(CObj *o, int64_t sid) {
  int idx = cobj_stream_idx(o, sid, 1);
  if (idx < 0 || o->streams[idx].submitted) return;
  static const char *g_method = "GET";
  static const char *h_method = "HEAD";
  static const char *c_method = "CONNECT";
  const char *meth = o->streams[idx].head ? h_method :
                     (o->streams[idx].connect ? c_method : g_method);
  nghttp3_nv nva[4];
  memset(nva, 0, sizeof(nva));
  nva[0].name = (const uint8_t *)":method"; nva[0].namelen = 7;
  nva[0].value = (const uint8_t *)meth; nva[0].valuelen = strlen(meth);
  nva[1].name = (const uint8_t *)":scheme"; nva[1].namelen = 7;
  nva[1].value = (const uint8_t *)"https"; nva[1].valuelen = 5;
  nva[2].name = (const uint8_t *)":path"; nva[2].namelen = 5;
  nva[2].value = (const uint8_t *)"/"; nva[2].valuelen = 1;
  nva[3].name = (const uint8_t *)":authority"; nva[3].namelen = 10;
  nva[3].value = (const uint8_t *)"example.com"; nva[3].valuelen = 11;
  size_t nvlen = o->streams[idx].connect ? 2 : 4;
  if (o->streams[idx].connect) {
    nva[1] = nva[3];
  }
  nghttp3_conn_submit_request(o->conn, sid, nva, nvlen, NULL, NULL);
  o->streams[idx].submitted = 1;
}

static void cmd_conn_recv(CObj *o, int64_t sid, const char *hex, int fin) {
  if (o->dead) {
    printf("RES 1 %llu\n", (unsigned long long)o->dead_code);
    return;
  }
  if (o->role == 0 && (sid & 3) == 0) {
    cobj_submit(o, sid);
  }
  size_t len;
  uint8_t *buf = hex_decode(hex, &len);
  nghttp3_ssize n = nghttp3_conn_read_stream2(o->conn, sid, buf, len, fin, 0);
  if (getenv("H3_ORACLE_DEBUG")) fprintf(stderr, "read sid=%lld len=%zu fin=%d -> %zd\n", (long long)sid, len, fin, n);
  free(buf);
  if (n < 0) {
    int st; uint64_t code; map_err((int)n, &st, &code);
    if (st == 1) { o->dead = 1; o->dead_code = code; }
    printf("RES %d %llu\n", st, (unsigned long long)code);
  } else {
    printf("RES 0 0\n");
  }
}

/* -------------------------- main dispatch -------------------------- */

int main(void) {
  void *objs[MAX_OBJ];
  int types[MAX_OBJ];
  memset(objs, 0, sizeof(objs));
  memset(types, 0, sizeof(types));
  char *line = NULL;
  size_t cap = 0;
  ssize_t nread;
  while ((nread = getline(&line, &cap, stdin)) >= 0) {
    while (nread > 0 && (line[nread - 1] == '\n' || line[nread - 1] == '\r')) {
      line[--nread] = 0;
    }
    char *tok[2050];
    int ntok = 0;
    char *p = line;
    while (*p && ntok < 2048) {
      while (*p == ' ' || *p == '\t') p++;
      if (!*p) break;
      tok[ntok++] = p;
      while (*p && *p != ' ' && *p != '\t') p++;
      if (*p) *p++ = 0;
    }
    if (ntok == 0) continue;
    const char *cmd = tok[0];
    if (strcmp(cmd, "qdec_new") == 0 && ntok >= 4) {
      int id = atoi(tok[1]);
      if (types[id] == 1 && objs[id]) qdec_free((QDec *)objs[id]);
      cmd_qdec_new(id, types, objs, tok[2], tok[3]);
      types[id] = 1;
    } else if (strcmp(cmd, "qdec_free") == 0 && ntok >= 2) {
      int id = atoi(tok[1]);
      if (types[id] == 1 && objs[id]) qdec_free((QDec *)objs[id]);
      objs[id] = NULL; types[id] = 0; printf("OK\n");
    } else if (strcmp(cmd, "qdec_es") == 0 && ntok >= 3) {
      int id = atoi(tok[1]);
      cmd_qdec_es((QDec *)objs[id], tok[2]);
    } else if (strcmp(cmd, "qdec_enc") == 0 && ntok >= 4) {
      int id = atoi(tok[1]);
      cmd_qdec_enc((QDec *)objs[id], strtoll(tok[2], NULL, 10), tok[3]);
    } else if (strcmp(cmd, "qdec_resume") == 0 && ntok >= 3) {
      int id = atoi(tok[1]);
      cmd_qdec_resume((QDec *)objs[id], strtoll(tok[2], NULL, 10));
    } else if (strcmp(cmd, "qdec_cancel") == 0 && ntok >= 3) {
      int id = atoi(tok[1]);
      QDec *d = (QDec *)objs[id];
      int64_t sid = strtoll(tok[2], NULL, 10);
      int rv = nghttp3_qpack_decoder_cancel_stream(d->dec, sid);
      for (int i = 0; i < 64; i++) {
        if (d->blocked[i].used && d->blocked[i].sid == sid) {
          nghttp3_qpack_stream_context_del(d->blocked[i].sctx);
          free(d->blocked[i].rem);
          memset(&d->blocked[i], 0, sizeof(BlockedS));
        }
      }
      if (rv < 0) printf("ERR %d\n", rv); else printf("OK\n");
    } else if (strcmp(cmd, "qdec_ds") == 0 && ntok >= 2) {
      int id = atoi(tok[1]);
      cmd_qdec_ds((QDec *)objs[id]);
    } else if (strcmp(cmd, "qenc_new") == 0 && ntok >= 4) {
      int id = atoi(tok[1]);
      if (types[id] == 2 && objs[id]) qenc_free((QEnc *)objs[id]);
      cmd_qenc_new(id, objs, tok[2], tok[3]);
      types[id] = 2;
    } else if (strcmp(cmd, "qenc_free") == 0 && ntok >= 2) {
      int id = atoi(tok[1]);
      if (types[id] == 2 && objs[id]) qenc_free((QEnc *)objs[id]);
      objs[id] = NULL; types[id] = 0; printf("OK\n");
    } else if (strcmp(cmd, "qenc_enc") == 0 && ntok >= 5) {
      int id = atoi(tok[1]);
      cmd_qenc_enc((QEnc *)objs[id], strtoll(tok[2], NULL, 10), ntok, tok, 3);
    } else if (strcmp(cmd, "qenc_stream") == 0 && ntok >= 2) {
      int id = atoi(tok[1]);
      cmd_qenc_stream((QEnc *)objs[id]);
    } else if (strcmp(cmd, "qenc_dec") == 0 && ntok >= 3) {
      int id = atoi(tok[1]);
      cmd_qenc_dec((QEnc *)objs[id], tok[2]);
    } else if (strcmp(cmd, "qenc_huff") == 0) {
      printf("OK\n");
    } else if (strcmp(cmd, "qenc_auto") == 0 && ntok >= 3) {
      int id = atoi(tok[1]);
      QEnc *e = (QEnc *)objs[id];
      nghttp3_qpack_encoder_set_indexing_strat(
          e->enc, atoi(tok[2]) ? NGHTTP3_QPACK_INDEXING_STRAT_EAGER
                               : NGHTTP3_QPACK_INDEXING_STRAT_NONE);
      printf("OK\n");
    } else if (strcmp(cmd, "qenc_base") == 0) {
      printf("OK\n");
    } else if (strcmp(cmd, "qenc_krc") == 0) {
      printf("OK 0\n");
    } else if (strcmp(cmd, "conn_new") == 0 && ntok >= 6) {
      int id = atoi(tok[1]);
      if (types[id] == 3 && objs[id]) conn_free((CObj *)objs[id]);
      cmd_conn_new(id, objs, tok[2], tok[3], tok[4], tok[5]);
      types[id] = 3;
    } else if (strcmp(cmd, "conn_free") == 0 && ntok >= 2) {
      int id = atoi(tok[1]);
      if (types[id] == 3 && objs[id]) conn_free((CObj *)objs[id]);
      objs[id] = NULL; types[id] = 0; printf("OK\n");
    } else if ((strcmp(cmd, "conn_recv") == 0 || strcmp(cmd, "conn_recv_fin") == 0) && ntok >= 4) {
      int id = atoi(tok[1]);
      cmd_conn_recv((CObj *)objs[id], strtoll(tok[2], NULL, 10), tok[3],
                    strcmp(cmd, "conn_recv_fin") == 0);
    } else if (strcmp(cmd, "conn_fin") == 0 && ntok >= 3) {
      int id = atoi(tok[1]);
      cmd_conn_recv((CObj *)objs[id], strtoll(tok[2], NULL, 10), "-", 1);
    } else if (strcmp(cmd, "conn_set_method") == 0 && ntok >= 5) {
      int id = atoi(tok[1]);
      CObj *o = (CObj *)objs[id];
      int64_t sid = strtoll(tok[2], NULL, 10);
      int idx = cobj_stream_idx(o, sid, 1);
      if (idx >= 0) {
        o->streams[idx].head = atoi(tok[3]) != 0;
        o->streams[idx].connect = atoi(tok[4]) != 0;
      }
      printf("OK\n");
    } else if (strcmp(cmd, "quit") == 0) {
      break;
    } else {
      printf("UNKNOWN\n");
    }
  }
  free(line);
  for (int i = 0; i < MAX_OBJ; i++) {
    if (!objs[i]) continue;
    if (types[i] == 1) qdec_free((QDec *)objs[i]);
    else if (types[i] == 2) qenc_free((QEnc *)objs[i]);
    else if (types[i] == 3) conn_free((CObj *)objs[i]);
  }
  return 0;
}
