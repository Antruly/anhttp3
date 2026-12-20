"""Deterministic corpora for differential, split-invariance and fuzz tests."""
import random
import struct
from huffman_py import huffman_encode

# ---------------------------------------------------------------- QUIC/QPACK ints

def hx(b: bytes) -> str:
    return b.hex() if b else "-"


def qint(v: int) -> bytes:
    """QUIC variable-length integer."""
    if v < 64:
        return bytes([v])
    if v < 16384:
        return struct.pack(">H", 0x4000 | v)
    if v < (1 << 30):
        return struct.pack(">I", 0x80000000 | v)
    return struct.pack(">Q", 0xC000000000000000 | v)


def qint_read(data: bytes, pos: int):
    first = data[pos]
    tag = first >> 6
    n = 1 << tag
    if pos + n > len(data):
        return None, pos
    v = first & 0x3F
    for i in range(1, n):
        v = (v << 8) | data[pos + i]
    return v, pos + n


def pint(first: int, value: int, prefix: int) -> bytes:
    """RFC 7541/9204 prefixed integer."""
    k = (1 << prefix) - 1
    if value < k:
        return bytes([(first & ~k) | value])
    out = bytearray([(first & ~k) | k])
    n = value - k
    while n >= 128:
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    out.append(n)
    return bytes(out)


def qp_str(s: bytes, huff: bool = False) -> bytes:
    if huff:
        enc = huffman_encode(s)
        return pint(0x80, len(enc), 7) + enc
    return pint(0x00, len(s), 7) + s


def qblock_prefix(ric: int, base: int, max_cap: int) -> bytes:
    if ric == 0:
        return pint(0, 0, 8) + pint(0, 0, 7)
    max_entries = max_cap // 32
    full = 2 * max_entries
    enc_ric = (ric % full) + 1 if full else 1
    out = pint(0, enc_ric, 8)
    if base >= ric:
        out += pint(0, base - ric, 7)
    else:
        out += pint(0x80, ric - base - 1, 7)
    return out


# QPACK field-line builders
def fl_indexed_static(idx: int) -> bytes:
    return pint(0xC0, idx, 6)

def fl_indexed_dyn(rel: int) -> bytes:
    return pint(0x80, rel, 6)

def fl_indexed_postbase(idx: int) -> bytes:
    return pint(0x10, idx, 4)

def fl_lit_name_static(idx: int, value: bytes, huff=False) -> bytes:
    return pint(0x50, idx, 4) + qp_str(value, huff)

def fl_lit_name_dyn(rel: int, value: bytes, huff=False) -> bytes:
    return pint(0x40, rel, 4) + qp_str(value, huff)

def fl_lit_name_postbase(idx: int, value: bytes, huff=False) -> bytes:
    return pint(0x00, idx, 3) + qp_str(value, huff)

def fl_lit_literal(name: bytes, value: bytes, hname=False, hval=False, never=False) -> bytes:
    first = 0x20 | (0x10 if never else 0) | (0x08 if hname else 0)
    out = pint(first, len(huffman_encode(name)) if hname else len(name), 3)
    out += huffman_encode(name) if hname else name
    out += qp_str(value, hval)
    return out

def fl_never_static(idx: int, value: bytes) -> bytes:
    return pint(0x70, idx, 4) + qp_str(value)

# QPACK encoder stream instructions
def es_capacity(cap: int) -> bytes:
    return pint(0x20, cap, 5)

def es_insert_lit(name: bytes, value: bytes, hname=False, hval=False) -> bytes:
    first = 0x40 | (0x20 if hname else 0)
    n = huffman_encode(name) if hname else name
    out = pint(first, len(n), 5) + n + qp_str(value, hval)
    return out

def es_insert_name_static(idx: int, value: bytes, hval=False) -> bytes:
    return pint(0xC0, idx, 6) + qp_str(value, hval)

def es_insert_name_dyn(rel: int, value: bytes, hval=False) -> bytes:
    return pint(0x80, rel, 6) + qp_str(value, hval)

def es_duplicate(rel: int) -> bytes:
    return pint(0x00, rel, 5)

# QPACK decoder stream instructions
def ds_ack(stream_id: int) -> bytes:
    return pint(0x80, stream_id, 7)

