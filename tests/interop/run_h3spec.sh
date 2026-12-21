#!/usr/bin/env bash
# Loopback UDP h3spec run against anquic + anhttp3 (no sockets/TLS in anhttp3
# itself). Requires ANQUIC_DIR to point at a dir containing include/anquic.h
# and lib/libanquic.so, and H3SPEC_BIN (default: h3spec) on PATH or as a path.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
: "${ANQUIC_DIR:?set ANQUIC_DIR to a directory with include/anquic.h and lib/libanquic.so}"
H3SPEC_BIN="${H3SPEC_BIN:-h3spec}"
PORT="${H3SPEC_PORT:-14433}"
CXX="${CXX:-g++}"
CERTDIR="$(mktemp -d /tmp/anhttp3-h3spec-certs.XXXXXX)"
trap 'kill "${SRV_PID:-}" 2>/dev/null || true; rm -rf "$CERTDIR" build/h3_udp_server' EXIT
openssl req -x509 -newkey rsa:2048 -nodes -days 2 \
  -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
  -keyout "$CERTDIR/key.pem" -out "$CERTDIR/cert.pem" >/dev/null 2>&1
cd "$ROOT"
"$CXX" -std=c++17 -O2 -Iinclude -I"$ANQUIC_DIR/include" \
  tests/interop/h3_udp_server.cpp \
  -Lbuild -lanhttp3 -L"$ANQUIC_DIR/lib" -lanquic \
  -Wl,-rpath,"$ROOT/build" -Wl,-rpath,"$ANQUIC_DIR/lib" \
  -o build/h3_udp_server
ulimit -v 3000000 2>/dev/null || true
build/h3_udp_server "$PORT" "$CERTDIR/cert.pem" "$CERTDIR/key.pem" "${H3SPEC_VERBOSE:-0}" >/tmp/anhttp3_h3srv.$$.log 2>&1 &
SRV_PID=$!
sleep 0.3
"$H3SPEC_BIN" -n -t "${H3SPEC_TIMEOUT_MS:-1000}" 127.0.0.1 "$PORT"
