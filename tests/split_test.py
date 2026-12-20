#!/usr/bin/env python3
"""Split-invariance tests: feed QPACK encoder streams and HTTP/3 stream bytes
at every byte boundary (or sampled points for long inputs) and verify identical
final events / verdicts."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus
import diff_test

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANH3 = diff_test.ANH3
ANH3_CONN = diff_test.ANH3_CONN


def norm_qpack_lines(lines):
    return tuple(tuple(ln.split()) for ln in lines if ln.strip())


def conn_combined(lines):
    res, evs = diff_test.norm_conn_block(lines)
    first_err = (0, 0)
    for st, er in res:
        if st != 0:
            first_err = (st, er)
            break
    return (first_err, evs)


def split_points(n, rng, max_points=8):
    if n <= 1:
        return []
    if n <= 16:
        return list(range(1, n))
    pts = {1, n - 1, n // 2}
    while len(pts) < min(max_points, n - 1):
        pts.add(rng.randrange(1, n))
    return sorted(pts)


def qpack_split_cases(rng):
    bases = []
    for name, cmds in corpus.qpack_decoder_cases():
        es_idx = None
        es_hex = None
        for i, ln in enumerate(cmds):
            t = ln.split()
            if t and t[0] == "qdec_es" and len(t) >= 3:
                h = t[2] if t[2] != "-" else ""
                if len(h) >= 4:
                    es_idx, es_hex = i, h
                    break
        if es_idx is None:
            continue
        bases.append((name, cmds, es_idx, es_hex))
    # cap total work but cover diverse cases
    rng.shuffle(bases)
    bases = bases[:220]
    base_scripts = [(name, cmds) for name, cmds, _, _ in bases]
    base_blocks = diff_test.run_cases(ANH3, base_scripts)
    base_outs = [norm_qpack_lines(b) for b in base_blocks]
    variants = []
    meta = []
    for bi, (name, cmds, es_idx, es_hex) in enumerate(bases):
        b = bytes.fromhex(es_hex)
        for k in split_points(len(b), rng, 6):
            c1, c2 = b[:k], b[k:]
            new_cmds = list(cmds[:es_idx])
            new_cmds.append("qdec_es 0 " + corpus.hx(c1))
            new_cmds.append("qdec_es 0 " + corpus.hx(c2))
            new_cmds.extend(cmds[es_idx + 1:])
            variants.append(("qp_%d_%d" % (bi, k), new_cmds))
            meta.append((bi, es_idx))
    vblocks = diff_test.run_cases(ANH3, variants)
    fails = 0
    for (vname, _), (bi, es_idx), vlines in zip(variants, meta, vblocks):
        norm = [tuple(ln.split()) for ln in vlines if ln.strip()]
        # drop the first half's qdec_es output line (index es_idx in script)
        if len(norm) != len(base_outs[bi]) + 1:
            fails += 1
            print("FAIL qpack length", vname, len(norm), len(base_outs[bi]) + 1)
            continue
        del norm[es_idx]
        if tuple(norm) != base_outs[bi]:
            fails += 1
            if fails <= 5:
                print("FAIL qpack", vname, "got", norm, "want", base_outs[bi])
    return len(variants), fails


def conn_split_cases(rng):
    bases = []
    for name, cmds in corpus.conn_cases():
        pick = None
        for i, ln in enumerate(cmds):
            t = ln.split()
            if t and t[0] in ("conn_recv", "conn_recv_fin") and len(t) >= 4:
                h = t[3] if t[3] != "-" else ""
                if len(h) >= 4:
                    pick = (i, h, t[0])
                    break
        if pick is not None:
            bases.append((name, cmds, pick))
    rng.shuffle(bases)
    bases = bases[:260]
    base_scripts = [(n, c) for n, c, _ in bases]
    base_blocks = diff_test.run_cases(ANH3_CONN, base_scripts)
    base_outs = [conn_combined(b) for b in base_blocks]
    variants = []
    meta = []
    for bi, (name, cmds, (idx, hx, ctype)) in enumerate(bases):
        b = bytes.fromhex(hx)
        for k in split_points(len(b), rng, 6):
            c1, c2 = b[:k], b[k:]
            t = cmds[idx].split()
            # conn_recv 0 sid hex  / conn_recv_fin 0 sid hex
            first_cmd = "conn_recv %s %s %s" % (t[1], t[2], corpus.hx(c1))
            second_cmd = "%s %s %s %s" % (ctype, t[1], t[2], corpus.hx(c2))
            new_cmds = list(cmds[:idx]) + [first_cmd, second_cmd] + cmds[idx + 1:]
            variants.append(("cn_%d_%d" % (bi, k), new_cmds))
            meta.append(bi)
    vblocks = diff_test.run_cases(ANH3_CONN, variants)
    fails = 0
    for (vname, _), bi, vlines in zip(variants, meta, vblocks):
        got = conn_combined(vlines)
        if got != base_outs[bi]:
            # If baseline had a connection error, a split can repeat the error
            # code in subsequent RES lines; conn_combined takes the first error.
            fails += 1
            if fails <= 5:
                print("FAIL conn", vname, "got", got, "want", base_outs[bi])
    return len(variants), fails


def blocked_split_check():
    """All split positions of the QPACK encoder stream and HEADERS/DATA frames
    for an out-of-order blocked stream exchange."""
    settings = corpus.qint(0) + corpus.h3_frame(4, b"")
    hdr_block = (corpus.qblock_prefix(1, 0, 4096)
                 + corpus.fl_indexed_postbase(0)
                 + corpus.fl_indexed_static(1)
                 + corpus.fl_indexed_static(17)
                 + corpus.fl_indexed_static(23)
                 + corpus.fl_lit_name_static(0, b"example.com"))
    hdrs = corpus.h3_frame(1, hdr_block)
    data = corpus.h3_frame(0, b"hello")
    es = corpus.qint(2) + corpus.es_capacity(4096) + corpus.es_insert_lit(b"x-a", b"b")
    base = [
        "conn_new 0 1 4096 10 18446744073709551615",
        "conn_recv 0 2 " + settings.hex(),
        "conn_recv 0 0 " + hdrs.hex(),
        "conn_recv 0 0 " + data.hex(),
        "conn_recv 0 6 " + es.hex(),
        "conn_fin 0 0",
        "conn_free 0",
    ]
    base_out = conn_combined(diff_test.run_cases(ANH3_CONN, [("base", base)])[0])
    variants = []
    for stream, payload, base_sid in [(0, hdrs, 0), (0, data, 0), (6, es, 6)]:
        for k in range(1, len(payload)):
            cmds = [
                "conn_new 0 1 4096 10 18446744073709551615",
                "conn_recv 0 2 " + settings.hex(),
            ]
            if stream == 0:
                # HEADERS and DATA must arrive before encoder stream for blocked case
                c1 = "conn_recv 0 0 " + corpus.hx(payload[:k])
                c2 = "conn_recv 0 0 " + corpus.hx(payload[k:])
                if payload is hdrs:
                    cmds += [c1, c2, "conn_recv 0 0 " + data.hex(), "conn_recv 0 6 " + es.hex()]
                else:
                    cmds += ["conn_recv 0 0 " + hdrs.hex(), c1, c2, "conn_recv 0 6 " + es.hex()]
            else:
                cmds += [
                    "conn_recv 0 0 " + hdrs.hex(),
                    "conn_recv 0 0 " + data.hex(),
                    "conn_recv 0 6 " + corpus.hx(payload[:k]),
                    "conn_recv 0 6 " + corpus.hx(payload[k:]),
                ]
            cmds += ["conn_fin 0 0", "conn_free 0"]
            variants.append(("blk_%d_%d" % (stream, k), cmds))
    vblocks = diff_test.run_cases(ANH3_CONN, variants)
    fails = 0
    for (vname, _), vlines in zip(variants, vblocks):
        got = conn_combined(vlines)
        if got != base_out:
            fails += 1
            if fails <= 5:
                print("FAIL blocked split", vname, "got", got, "want", base_out)
    return len(variants), fails


def main():
    rng = random.Random(9114)
    qn, qf = qpack_split_cases(rng)
    cn, cf = conn_split_cases(rng)
    bn, bf = blocked_split_check()
    total = qn + cn + bn
    fails = qf + cf + bf
    print("split_test: %d split variants (%d qpack, %d conn, %d blocked), %d failures" % (
        total, qn, cn, bn, fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