def ds_cancel(stream_id: int) -> bytes:
    return pint(0x40, stream_id, 6)

def ds_inc(n: int) -> bytes:
    return pint(0x00, n, 6)

# HTTP/3 frames
def h3_frame(ftype: int, payload: bytes) -> bytes:
    return qint(ftype) + qint(len(payload)) + payload

def settings_payload(entries):
    return b"".join(qint(k) + qint(v) for k, v in entries)

def magic_header_fields(version=0):
    return [
        (b":method", b"GET"),
        (b":scheme", b"https"),
        (b":path", b"/"),
        (b":authority", b"example.com"),
    ]

def static_request_block(extra: bytes = b"", max_cap=4096) -> bytes:
    b = qblock_prefix(0, 0, max_cap)
    b += fl_indexed_static(1)   # :path /
    b += fl_indexed_static(17)  # :method GET
    b += fl_indexed_static(23)  # :scheme https
    b += fl_lit_name_static(0, b"example.com")  # :authority
    return b + extra

def static_response_block(status=b"200", extra=b"", max_cap=4096) -> bytes:
    b = qblock_prefix(0, 0, max_cap)
    # :status literal with static name ref (index 24 is :status 103; use literal)
    b += fl_lit_name_static(24, status)
    return b + extra

# ---------------------------------------------------------------- QPACK cases

