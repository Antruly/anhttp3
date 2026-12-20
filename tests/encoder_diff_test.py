#!/usr/bin/env python3
"""Cross-decode differential for QPACK encoders.

- anhttp3 encoder output -> nghttp3 decoder
- nghttp3 encoder output -> anhttp3 decoder
Also checks anhttp3 decoder round-trips its own encoder output.
"""
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus
from huffman_py import huffman_encode

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANH3 = os.environ.get("ANHTTP3_BIN", os.path.join(ROOT, "build", "anhttp3"))
ORACLE = os.environ.get("H3_ORACLE", os.path.join(ROOT, "build", "h3_oracle"))


def run(binary, lines):
    p = subprocess.run([binary], input=("\n".join(lines) + "\n").encode(),
                       capture_output=True, timeout=60)
    if p.returncode != 0:
        raise SystemExit("%s failed %d: %s" % (binary, p.returncode,
                                               p.stderr.decode(errors="replace")[:300]))
    return p.stdout.decode(errors="replace").splitlines()


def parse_ok_hex(lines, prefix="OK "):
    for ln in lines:
        if ln.startswith(prefix):
            x = ln[len(prefix):].strip()
            return bytes.fromhex(x) if x and x != "-" else b""
    raise SystemExit("missing %r in %r" % (prefix, lines))


def parse_qdec_headers(lines):
    for ln in lines:
        p = ln.split()
        if p and p[0] == "OK" and len(p) >= 3:
            hc = int(p[2])
            out = []
            for tok in p[3:3 + hc]:
                n, v = tok.split(":")
                out.append(("" if n == "-" else n, "" if v == "-" else v))
            return out
    return None


def fields_to_cmd(fields):
    return " ".join((n.hex() or "-") + " " + (v.hex() or "-") for n, v in
                    [(bytes(f[0], 'latin1') if isinstance(f[0], str) else f[0],
                      bytes(f[1], 'latin1') if isinstance(f[1], str) else f[1]) for f in fields])


def encode_with_our(fields, stream_id=0, cap=4096, blocked=10, huff=1, auto=0):
    toks = []
    for n, v in fields:
        nb = n if isinstance(n, bytes) else n.encode()
        vb = v if isinstance(v, bytes) else v.encode()
        toks.append(" ".join([nb.hex() or "-", vb.hex() or "-"]))
    script = [
        "qenc_new 0 %d %d" % (cap, blocked),
        "qenc_huff 0 %d" % huff,
        "qenc_auto 0 %d" % auto,
        "qenc_enc 0 %d %d %s" % (stream_id, len(fields), " ".join(toks)),
        "qenc_stream 0",
        "qenc_free 0",
    ]
    out = run(ANH3, script)
    block = parse_ok_hex(out[3:4])
    stream = parse_ok_hex(out[4:5])
    return stream, block


def encode_with_oracle(fields, stream_id=0, cap=4096, blocked=10, eager=0):
    toks = []
    for n, v in fields:
        nb = n if isinstance(n, bytes) else n.encode()
        vb = v if isinstance(v, bytes) else v.encode()
        toks.append(" ".join([nb.hex() or "-", vb.hex() or "-"]))
    script = [
        "qenc_new 0 %d %d" % (cap, blocked),
        "qenc_auto 0 %d" % eager,
        "qenc_enc 0 %d %d %s" % (stream_id, len(fields), " ".join(toks)),
        "qenc_stream 0",
        "qenc_free 0",
    ]
    out = run(ORACLE, script)
    block = parse_ok_hex(out[2:3])
    stream = parse_ok_hex(out[3:4])
    return stream, block


def decode_with_our(stream, block, stream_id=0):
    script = ["qdec_new 0 4096 10"]
    if stream:
        script.append("qdec_es 0 " + stream.hex())
    script.append("qdec_enc 0 %d %s" % (stream_id, block.hex() or "-"))
    script.append("qdec_free 0")
    out = run(ANH3, script)
    return parse_qdec_headers(out)


