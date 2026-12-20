# Security Policy

## Supported versions

Security fixes are provided for the latest state of `main` (and the default
branch of the repository's upstream). anhttp3 is pre-1.0; until the first tagged
release, fixes land on the default branch. Upgrade before reporting a problem
that may already have been fixed.

## Reporting a vulnerability

Do not disclose vulnerabilities in a public issue.

Use **Report a vulnerability** in the repository's **Security** tab to submit a
report privately, or contact the maintainer through the repository's listed
security contact. Include:

- the affected revision;
- operating system and architecture;
- the affected component (`src/{frame,stream,http,qpack_dec,qpack_enc,huffman,conn}.anl`
  or the test CLI);
- impact, the exact byte sequence or record stream that reproduces it, and any
  suggested mitigation;
- whether the issue is a parser crash/hang, wrong state transition, integer
  overflow, out-of-bounds table access through the public API, or a deviation
  from the documented RFC/nghttp3 compliance rules.

Remove credentials, tokens, private paths, and unintended personal data from
logs and sample inputs.

The maintainer will acknowledge the report, assess its scope, and coordinate
remediation and disclosure timing with the reporter.

## Security boundary

anhttp3 is a sans-IO codec and state-machine library, not a QUIC transport, HTTP
server, or sandbox.

- **Inputs are untrusted bytes.** Parsing must be memory-safe and terminate on
  adversarial, truncated, or malformed HTTP/3 frames, QPACK sections, encoder
  streams, decoder streams, and Huffman data. The differential corpora and split
  tests cover malformed varints, bad Huffman codes/padding/EOS prefix, invalid
  static/dynamic indexes, RIC overflow, capacity violations, blocked-stream
  limits and malformed control frames.
- **The library does not perform I/O.** It does not open sockets, use UDP/TLS,
  or run an event loop; callers feed stream bytes in and drain events or outbound
  frame buffers themselves.
- **Callers own lifecycle and limits.** Event data strings, header spans and
  output blocks follow AnLang string/arena semantics; callers must consume events
  and free connection/QPACK handles with `h3_conn_free`, `qpack_dec_free`,
  `qpack_enc_free`. Dynamic-table capacity, maximum blocked streams, maximum
  field section size, stream limits and buffer bounds remain the caller's
  responsibility.
- **Strict mode is intentional.** anhttp3 follows RFC 9114 and RFC 9204 strict
  semantics with nghttp3 1.21.0-DEV as the differential cross-check; see
  [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md) for the exact documented deviations
  and RFC rationale. A difference that is not in the whitelist is a bug.
- **Development references are not runtime dependencies.** nghttp3, valk and
  the AnLang toolchain are used only during development and are not distributed
  with this repository. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Generated binaries

A native binary built from these sources with `anlangc build` is an ordinary
executable linked against libc and whatever runtime libraries the AnLang
toolchain uses. Treat it like any other compiled program: review the source it
came from, and do not run binaries from untrusted sources. The test CLI is for
differential testing and is not a hardened network service.

## Cryptography notice

anhttp3 implements no cryptography and terminates no TLS or QUIC handshakes. It
only encodes and decodes HTTP/3 frame and QPACK wire data. Do not treat it as a
substitute for an audited QUIC/TLS implementation.