def qpack_decoder_cases():
    """Return list of (name, script_lines) differential QPACK decoder cases."""
    cases = []
    def add(name, cmds):
        lines = ["qdec_new 0 4096 10"] + cmds + ["qdec_free 0"]
        cases.append((name, lines))

    # RFC 9204 Appendix B exchange
    add("rfc_b1", [
        "qdec_enc 0 0 0000510b2f696e6465782e68746d6c",
        "qdec_ds 0",
    ])
    enc2 = es_capacity(220) + es_insert_name_static(0, b"www.example.com") + es_insert_name_static(1, b"/sample/path")
    add("rfc_b2_b5", [
        "qdec_es 0 " + enc2.hex(),
        "qdec_enc 0 4 03811011",
        "qdec_ds 0",
        "qdec_es 0 " + es_insert_lit(b"custom-key", b"custom-value").hex(),
        "qdec_ds 0",
        "qdec_enc 0 8 050080c181",
        "qdec_cancel 0 8",
        "qdec_ds 0",
        "qdec_es 0 " + es_duplicate(2).hex(),
        "qdec_enc 0 12 050080c181",
        "qdec_ds 0",
        "qdec_es 0 " + es_insert_name_dyn(1, b"custom-value2").hex(),
        "qdec_es 0 " + es_insert_lit("custom-key".encode(), b"custom-value2").hex(),
        "qdec_ds 0",
    ])
    # Huffman literal values / names
    add("huffman_fields", [
        "qdec_enc 0 0 " + (qblock_prefix(0, 0, 4096) + fl_lit_literal(b"x-test", b"hello world", hval=True)
                          + fl_lit_name_static(0, b"www.example.com", huff=True)).hex(),
    ])
    # Dynamic table operations with ack / no ack
    add("dynamic_basic", [
        "qdec_es 0 " + (es_capacity(128) + es_insert_lit(b"x-a", b"1") + es_insert_lit(b"x-b", b"2")).hex(),
        "qdec_enc 0 0 " + (qblock_prefix(2, 2, 4096) + fl_indexed_dyn(0) + fl_indexed_postbase(0) + fl_lit_name_dyn(1, b"3")).hex(),
        "qdec_ds 0",
    ])
    # Blocked then resume
    add("blocked_resume", [
        "qdec_enc 0 4 0280c1d1d7500b6578616d706c652e636f6d10",
        "qdec_es 0 " + (es_capacity(4096) + es_insert_lit(b"x-a", b"b")).hex(),
        "qdec_resume 0 4",
        "qdec_ds 0",
    ])
    # Invalid: RIC nonzero when max cap 0
    cases.append(("bad_ric_zero_cap", ["qdec_new 0 0 10", "qdec_enc 0 0 0100d1", "qdec_free 0"]))
    # Invalid: capacity > hard max
    add("cap_too_large", ["qdec_es 0 " + es_capacity(8192).hex()])
    # Invalid: index out of static table
    add("static_oob", ["qdec_enc 0 0 " + (qblock_prefix(0, 0, 4096) + fl_indexed_static(99)).hex()])
    add("static_oob_2", ["qdec_enc 0 0 " + (qblock_prefix(0, 0, 4096) + fl_indexed_static(130)).hex()])
    # Invalid: dynamic index before insert/evicted
    add("dyn_evicted", [
        "qdec_es 0 " + (es_capacity(64) + es_insert_lit(b"a", b"b") + es_insert_lit(b"c", b"d")).hex(),
        "qdec_enc 0 0 " + (qblock_prefix(2, 2, 4096) + fl_indexed_postbase(0)).hex(),
    ])
    # Invalid: bad Huffman EOS/padding
    add("bad_huffman", ["qdec_enc 0 0 " + (qblock_prefix(0, 0, 4096) + fl_lit_name_static(0, b"" , huff=False) + b"\x50\x83\xff\xff\xff").hex()])
    # Invalid: truncated prefix / block
    add("truncated_block", ["qdec_enc 0 0 00"])
    add("empty_block", ["qdec_enc 0 0 -"])
    # Invalid: literal with literal name incomplete string
    add("truncated_literal", ["qdec_enc 0 0 " + (qblock_prefix(0, 0, 4096) + b"\x20\x05abc").hex()])
    # Invalid: prefix integer overflow in RIC
    add("overflow_ric", ["qdec_enc 0 0 " + (b"\xff" + b"\xff" * 12).hex()])
    # Invalid: post-base base underflow
    add("base_underflow", ["qdec_enc 0 0 " + (qblock_prefix(1, 0, 4096) + b"\x10" + b"\x00").hex()])
    # invalid encoder stream instruction: insert with index OOB
    add("es_oob_static", ["qdec_es 0 " + es_insert_name_static(200, b"x").hex()])
    add("es_oob_dyn", ["qdec_es 0 " + es_insert_name_dyn(0, b"x").hex()])
    add("es_dup_oob", ["qdec_es 0 " + es_duplicate(0).hex()])
    # entry larger than capacity
    add("es_entry_too_large", ["qdec_es 0 " + (es_capacity(32) + es_insert_lit(b"abc", b"def")).hex()])
    # truncated encoder stream then remainder (split)
    whole = es_capacity(4096) + es_insert_lit(b"x-a", b"b") + es_insert_name_static(0, b"example.org")
    add("es_split_2", [
        "qdec_es 0 " + whole[:2].hex(),
        "qdec_es 0 " + whole[2:5].hex(),
        "qdec_es 0 " + whole[5:].hex(),
        "qdec_enc 0 0 " + (qblock_prefix(2, 2, 4096) + fl_indexed_dyn(0) + fl_indexed_postbase(1)).hex(),
    ])

    rng = random.Random(9204)
    # Structured random valid-ish exchanges
    for ci in range(700):
        cap = rng.choice([0, 32, 64, 128, 220, 512, 4096])
        max_blocked = rng.choice([0, 1, 2, 10])
        cmds = []
        # choose effective capacity <= cap
        ecap = rng.choice([0, cap])
        stream = b""
        if ecap > 0:
            stream += es_capacity(ecap)
            for _ in range(rng.randint(0, 5)):
                kind = rng.randrange(4)
                nm = rng.choice([b"x-a", b"x-b", b"cookie", b"user-agent", b"accept", b"custom-key"])
                vl = rng.choice([b"v", b"hello", b"1234567890", b"c" * 40])
                hv = rng.choice([False, True])
                hn = rng.choice([False, True])
                if kind == 0:
                    stream += es_insert_lit(nm, vl, hn, hv)
                elif kind == 1:
                    stream += es_insert_name_static(rng.randrange(0, 99), vl, hv)
                elif kind == 2:
                    stream += es_insert_name_dyn(0, vl, hv)
                else:
                    # duplicate an existing entry only if any may exist; use rel0
                    stream += es_duplicate(0)
        n_entries = 0
        # We do not track entries exactly; decode attempts will mostly test errors too.
        if stream:
            # split randomly in at most 3 chunks
            parts = []
            pos = 0
            while pos < len(stream):
                step = rng.randint(1, max(1, len(stream) - pos))
                parts.append(stream[pos:pos + step])
                pos += step
            for part in parts:
                cmds.append("qdec_es 0 " + hx(part))
        for bi in range(rng.randint(1, 3)):
            sid = rng.randrange(0, 16) * 4
            ric = rng.choice([0, 0, 1, 2, 3, rng.randrange(0, 8)])
            base = rng.choice([0, ric, max(0, ric - 1), ric + 1])
            blk = qblock_prefix(ric, base, 4096)
            for _ in range(rng.randint(0, 4)):
                r = rng.randrange(6)
                if r == 0:
                    blk += fl_indexed_static(rng.randrange(0, 99))
                elif r == 1:
                    blk += fl_indexed_dyn(rng.randrange(0, 4))
                elif r == 2:
                    blk += fl_indexed_postbase(rng.randrange(0, 4))
                elif r == 3:
                    blk += fl_lit_name_static(rng.randrange(0, 99), rng.choice([b"", b"x", b"hello"]), rng.choice([False, True]))
                elif r == 4:
                    blk += fl_lit_name_dyn(rng.randrange(0, 4), rng.choice([b"", b"y"]), rng.choice([False, True]))
                else:
                    blk += fl_lit_literal(rng.choice([b"x-k", b"cookie"]), rng.choice([b"z", b"www.example.com"]), rng.choice([False, True]), rng.choice([False, True]))
            cmds.append("qdec_enc 0 %d %s" % (sid, hx(blk)))
            if rng.random() < 0.5:
                cmds.append("qdec_resume 0 %d" % sid)
            if rng.random() < 0.5:
                cmds.append("qdec_ds 0")
        add("rand_%03d" % ci, cmds)

    # Mutation / truncation / random fuzz cases
    def mutate(data: bytes):
        if not data:
            return bytes([rng.randrange(256)])
        b = bytearray(data)
        op = rng.randrange(4)
        if op == 0:
            p = rng.randrange(len(b))
            b[p] ^= 1 << rng.randrange(8)
        elif op == 1:
            b = b[:rng.randrange(len(b))]
        elif op == 2:
            p = rng.randrange(len(b) + 1)
            b[p:p] = bytes([rng.randrange(256)])
        else:
            b[rng.randrange(len(b))] = rng.randrange(256)
        return bytes(b)

    for ci in range(1400):
        cmds = []
        es = es_capacity(4096) + es_insert_lit(b"x-a", b"b") + es_insert_name_static(1, b"/x")
        mode = rng.randrange(5)
        if mode == 0:
            # fuzz encoder stream
            es_bad = mutate(es)
            cmds.append("qdec_es 0 " + hx(es_bad))
            cmds.append("qdec_enc 0 0 " + hx(qblock_prefix(1, 1, 4096) + fl_indexed_dyn(0)))
        elif mode == 1:
            cmds.append("qdec_es 0 " + hx(es))
            blk = qblock_prefix(2, 2, 4096) + fl_indexed_dyn(0) + fl_indexed_postbase(1)
            cmds.append("qdec_enc 0 0 " + hx(mutate(blk)))
        elif mode == 2:
            cmds.append("qdec_es 0 " + hx(es))
            blk = qblock_prefix(rng.randrange(1, 300), rng.randrange(0, 5), 4096) + fl_lit_literal(b"x", b"y")
            cmds.append("qdec_enc 0 0 " + hx(blk))
        elif mode == 3:
            # pure random bytes
            n = rng.randrange(0, 12)
            rb = bytes(rng.randrange(256) for _ in range(n))
            if rng.random() < 0.5:
                cmds.append("qdec_es 0 " + hx(rb))
            else:
                cmds.append("qdec_enc 0 0 " + hx(rb))
        else:
            # prefix integer overflow / huge length
            raw = bytes([0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x7F])
            cmds.append("qdec_enc 0 0 " + hx(raw))
        add("fuzz_%03d" % ci, cmds)
    return cases