def decode_with_oracle(stream, block, stream_id=0):
    script = ["qdec_new 0 4096 10"]
    if stream:
        script.append("qdec_es 0 " + stream.hex())
    script.append("qdec_enc 0 %d %s" % (stream_id, block.hex() or "-"))
    script.append("qdec_free 0")
    out = run(ORACLE, script)
    return parse_qdec_headers(out)


def norm_fields(fields):
    return [((n if isinstance(n, bytes) else n.encode()).hex(),
             (v if isinstance(v, bytes) else v.encode()).hex()) for n, v in fields]


def norm_decoded(hdrs):
    if hdrs is None:
        return None
    return [(("" if n == "-" else n), ("" if v == "-" else v)) for n, v in hdrs]


def main():
    rng = random.Random(9204)
    base_names = [b":method", b":scheme", b":path", b":authority", b"accept-encoding",
                  b"user-agent", b"cache-control", b"cookie", b"content-type",
                  b"x-custom", b"x-request-id", b"custom-key"]
    base_vals = [b"GET", b"https", b"/", b"/api/v1/items?q=1", b"example.com",
                 b"gzip, deflate, br", b"application/json", b"close", b"a=b; c=d",
                 b"1", b"hello world", b"www.example.com"]
    cases = [
        [(b":method", b"GET"), (b":scheme", b"https"), (b":path", b"/"),
         (b":authority", b"example.com")],
        [(b":method", b"POST"), (b":path", b"/upload"), (b"content-type", b"application/json"),
         (b"content-length", b"123"), (b"x-custom", b"a" * 200)],
        [(b"x-a", b"1"), (b"x-a", b"1"), (b"cookie", b"sid=abc; theme=dark")],
    ]
    for i in range(120):
        n = rng.randrange(1, 16)
        fields = []
        for _ in range(n):
            nm = rng.choice(base_names)
            vl = rng.choice(base_vals)
            if rng.random() < 0.5:
                vl = vl + b"-" + str(rng.randrange(10000)).encode()
            fields.append((nm, vl))
        # keep pseudo headers first if present, avoid duplicate pseudo names
        pseudo = [f for f in fields if f[0].startswith(b":")]
        reg = [f for f in fields if not f[0].startswith(b":")]
        seen = set()
        p2 = []
        for f in pseudo:
            if f[0] not in seen:
                seen.add(f[0])
                p2.append(f)
        cases.append(p2 + reg)
    failures = 0
    checks = 0
    for idx, fields in enumerate(cases):
        exp = norm_fields(fields)
        # 1. our encoder -> oracle decoder and own decoder
        for huff in (0, 1):
            for auto in (0, 1):
                stream, block = encode_with_our(fields, idx * 4, huff=huff, auto=auto)
                got_o = norm_decoded(decode_with_oracle(stream, block, idx * 4))
                got_a = norm_decoded(decode_with_our(stream, block, idx * 4))
                checks += 2
                if got_o != exp:
                    failures += 1
                    print("FAIL our->oracle case", idx, "huff", huff, "auto", auto, "exp", exp, "got", got_o)
                if got_a != exp:
                    failures += 1
                    print("FAIL our->our case", idx, "huff", huff, "auto", auto, "exp", exp, "got", got_a)
        # 2. oracle encoder -> our decoder and oracle decoder
        for eager in (0, 1):
            stream, block = encode_with_oracle(fields, idx * 4, eager=eager)
            got_a = norm_decoded(decode_with_our(stream, block, idx * 4))
            got_o = norm_decoded(decode_with_oracle(stream, block, idx * 4))
            checks += 2
            if got_a != exp:
                failures += 1
                print("FAIL oracle->our case", idx, "eager", eager, "exp", exp, "got", got_a)
            if got_o != exp:
                failures += 1
                print("FAIL oracle->oracle case", idx, "eager", eager, "exp", exp, "got", got_o)
    print("encoder_diff_test: %d cases, %d cross-decode checks, %d failures" % (
        len(cases), checks, failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
