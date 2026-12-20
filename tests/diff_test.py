#!/usr/bin/env python3
"""Differential test: anhttp3 CLIs vs the nghttp3-backed oracle.

Covers QPACK decoder/encoder-stream exchanges and HTTP/3 connection frame
streams. Differences are normalized/classified by compliance.py.
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus
import compliance

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANH3 = os.environ.get("ANHTTP3_BIN", os.path.join(ROOT, "build", "anhttp3"))
ANH3_CONN = os.environ.get("ANHTTP3_CONN_BIN", os.path.join(ROOT, "build", "anhttp3_conn"))
ORACLE = os.environ.get("H3_ORACLE", os.path.join(ROOT, "build", "h3_oracle"))


def run_cases(binary, cases):
    lines = []
    for i, (name, cmds) in enumerate(cases):
        lines.extend(cmds)
        lines.append("__case_marker__ %d" % i)
    p = subprocess.run([binary], input=("\n".join(lines) + "\n").encode(),
                       capture_output=True, timeout=60)
    if p.returncode != 0:
        raise SystemExit("binary %s exited %d: %s" % (
            binary, p.returncode, p.stderr.decode(errors="replace")[:600]))
    out = p.stdout.decode(errors="replace").splitlines()
    blocks = []
    cur = []
    for ln in out:
        if ln == "UNKNOWN":
            blocks.append(cur)
            cur = []
        else:
            cur.append(ln)
    if len(blocks) != len(cases):
        raise SystemExit("case count mismatch for %s: got %d want %d\n%s" % (
            binary, len(blocks), len(cases), out[:40]))
    return blocks


def norm_qpack_block(lines):
    out = []
    for ln in lines:
        if not ln.strip():
            continue
        parts = ln.split()
        if parts[0] in ("OK", "BLOCK", "ERR"):
            out.append(tuple(parts))
        else:
            out.append((ln,))
    return out


def norm_conn_block(lines):
    res = []
    evs = []
    for ln in lines:
        if ln.startswith("RES "):
            p = ln.split()
            res.append((int(p[1]), int(p[2])))
        elif ln.startswith("EV "):
            p = ln.split()
            typ = p[1]
            if typ == "S":
                evs.append(("S",))
            elif typ == "H":
                sid = int(p[2])
                flags = int(p[3]) & ~2  # fin flag timing is normalized
                hc = int(p[4])
                pairs = tuple(p[5:5 + hc])
                evs.append(("H", sid, flags, pairs))
            elif typ == "D":
                sid = int(p[2])
                dat = "" if p[3] == "-" else p[3]
                if evs and evs[-1][0] == "D" and evs[-1][1] == sid:
                    evs[-1] = ("D", sid, evs[-1][2] + dat)
                else:
                    evs.append(("D", sid, dat))
            elif typ == "E":
                evs.append(("E", int(p[2])))
            elif typ == "G":
                evs.append(("G", int(p[2])))
            elif typ in ("M", "C", "P"):
                # nghttp3 public callbacks do not expose these events.
                pass
            else:
                evs.append((typ,))
    return (tuple(res), tuple(evs))


def compare_suite(label, an_cases, oracle_cases, norm, binary_a, binary_o):
    a_blocks = run_cases(binary_a, an_cases)
    o_blocks = run_cases(binary_o, oracle_cases)
    diffs = []
    total = len(an_cases)
    scripts = dict(an_cases)
    for (name, _), a_raw, o_raw in zip(an_cases, a_blocks, o_blocks):
        a = norm(a_raw)
        o = norm(o_raw)
        if a != o:
            diffs.append((name, a, o, a_raw, o_raw))
    unexpected = []
    classified = {}
    for d in diffs:
        cat = compliance.classify(label, d[0], d[1], d[2], d[3], d[4], scripts.get(d[0], ()))
        if cat is None:
            unexpected.append(d)
        else:
            classified.setdefault(cat, []).append(d[0])
    print("%s: %d cases, %d differences (%d classified, %d unexpected)" % (
        label, total, len(diffs), len(diffs) - len(unexpected), len(unexpected)))
    for cat, names in sorted(classified.items()):
        print("  whitelist[%s]: %d (%s)" % (cat, len(names), ", ".join(names[:4])))
    for d in unexpected[:15]:
        print("  UNEXPECTED", d[0])
        print("    ours:", d[1])
        print("    oracle:", d[2])
    return total, len(diffs), classified, unexpected


def main():
    qcases = corpus.qpack_decoder_cases()
    ccases = corpus.conn_cases()
    t1, d1, c1, u1 = compare_suite("qpack", qcases, qcases, norm_qpack_block, ANH3, ORACLE)
    t2, d2, c2, u2 = compare_suite("conn", ccases, ccases, norm_conn_block, ANH3_CONN, ORACLE)
    print("diff_test: %d cases, %d differences, %d unexpected" % (
        t1 + t2, d1 + d2, len(u1) + len(u2)))
    return 1 if (u1 or u2) else 0


if __name__ == "__main__":
    sys.exit(main())