# ---------------------------------------------------------------- H3 conn cases

def h3_varint_get(data, pos=0):
    return qint_read(data, pos)


def conn_case_script(role, cmds, cap=4096, blocked=10):
    return ["conn_new 0 %d %d %d 18446744073709551615" % (role, cap, blocked)] + cmds + ["conn_free 0"]


def conn_cases():
    cases = []
    def add(name, role, cmds, cap=4096, blocked=10):
        cases.append((name, conn_case_script(role, cmds, cap, blocked)))

    settings_empty = qint(0) + h3_frame(4, b"")
    # server basics
    req_block = static_request_block()
    add("server_basic", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, req_block).hex(),
        "conn_recv 0 0 " + h3_frame(0, b"hello").hex(),
        "conn_fin 0 0",
    ])
    add("server_basic_split_headers_feed", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, req_block).hex()[:10],
        "conn_recv 0 0 " + h3_frame(1, req_block).hex()[10:],
        "conn_recv 0 0 " + h3_frame(0, b"").hex(),
        "conn_fin 0 0",
    ])
    # Unknown frames ignored
    add("unknown_frames", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(0x21, b"abc").hex(),
        "conn_recv 0 0 " + h3_frame(1, req_block).hex(),
        "conn_recv 0 0 " + h3_frame(0x7f, b"").hex(),
        "conn_recv 0 0 " + h3_frame(0, b"x").hex(),
        "conn_fin 0 0",
    ])
    # Settings values + unknown + subsequent encoder stream
    settings_vals = settings_empty + qint(2) + h3_frame(4, settings_payload([(1, 4096), (7, 10), (0x21, 12345)]))
    add("settings_values", 1, [
        "conn_recv 0 2 " + settings_vals.hex(),
        "conn_recv 0 0 " + h3_frame(1, req_block).hex(),
        "conn_fin 0 0",
    ])
    # Duplicate / forbidden / bad settings
    for nm, payload in [
        ("dup_setting", settings_payload([(1, 4096), (1, 0)])),
        ("forbidden_2", settings_payload([(2, 1)])),
        ("forbidden_3", settings_payload([(3, 0)])),
        ("forbidden_4", settings_payload([(4, 0)])),
        ("forbidden_5", settings_payload([(5, 0)])),
        ("connect_bad", settings_payload([(8, 2)])),
        ("datagram_bad", settings_payload([(51, 2)])),
        ("truncated_setting", b"\x01"),
    ]:
        add("settings_" + nm, 1, [
            "conn_recv 0 2 " + (qint(0) + h3_frame(4, payload)).hex(),
        ])
    add("settings_connect_bad_client", 0, [
        "conn_recv 0 3 " + (qint(0) + h3_frame(4, settings_payload([(8, 2)]))).hex(),
    ])
    add("settings_connect_ok_client", 0, [
        "conn_recv 0 3 " + (qint(0) + h3_frame(4, settings_payload([(8, 1)]))).hex(),
    ])
    # Control stream errors
    add("ctrl_missing_settings", 1, ["conn_recv 0 2 " + (qint(0) + h3_frame(0, b"x")).hex()])
    add("ctrl_second_settings", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 2 " + h3_frame(4, b"").hex(),
    ])
    add("ctrl_data_unexpected", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 2 " + h3_frame(0, b"").hex(),
    ])
    add("ctrl_headers_unexpected", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 2 " + h3_frame(1, req_block).hex(),
    ])
    add("ctrl_h2_frame_unexpected", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 2 " + h3_frame(8, b"\x00\x00\x00\x01").hex(),
    ])
    add("ctrl_goaway_empty", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 2 " + h3_frame(7, b"").hex(),
    ])
    add("ctrl_goaway_extra", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 2 " + h3_frame(7, qint(0) + b"x").hex(),
    ])
    add("ctrl_fin_critical", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_fin 0 2",
    ])
    add("dual_control_stream", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 10 " + (qint(0) + h3_frame(4, b"")).hex(),
    ])
    add("wrong_uni_direction", 1, [
        "conn_recv 0 15 " + (qint(0) + h3_frame(4, b"")).hex(),
    ])
    add("server_bidi_initiator", 1, [
        "conn_recv 0 1 " + h3_frame(1, req_block).hex(),
    ])
    add("empty_unknown_uni", 1, ["conn_fin 0 6"])
    add("unknown_uni_then_fin", 1, [
        "conn_recv 0 6 " + qint(0x21).hex(),
        "conn_fin 0 6",
    ])
    add("unknown_uni_type_ignore", 1, [
        "conn_recv 0 6 " + (qint(0x21) + b"garbage").hex(),
        "conn_fin 0 6",
    ])
    # GOAWAY monotonic (server receives client goaway push id, then client conn receives server stream ids)
    add("goaway_server_two", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 2 " + h3_frame(7, qint(4)).hex(),
        "conn_recv 0 2 " + h3_frame(7, qint(2)).hex(),
        "conn_recv 0 2 " + h3_frame(7, qint(3)).hex(),
    ])
    add("goaway_client", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 3 " + h3_frame(7, qint(16)).hex(),
        "conn_recv 0 3 " + h3_frame(7, qint(12)).hex(),
        "conn_recv 0 3 " + h3_frame(7, qint(20)).hex(),
    ])
    add("goaway_client_bad_id", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 3 " + h3_frame(7, qint(5)).hex(),
    ])
    add("max_push_client_unexpected", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 3 " + h3_frame(13, qint(4)).hex(),
    ])
    add("max_push_server", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 2 " + h3_frame(13, qint(4)).hex(),
        "conn_recv 0 2 " + h3_frame(13, qint(6)).hex(),
    ])
    add("max_push_server_reduce", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 2 " + h3_frame(13, qint(4)).hex(),
        "conn_recv 0 2 " + h3_frame(13, qint(2)).hex(),
    ])
    add("cancel_push_no_max", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 2 " + h3_frame(3, qint(0)).hex(),
    ])
    add("cancel_push_ok", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 2 " + h3_frame(13, qint(4)).hex(),
        "conn_recv 0 2 " + h3_frame(3, qint(2)).hex(),
    ])
    # Frame sequencing on request stream
    add("req_data_before_headers", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(0, b"hi").hex(),
    ])
    add("req_settings_on_bidi", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(4, b"").hex(),
    ])
    add("req_truncated_data_fin", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, req_block).hex(),
        "conn_recv_fin 0 0 " + b"\x00\x05ab".hex(),
    ])
    add("req_partial_type_fin", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv_fin 0 0 c0",
    ])
    add("req_empty_fin_incomplete", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_fin 0 0",
    ])
    add("req_no_final_headers_fin", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_fin 0 0",
    ])
    # Content-length rules
    cl_block = static_request_block(b"" )[:-0] if False else None
    # request with content-length: 5
    req_cl_block = qblock_prefix(0, 0, 4096) + fl_indexed_static(1) + fl_indexed_static(17) + fl_indexed_static(23) + fl_lit_name_static(0, b"example.com") + fl_lit_name_static(4, b"5")
    add("req_cl_ok", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, req_cl_block).hex(),
        "conn_recv 0 0 " + h3_frame(0, b"hello").hex(),
        "conn_fin 0 0",
    ])
    add("req_cl_missing_data", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, req_cl_block).hex(),
        "conn_fin 0 0",
    ])
    add("req_cl_too_much_data", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, req_cl_block).hex(),
        "conn_recv 0 0 " + h3_frame(0, b"hello!").hex(),
    ])
    add("req_cl_bad_value", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0,0,4096) + fl_indexed_static(1) + fl_indexed_static(17) + fl_indexed_static(23) + fl_lit_name_static(0, b"example.com") + fl_lit_name_static(4, b"abc")).hex(),
    ])
    add("req_trailers_then_data", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, req_block).hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096) + fl_lit_literal(b"x-trailer", b"1")).hex(),
        "conn_recv 0 0 " + h3_frame(0, b"late").hex(),
    ])
    add("req_third_headers", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, req_block).hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096) + fl_lit_literal(b"x-trailer", b"1")).hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096) + fl_lit_literal(b"x-trailer", b"2")).hex(),
    ])
    # Malformed header semantics
    def hdr_req(extra_headers=None, omit=(), order=None):
        fields = [
            ("path", fl_indexed_static(1)),
            ("method", fl_indexed_static(17)),
            ("scheme", fl_indexed_static(23)),
            ("authority", fl_lit_name_static(0, b"example.com")),
        ]
        if omit:
            fields = [f for f in fields if f[0] not in omit]
        if order is not None:
            fields = [fields[i] for i in order]
        b = qblock_prefix(0, 0, 4096)
        for _, rep in fields:
            b += rep
        if extra_headers:
            b += extra_headers
        return b
    add("req_missing_method", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, hdr_req(omit=("method",))).hex(),
    ])
    add("req_missing_scheme", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, hdr_req(omit=("scheme",))).hex(),
    ])
    add("req_missing_path", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, hdr_req(omit=("path",))).hex(),
    ])
    add("req_missing_authority", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, hdr_req(omit=("authority",))).hex(),
    ])
    add("req_dup_method", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, hdr_req(extra_headers=fl_indexed_static(17))).hex(),
    ])
    add("req_pseudo_after_regular", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, hdr_req(extra_headers=fl_lit_literal(b"x-a", b"b") + fl_indexed_static(17))).hex(),
    ])
    add("req_uppercase_name", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, hdr_req(extra_headers=fl_lit_literal(b"X-Bad", b"1"))).hex(),
    ])
    add("req_forbidden_connection", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, hdr_req(extra_headers=fl_lit_literal(b"connection", b"close"))).hex(),
    ])
    add("req_te_bad", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, hdr_req(extra_headers=fl_lit_literal(b"te", b"gzip"))).hex(),
    ])
    add("req_te_ok", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, hdr_req(extra_headers=fl_lit_literal(b"te", b"trailers"))).hex(),
        "conn_fin 0 0",
    ])
    add("req_pseudo_response_status", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, hdr_req(extra_headers=fl_lit_name_static(24, b"200"))).hex(),
    ])
    add("req_bad_value_ctl", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, hdr_req(extra_headers=fl_lit_literal(b"x-a", b"a\x01b"))).hex(),
    ])
    add("req_host_header", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0,0,4096) + fl_indexed_static(1) + fl_indexed_static(17) + fl_indexed_static(23) + fl_lit_literal(b"host", b"example.com")).hex(),
        "conn_fin 0 0",
    ])
    # QPACK errors on request stream
    add("req_qpack_bad_block", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, b"\x00\x00\xc1\xd1").hex(),
    ])
    add("req_qpack_blocked_flush", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(1, 0, 4096) + fl_indexed_postbase(0) + fl_indexed_static(1) + fl_indexed_static(17) + fl_indexed_static(23) + fl_lit_name_static(0, b"example.com")).hex(),
        "conn_recv 0 0 " + h3_frame(0, b"hello").hex(),
        "conn_fin 0 0",
    ])
    add("req_qpack_blocked_then_insert", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(1, 0, 4096) + fl_indexed_postbase(0) + fl_indexed_static(1) + fl_indexed_static(17) + fl_indexed_static(23) + fl_lit_name_static(0, b"example.com")).hex(),
        "conn_recv 0 0 " + h3_frame(0, b"hello").hex(),
        "conn_fin 0 0",
        "conn_recv 0 6 " + (qint(2) + es_capacity(4096) + es_insert_lit(b"x-a", b"b")).hex(),
    ])
    # Encoder stream errors via conn
    add("conn_es_bad_capacity", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 6 " + (qint(2) + es_capacity(999999)).hex(),
    ])
    add("conn_es_bad_instruction", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 6 " + (qint(2) + b"\x20\x1f\xff\xff\xff\xff").hex(),
    ])
    # Decoder stream (peer sends acks to our encoder) basic
    add("conn_decoder_stream_bad", 1, [
        "conn_recv 0 2 " + settings_empty.hex(),
        "conn_recv 0 10 " + (qint(3) + b"\x00").hex(),  # stream type 3 + insert count inc 0 -> error
    ])
    # Client response cases
    resp_blk = static_response_block(b"200")
    resp_cl_blk = qblock_prefix(0, 0, 4096) + fl_lit_name_static(24, b"200") + fl_lit_name_static(4, b"5")
    add("client_response_ok", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, resp_cl_blk).hex(),
        "conn_recv 0 0 " + h3_frame(0, b"hello").hex(),
        "conn_fin 0 0",
    ])
    add("client_head_response", 0, [
        "conn_set_method 0 0 1 0",
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, resp_cl_blk).hex(),
        "conn_fin 0 0",
    ])
    add("client_204_response", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096) + fl_lit_name_static(24, b"204")).hex(),
        "conn_fin 0 0",
    ])
    add("client_204_with_data", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096) + fl_lit_name_static(24, b"204")).hex(),
        "conn_recv 0 0 " + h3_frame(0, b"x").hex(),
    ])
    add("client_1xx_then_final", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096) + fl_lit_name_static(24, b"103")).hex(),
        "conn_recv 0 0 " + h3_frame(1, resp_blk).hex(),
        "conn_fin 0 0",
    ])
    add("client_1xx_only_fin", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096) + fl_lit_name_static(24, b"103")).hex(),
        "conn_fin 0 0",
    ])
    add("client_data_during_1xx", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096) + fl_lit_name_static(24, b"103")).hex(),
        "conn_recv 0 0 " + h3_frame(0, b"x").hex(),
    ])
    add("client_second_final_as_trailer", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, resp_blk).hex(),
        "conn_recv 0 0 " + h3_frame(1, resp_blk).hex(),
    ])
    add("client_trailers_ok", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, resp_blk).hex(),
        "conn_recv 0 0 " + h3_frame(0, b"abc").hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096) + fl_lit_literal(b"x-tr", b"v")).hex(),
        "conn_fin 0 0",
    ])
    add("client_204_cl_zero_ok", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096) + fl_lit_name_static(24, b"204") + fl_lit_name_static(4, b"0")).hex(),
        "conn_fin 0 0",
    ])
    add("client_204_cl_nonzero", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096) + fl_lit_name_static(24, b"204") + fl_lit_name_static(4, b"5")).hex(),
    ])
    add("client_304_with_cl", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096) + fl_lit_name_static(24, b"304") + fl_lit_name_static(4, b"5")).hex(),
        "conn_fin 0 0",
    ])
    add("client_bad_status_101", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096) + fl_lit_name_static(24, b"101")).hex(),
    ])
    add("client_bad_status", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096) + fl_lit_name_static(24, b"2x0")).hex(),
    ])
    add("client_no_status", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, qblock_prefix(0, 0, 4096)).hex(),
    ])
    add("client_cl_mismatch", 0, [
        "conn_recv 0 3 " + settings_empty.hex(),
        "conn_recv 0 0 " + h3_frame(1, resp_cl_blk).hex(),
        "conn_recv 0 0 " + h3_frame(0, b"hi").hex(),
        "conn_fin 0 0",
    ])
    # stream creation direction errors for client
    add("client_server_uni_ok", 0, ["conn_recv 0 3 " + settings_empty.hex()])
    add("client_wrong_uni_direction", 0, ["conn_recv 0 14 " + (qint(0) + h3_frame(4, b"")).hex()])
    # random fuzz conn cases with mutations of valid frame streams
    rng = random.Random(9114)
    base_streams = [
        settings_empty + h3_frame(1, req_block) + h3_frame(0, b"abc"),
        settings_empty + h3_frame(1, resp_blk) + h3_frame(0, b"xy"),
        settings_empty + h3_frame(1, req_cl_block) + h3_frame(0, b"hello"),
    ]
    for ci in range(800):
        role = rng.randrange(2)
        stream = bytearray(rng.choice(base_streams))
        op = rng.randrange(4)
        if op == 0 and stream:
            stream[rng.randrange(len(stream))] ^= 1 << rng.randrange(8)
        elif op == 1 and stream:
            del stream[rng.randrange(len(stream)):]
        elif op == 2:
            p = rng.randrange(len(stream) + 1)
            stream[p:p] = bytes([rng.randrange(256)])
        else:
            stream = bytearray(rng.randrange(256) for _ in range(rng.randrange(0, 20)))
        # feed control stream then stream 0 (server peer 2 / client peer 3)
        cmds = [
            "conn_recv 0 %d %s" % (2 if role == 1 else 3, hx(bytes(stream))),
            "conn_recv 0 0 %s" % hx(bytes(stream)),
        ]
        add("conn_fuzz_%03d" % ci, role, cmds)
    return cases

