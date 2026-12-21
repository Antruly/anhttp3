#!/usr/bin/env python3
"""Generate tests/bench/bench_data.bin shared by the nghttp3 and anhttp3
benchmark binaries."""
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import corpus
from huffman_py import huffman_encode


def fields_blob(fields):
    body = bytearray()
    spans = bytearray()
    for n, v in fields:
        noff = len(body)
        body += n
        voff = len(body)
        body += v
        spans += struct.pack("<IIII", noff, len(n), voff, len(v))
    return bytes(body), bytes(spans)


def build():
    browser_fields = [
        (b":method", b"GET"),
        (b":scheme", b"https"),
        (b":path", b"/api/v1/items?x=1&y=2"),
        (b":authority", b"example.com"),
        (b"user-agent", b"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
        (b"accept", b"text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"),
        (b"accept-language", b"en-US,en;q=0.9"),
        (b"accept-encoding", b"gzip, deflate, br"),
        (b"sec-ch-ua", b'"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"'),
        (b"sec-ch-ua-mobile", b"?0"),
        (b"sec-ch-ua-platform", b'"Linux"'),
        (b"sec-fetch-site", b"none"),
        (b"sec-fetch-mode", b"navigate"),
        (b"sec-fetch-user", b"?1"),
        (b"x-custom-header", b"custom-value-1234567890"),
    ]
    assert len(browser_fields) == 15
    # Dynamic table preload for browser decode
    es = corpus.es_capacity(4096)
    es += corpus.es_insert_name_static(0, b"example.com", hval=True)
    es += corpus.es_insert_lit(b"sec-ch-ua-platform", b'"Linux"', hname=True, hval=True)
    es += corpus.es_insert_lit(b"x-custom-header", b"custom-value-1234567890", hname=True, hval=True)
    # RIC=3, Base=3; dynamic abs0..2 -> relative indexes 2,1,0
    blk = corpus.qblock_prefix(3, 3, 4096)
    blk += corpus.fl_indexed_static(17)  # :method GET
    blk += corpus.fl_indexed_static(23)  # :scheme https
    blk += corpus.fl_lit_name_static(1, b"/api/v1/items?x=1&y=2", huff=True)
    blk += corpus.fl_indexed_dyn(2)      # :authority example.com (abs0)
    blk += corpus.fl_lit_name_static(95, browser_fields[4][1], huff=True)  # user-agent
    blk += corpus.fl_lit_name_static(29, browser_fields[5][1], huff=True)  # accept
    blk += corpus.fl_lit_name_static(72, browser_fields[6][1], huff=True)  # accept-language
    blk += corpus.fl_lit_name_static(31, browser_fields[7][1], huff=True)  # accept-encoding
    blk += corpus.fl_lit_literal(b"sec-ch-ua", browser_fields[8][1], hname=False, hval=True)
    blk += corpus.fl_lit_literal(b"sec-ch-ua-mobile", b"?0", hname=False, hval=True)
    blk += corpus.fl_indexed_dyn(1)      # sec-ch-ua-platform (abs1)
    blk += corpus.fl_lit_literal(b"sec-fetch-site", b"none", hname=False, hval=True)
    blk += corpus.fl_lit_literal(b"sec-fetch-mode", b"navigate", hname=False, hval=True)
    blk += corpus.fl_lit_literal(b"sec-fetch-user", b"?1", hname=False, hval=True)
    blk += corpus.fl_indexed_dyn(0)      # x-custom-header (abs2)
    browser_block = blk

    fields100 = []
    for i in range(100):
        n = ("x-bench-header-%03d" % i).encode()
        v = ("value-%03d-abcdefghijklmnopqrstuvwxyz" % i).encode()
        fields100.append((n, v))
    block100 = corpus.qblock_prefix(0, 0, 4096)
    for n, v in fields100:
        block100 += corpus.fl_lit_literal(n, v, hname=True, hval=True)
    body100, spans100 = fields_blob(fields100)
    body_b, spans_b = fields_blob(browser_fields)

    raw_text = (b"The quick brown fox jumps over the lazy dog. 0123456789 "
                b"HTTP/3 QPACK Huffman benchmark payload; " * 64)[:4096]
    huff_enc = huffman_encode(raw_text)
    assert len(raw_text) == 4096

    blocked_block = (corpus.qblock_prefix(1, 0, 4096)
                     + corpus.fl_indexed_postbase(0)
                     + corpus.fl_indexed_static(1)
                     + corpus.fl_indexed_static(17)
                     + corpus.fl_lit_name_static(0, b"example.com"))
    blocked_es = corpus.es_capacity(4096) + corpus.es_insert_lit(b"x-a", b"b")

    settings_ctrl = corpus.qint(0) + corpus.h3_frame(4, b"")
    headers_frame = corpus.h3_frame(1, corpus.static_request_block())
    data_frame = corpus.h3_frame(0, b"hello")
    # frame_parse_stream: request stream with 1 HEADERS + 200 DATA + 200 unknown frames
    fs = bytearray()
    fs += headers_frame
    for i in range(200):
        fs += corpus.h3_frame(0, b"12345678")
        fs += corpus.h3_frame(0x21, b"abcd")
    frame_stream = bytes(fs)

    enc_stream_parts = [corpus.es_capacity(4096)]
    for i in range(64):
        enc_stream_parts.append(corpus.es_insert_lit(b"x-key", ("val-%02d" % i).encode(), hval=True))
        enc_stream_parts.append(corpus.es_duplicate(0))
    encoder_stream_bench = b"".join(enc_stream_parts)

    never_block = corpus.qblock_prefix(0, 0, 4096)
    for n, v in fields100:
        never_block += corpus.fl_lit_literal(n, v, hname=True, hval=True,
                                             never=True)

    sections = [
        es,
        browser_block,
        block100,
        huff_enc,
        body_b,
        spans_b,
        body100,
        spans100,
        blocked_block,
        blocked_es,
        settings_ctrl,
        headers_frame,
        data_frame,
        frame_stream,
        encoder_stream_bench,
        never_block,
    ]
    out = bytearray()
    out += struct.pack("<I", len(sections))
    for s in sections:
        out += struct.pack("<I", len(s)) + s
    # trailer metadata: raw huffman length, browser field count, 100 field count
    out += struct.pack("<III", len(raw_text), len(browser_fields), len(fields100))
    return bytes(out)


def main():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bench_data.bin")
    data = build()
    with open(path, "wb") as f:
        f.write(data)
    print("wrote", path, len(data), "bytes")


if __name__ == "__main__":
    main()
