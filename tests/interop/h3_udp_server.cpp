// Minimal real-UDP HTTP/3 server for h3spec / loopback interop checks.
// Uses anquic (QUIC/TLS sans-IO) + anhttp3 (HTTP/3 sans-IO) C ABI only.
// Build (from repository root):
//   g++ -std=c++17 -O2 -Iinclude -I$ANQUIC_DIR/include \
//       tests/interop/h3_udp_server.cpp -Lbuild -lanhttp3 \
//       -L$ANQUIC_DIR/lib -lanquic \
//       -Wl,-rpath,$PWD/build -Wl,-rpath,$ANQUIC_DIR/lib \
//       -o build/h3_udp_server
#include "anquic.h"
#include "anhttp3.h"

#include <arpa/inet.h>
#include <netinet/in.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <map>
#include <string>
#include <vector>

static uint64_t now_ns() {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

static bool copy_emit(int64_t conn, int64_t (*fn)(int64_t, uint8_t*, size_t, size_t*),
                      std::vector<uint8_t>& out) {
  size_t need = 0;
  int64_t rc = fn(conn, nullptr, 0, &need);
  if (rc == 0) { out.clear(); return true; }
  if (rc != ANHTTP3_ERR_BUFFER_TOO_SMALL) return false;
  out.resize(need);
  size_t got = 0;
  rc = fn(conn, out.data(), out.size(), &got);
  if (rc != 0) return false;
  out.resize(got);
  return true;
}

struct Session {
  int64_t q = 0;
  int64_t h3 = 0;
  sockaddr_in peer{};
  uint64_t last_active = 0;
  bool inited = false;
  bool h3_started = false;
  bool failed = false;
  std::map<uint64_t, bool> fin_fed;
  std::map<uint64_t, bool> responded;
  uint64_t h3_conn_errors = 0;
  uint64_t h3_stream_errors = 0;
  uint64_t last_err_code = 0;
  uint64_t requests = 0;
  uint64_t responses = 0;
};

static int g_h3_close_count = 0;
static bool g_verbose = false;

static void close_with_h3_error(Session& s, uint64_t code, bool conn) {
  if (s.failed) return;
  s.failed = true;
  s.last_err_code = code;
  if (conn) s.h3_conn_errors++; else s.h3_stream_errors++;
  g_h3_close_count++;
  if (s.q) anq_conn_close_app(s.q, code);
  if (g_verbose) {
    std::fprintf(stderr, "[h3srv] close %s code=0x%llx\n",
                 conn ? "conn" : "stream", (unsigned long long)code);
  }
}

static void flush_h3_out(Session& s);

static void handle_h3_result(Session& s, anhttp3_recv_result& rr, uint64_t sid = UINT64_MAX) {
  if (rr.status == ANHTTP3_RECV_OK) return;
  if (g_verbose) {
    std::fprintf(stderr, "[h3srv] h3 error sid=%llu status=%lld err=0x%llx\n",
                 (unsigned long long)sid, (long long)rr.status, (unsigned long long)rr.err);
  }
  if (rr.status == ANHTTP3_RECV_CONN_ERROR) {
    close_with_h3_error(s, rr.err, true);
  } else {
    close_with_h3_error(s, rr.err, false);
  }
}

static void emit_qpack_streams(Session& s) {
  std::vector<uint8_t> out;
  if (copy_emit(s.h3, anhttp3_conn_emit_qpack_enc, out) && !out.empty()) {
    anq_conn_stream_write(s.q, 7, out.data(), out.size(), 0);
  }
  if (copy_emit(s.h3, anhttp3_conn_emit_qpack_dec, out) && !out.empty()) {
    anq_conn_stream_write(s.q, 11, out.data(), out.size(), 0);
  }
}

static void flush_h3_out(Session& s) {
  if (!s.h3 || !s.q || s.failed) return;
  for (int guard = 0; guard < 4096; ++guard) {
    anhttp3_write_result wr;
    std::memset(&wr, 0, sizeof(wr));
    int64_t rc = anhttp3_conn_writev_stream(s.h3, &wr);
    if (rc != 0 || wr.status != 0) break;
    if (wr.len > 0 || wr.fin) {
      static const uint8_t dummy = 0;
      const uint8_t* p = wr.len > 0 ? wr.data : &dummy;
      int32_t sw = anq_conn_stream_write(s.q, wr.stream_id, p, wr.len,
                                         wr.fin ? 1 : 0);
      if (sw < 0 && wr.fin && wr.len == 0) {
        anq_conn_stream_fin(s.q, wr.stream_id);
      }
    }
    anhttp3_conn_add_write_offset(s.h3, wr.stream_id, wr.len);
  }
  emit_qpack_streams(s);
}

static void process_h3_events(Session& s) {
  if (!s.h3 || s.failed) return;
  for (int guard = 0; guard < 1024; ++guard) {
    uint64_t cnt = anhttp3_conn_event_count(s.h3);
    if (cnt == 0) break;
    int64_t et = anhttp3_conn_event_type(s.h3, 0);
    uint64_t sid = anhttp3_conn_event_stream_id(s.h3, 0);
    if (et == 1 /* HEADERS */) {
      if ((sid & 3) == 0 && !s.responded[sid]) {
        s.responded[sid] = true;
        s.requests++;
        anhttp3_header h;
        h.name = (const uint8_t*)":status";
        h.name_len = 7;
        h.value = (const uint8_t*)"200";
        h.value_len = 3;
        int64_t r = anhttp3_conn_submit_response(s.h3, sid, &h, 1, false);
        if (r == 0) s.responses++;
      }
    }
    anhttp3_conn_event_pop(s.h3);
  }
  flush_h3_out(s);
}

static void feed_stream_read(Session& s, uint64_t sid) {
  uint8_t buf[16384];
  for (;;) {
    int64_t n = anq_conn_stream_read(s.q, sid, buf, sizeof(buf));
    if (n <= 0) break;
    anhttp3_recv_result rr;
    std::memset(&rr, 0, sizeof(rr));
    int64_t rc = anhttp3_conn_recv_stream(s.h3, sid, buf, (size_t)n, false, &rr);
    if (rc != 0) { close_with_h3_error(s, 258, true); return; }
    handle_h3_result(s, rr, sid);
    if (s.failed) return;
  }
  int32_t fin = anq_conn_stream_fin(s.q, sid);
  if (fin == 1 && !s.fin_fed[sid]) {
    s.fin_fed[sid] = true;
    anhttp3_recv_result rr;
    std::memset(&rr, 0, sizeof(rr));
    int64_t rc = anhttp3_conn_fin_stream(s.h3, sid, &rr);
    if (rc != 0) { close_with_h3_error(s, 258, true); return; }
    handle_h3_result(s, rr, sid);
  }
}

static void drain_anq_events(Session& s) {
  anq_event ev;
  while (anq_conn_event_pop(s.q, &ev) > 0) {
    if (ev.kind == ANQ_EVENT_CLOSED) {
      // keep session until flushed; mark failed to stop h3 work
      s.failed = true;
      return;
    }
    if (ev.kind == ANQ_EVENT_STREAM_DATA || ev.kind == ANQ_EVENT_STREAM_FIN) {
      feed_stream_read(s, ev.stream_id);
      if (s.failed) return;
      process_h3_events(s);
      if (s.failed) return;
    }
  }
}

static void init_h3(Session& s) {
  if (s.inited) return;
  s.inited = true;
  s.h3 = anhttp3_conn_new(ANHTTP3_ROLE_SERVER, 0, 0, UINT64_MAX);
  if (s.h3 <= 0) return;
  anhttp3_conn_bind_control_stream(s.h3, 3);
  anhttp3_conn_bind_qpack_streams(s.h3, 7, 11);
  // Flush after QUIC handshake completes so the initial 1-RTT streams can be
  // written with application keys available.
}

int main(int argc, char** argv) {
  if (argc < 5) {
    std::fprintf(stderr, "usage: %s <port> <cert.pem> <key.pem> [verbose]\n", argv[0]);
    return 2;
  }
  int port = std::atoi(argv[1]);
  const char* cert = argv[2];
  const char* key = argv[3];
  bool verbose = argc > 4 && argv[4][0] != '0';
  g_verbose = verbose;

  int fd = socket(AF_INET, SOCK_DGRAM, 0);
  if (fd < 0) { perror("socket"); return 1; }
  int one = 1;
  setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
  sockaddr_in addr{};
  addr.sin_family = AF_INET;
  addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  addr.sin_port = htons((uint16_t)port);
  if (bind(fd, (sockaddr*)&addr, sizeof(addr)) != 0) { perror("bind"); return 1; }
  std::fprintf(stderr, "[h3srv] listening on 127.0.0.1:%d/udp\n", port);
  std::fflush(stderr);

  struct Key {
    uint32_t ip; uint16_t port;
    bool operator<(const Key& o) const {
      if (ip != o.ip) return ip < o.ip;
      return port < o.port;
    }
  };
  std::map<Key, Session*> sessions;
  std::vector<uint8_t> rbuf(70000);
  std::vector<uint8_t> sbuf(70000);

  auto send_session = [&](Session& s) {
    for (int guard = 0; guard < 4096; ++guard) {
      int64_t n = anq_conn_send(s.q, now_ns(), sbuf.data(), sbuf.size());
      if (n == ANQ_ERR_BUFFER_TOO_SMALL) {
        int64_t need = anq_conn_send(s.q, now_ns(), nullptr, 0);
        if (need <= 0) break;
        sbuf.resize((size_t)need);
        n = anq_conn_send(s.q, now_ns(), sbuf.data(), sbuf.size());
      }
      if (n <= 0) break;
      sendto(fd, sbuf.data(), (size_t)n, 0, (sockaddr*)&s.peer, sizeof(s.peer));
    }
  };

  for (;;) {
    pollfd pfd{fd, POLLIN, 0};
    int pr = poll(&pfd, 1, 2);
    if (pr > 0 && (pfd.revents & POLLIN)) {
      sockaddr_in peer{};
      socklen_t plen = sizeof(peer);
      ssize_t n = recvfrom(fd, rbuf.data(), rbuf.size(), 0, (sockaddr*)&peer, &plen);
      if (n > 0) {
        Key k{peer.sin_addr.s_addr, peer.sin_port};
        Session* sp = nullptr;
        auto it = sessions.find(k);
        uint64_t t = now_ns();
        if (it == sessions.end()) {
          sp = new Session();
          sp->peer = peer;
          sp->last_active = t;
          sp->q = anq_conn_new_server_alpn(t, (const uint8_t*)cert, std::strlen(cert),
                                           (const uint8_t*)key, std::strlen(key),
                                           (const uint8_t*)"h3", 2);
          if (sp->q) {
            init_h3(*sp);
            sessions[k] = sp;
          } else {
            delete sp;
            sp = nullptr;
          }
        } else {
          sp = it->second;
          sp->last_active = t;
        }
        if (sp) {
          int64_t rr = anq_conn_recv(sp->q, rbuf.data(), (uint64_t)n, t);
          if (rr < 0) {
            if (verbose) std::fprintf(stderr, "[h3srv] recv err=%lld\n", (long long)rr);
          }
          if (!sp->inited) init_h3(*sp);
          if (!sp->h3_started && anq_conn_handshake_complete(sp->q) == 1) {
            sp->h3_started = true;
            flush_h3_out(*sp);
          }
          if (!sp->failed) drain_anq_events(*sp);
          if (!sp->failed) process_h3_events(*sp);
          send_session(*sp);
        }
      }
    }
    // timer/retransmission tick + cleanup closed sessions
    for (auto it = sessions.begin(); it != sessions.end();) {
      Session* sp = it->second;
      uint64_t t = now_ns();
      int64_t exp = anq_conn_expiry(sp->q);
      if (exp > 0 && (uint64_t)exp <= t) {
        send_session(*sp);
      }
      bool dead = anq_conn_is_closed(sp->q) == 1;
      if (dead || t - sp->last_active > 5000000000ull) {
        if (!dead && !sp->failed) send_session(*sp);
        if (sp->h3) anhttp3_conn_free(sp->h3);
        if (sp->q) anq_conn_free(sp->q);
        delete sp;
        it = sessions.erase(it);
      } else {
        ++it;
      }
    }
  }
  return 0;
}
