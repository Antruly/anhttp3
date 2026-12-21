# Interop harness (optional, external C ABI dependencies)

`h3_udp_server.cpp` is a minimal loopback UDP HTTP/3 server linking the
anhttp3 C ABI (`build/libanhttp3.so`) with the anquic C ABI (QUIC v1/TLS 1.3
sans-IO). It is used only for the h3spec loopback evidence recorded in
`docs/COMPLIANCE.md` and `docs/evidence/h3spec_note.txt`; the anhttp3 library
itself stays sans-IO and does not link sockets, TLS or QUIC transport.

`run_h3spec.sh` builds the server, generates a temporary self-signed
certificate with `openssl`, starts the server on `H3SPEC_PORT` (default 14433)
and runs `H3SPEC_BIN` (default `h3spec`) with `-n -t 1000`. Set `ANQUIC_DIR` to
a directory containing `include/anquic.h` and `lib/libanquic.so`.

Observed with h3spec 0.1.15 (linux-x86_64 release binary, sha256
`c3c5f497153f4ba81f82023791ba7f9a4bc46d4141211e614196f141c5996830`):
86 examples, 6 failures, 1 pending. All six failures are QUIC/TLS transport
requirements in the anquic layer (reserved-bit PROTOCOL_VIOLATION checks,
STOP_SENDING on a non-existing stream, and missing
quic_transport_parameters TLS alerts); all HTTP/3 and QPACK h3spec examples
pass through the anhttp3 C ABI. This is loopback UDP with a third-party
h3spec client, not an external/independent network interoperability claim.
