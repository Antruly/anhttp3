#!/usr/bin/env python3
"""Generate src/tables.anl for RFC 9204 static table and RFC 7541 Huffman tables.

Table values are the protocol constants defined by those RFCs.  The generator
reads the same constants from the local nghttp3 reference tree so the output is
reproducible with the workspace snapshot.
"""
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parent.parent
NG = Path("/home/zwy/projects/http3-refs/nghttp3/lib")


def lit(data: bytes) -> bytes:
    out = bytearray(b'"')
    for c in data:
        if c == 0x22:
            out += b'\\"'
        elif c == 0x5C:
            out += b'\\u{5c}'
        elif c == 0x0A:
            out += b'\\n'
        elif c == 0x0D:
            out += b'\\r'
        elif c == 0x09:
            out += b'\\t'
        elif c < 0x20:
            out += ('\\u{%x}' % c).encode()
        else:
            out.append(c)
    out += b'"'
    return bytes(out)


def parse_static_entries():
    src = (NG / "nghttp3_qpack.c").read_text()
    m = re.search(r"static nghttp3_qpack_static_header stable\[\] = \{(.*?)\n\};", src, re.S)
    entries = []
    for mm in re.finditer(r'MAKE_STATIC_HD\(\s*"([^"]*)"\s*,\s*"([^"]*)"\s*,\s*[A-Z0-9_]+\s*\)', m.group(1)):
        entries.append((mm.group(1), mm.group(2)))
    assert len(entries) == 99, len(entries)
    return entries


def parse_static():
    entries = parse_static_entries()
    data = bytearray()
    meta = bytearray()
    for name, value in entries:
        noff = len(data)
        data += name.encode()
        voff = len(data)
        data += value.encode()
        meta += struct.pack("<HHHH", noff, len(name), voff, len(value))
    return bytes(data), bytes(meta)


def parse_huff():
    src = (NG / "nghttp3_qpack_huffman_data.c").read_text()
    m = re.search(r"huffman_sym_table\[\] = \{(.*?)\n\};", src, re.S)
    syms = []
    for nb, code in re.findall(r"\{\s*(\d+)\s*,\s*0x([0-9A-Fa-f]+)U?\s*\}", m.group(1)):
        syms.append((int(nb), int(code, 16)))
    assert len(syms) == 257, len(syms)
    sym_bytes = bytearray()
    len_bytes = bytearray()
    for idx, (nb, code) in enumerate(syms):
        assert nb <= 32 and code & ((1 << (32 - nb)) - 1 if nb < 32 else 0) == 0, (idx, nb, hex(code))
        sym_bytes += struct.pack("<I", code)
        len_bytes.append(nb)
    m = re.search(r"qpack_huffman_decode_table\[\]\[16\] = \{(.*?)\n\};", src, re.S)
    body = m.group(1)
    entries = re.findall(r"\{\s*0x([0-9A-Fa-f]+)\s*,\s*0x([0-9A-Fa-f]+)\s*,\s*0x([0-9A-Fa-f]+)\s*\}", body)
    assert len(entries) == 257 * 16, len(entries)
    dec = bytearray()
    for fs, fl, sy in entries:
        dec += struct.pack("<HBB", int(fs, 16), int(fl, 16), int(sy, 16))
    assert len(dec) == 16448
    return bytes(sym_bytes), bytes(len_bytes), bytes(dec)


def build_same_next(entries):
    by_name = {}
    for idx, (name, _) in enumerate(entries):
        by_name.setdefault(name, []).append(idx)
    out = [0xFFFFFFFF] * len(entries)
    for idxs in by_name.values():
        for a, b in zip(idxs, idxs[1:]):
            out[a] = b
    return b"".join(struct.pack("<I", v) for v in out)


def build_huff_root_trie(syms, peekbits=14):
    # Build binary prefix trie; nodes are internal node ids.
    nodes = []  # list of [c0,c1], child is ('leaf', sym) or int node id
    nodes.append([None, None])
    for sym, (nb, code) in enumerate(syms):
        node = 0
        for k in range(nb):
            bit = (code >> (31 - k)) & 1
            last = (k == nb - 1)
            if last:
                assert nodes[node][bit] is None, (sym, k)
                nodes[node][bit] = ("leaf", sym)
            else:
                nxt = nodes[node][bit]
                if nxt is None:
                    nxt = len(nodes)
                    nodes[node][bit] = nxt
                    nodes.append([None, None])
                else:
                    assert not isinstance(nxt, tuple), (sym, k)
                node = nxt
    assert len(nodes) < 0x7000
    # Trie table
    tbytes = bytearray()
    for nd in nodes:
        vals = []
        for ch in nd:
            assert ch is not None
            if isinstance(ch, tuple):
                vals.append(0x8000 | ch[1])
            else:
                vals.append(ch)
        tbytes += struct.pack("<HH", vals[0], vals[1])
    # Root table for 14-bit peek
    rbytes = bytearray()
    for v in range(1 << peekbits):
        node = 0
        consumed = 0
        syms = []
        c_last = 0
        while consumed < peekbits:
            bit = (v >> (peekbits - 1 - consumed)) & 1
            consumed += 1
            ch = nodes[node][bit]
            if isinstance(ch, tuple):
                sym = ch[1]
                syms.append(sym)
                node = 0
                c_last = consumed
            else:
                node = ch
        if len(syms) == 0:
            assert not isinstance(node, tuple)
            entry = (node & 0xFFFF) | (3 << 30)
        elif len(syms) == 1:
            assert syms[0] != 256
            entry = (syms[0] & 0xFF) | (c_last << 25) | (1 << 30)
        else:
            assert len(syms) == 2 and syms[0] != 256 and syms[1] != 256
            # Store the two output bytes in little-endian order in the low
            # 16 bits (sym0 | sym1 << 8) so the decoder can OR them straight
            # into a little-endian output accumulator; bits 25..29 hold the
            # consumed bit count and bits 30..31 the kind.
            entry = ((syms[0] & 0xFF) | ((syms[1] & 0xFF) << 8)
                     | (c_last << 25) | (2 << 30))
        rbytes += struct.pack("<I", entry)
    return bytes(tbytes), bytes(rbytes)


def build_huff_pair(syms):
    out = bytearray()
    for i in range(32, 127):
        nb1, c1 = syms[i]
        lsb1 = c1 >> (32 - nb1)
        for j in range(32, 127):
            nb2, c2 = syms[j]
            nb = nb1 + nb2
            if nb > 32:
                out += struct.pack("<IB3x", 0, 0)
                continue
            lsb2 = c2 >> (32 - nb2)
            out += struct.pack("<IB3x", (lsb1 << nb2) | lsb2, nb)
    return bytes(out)


def build_huff_pack(syms):
    out = bytearray()
    for nb, code in syms:
        lsb = code >> (32 - nb) if nb < 32 else code
        out += struct.pack("<IB3x", lsb, nb)
    return bytes(out)


def static_hash(name):
    h = 2166136261
    n = len(name)
    if n >= 8:
        v = int.from_bytes(name[:8], "little")
        t = int.from_bytes(name[-4:], "little")
        h = ((h ^ v) * 16777619) & 0xFFFFFFFF
        h = ((h ^ t) * 16777619) & 0xFFFFFFFF
    elif n >= 4:
        v = int.from_bytes(name[:4], "little")
        t = int.from_bytes(name[-4:], "little")
        h = ((h ^ v) * 16777619) & 0xFFFFFFFF
        h = ((h ^ t) * 16777619) & 0xFFFFFFFF
    else:
        for b in name:
            h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    h = ((h ^ n) * 16777619) & 0xFFFFFFFF
    return h


def build_static_slots(entries):
    size = 256
    slots = [0] * size
    for idx, (name, _) in enumerate(entries):
        if idx > 0 and any(n == name for n, _ in entries[:idx]):
            continue
        h = static_hash(name.encode())
        slot = h & (size - 1)
        while slots[slot] != 0:
            slot = (slot + 1) & (size - 1)
        slots[slot] = idx + 1
    return b"".join(struct.pack("<I", v) for v in slots)


def main():
    data, meta = parse_static()
    entries = parse_static_entries()
    name_slots = build_static_slots(entries)
    sym, symlen, dec = parse_huff()
    same_next = build_same_next(entries)
    _, _, _ = None, None, None
    huff_syms = []
    src = (NG / "nghttp3_qpack_huffman_data.c").read_text()
    m = re.search(r"huffman_sym_table\[\] = \{(.*?)\n\};", src, re.S)
    for nb, code in re.findall(r"\{\s*(\d+)\s*,\s*0x([0-9A-Fa-f]+)U?\s*\}", m.group(1)):
        huff_syms.append((int(nb), int(code, 16)))
    huff_pack = build_huff_pack(huff_syms)
    huff_pair = build_huff_pair(huff_syms)
    huff_trie, huff_root = build_huff_root_trie(huff_syms)
    header = b"""(anl 1
  (module anhttp3.tables)

  ;; Generated by scripts/gen_tables.py from RFC 9204 / RFC 7541 tables.
  ;; Binary string literals are read with str.byte_at / str.load_u32_le.

  (fn static_data
    (doc "Concatenated QPACK static table names and values (99 entries, 0-based).")
    (params) (ret string) (effects)
    (return """
    body = header + lit(data) + b"))\n\n"
    body += b"""  (fn static_meta
    (doc "Static table metadata: 4 little-endian u16 per entry (name off/len, value off/len).")
    (params) (ret string) (effects)
    (return """
    body += lit(meta) + b"))\n\n"
    body += b"""  (fn static_name_slots
    (doc "Open-addressed hash slots (256 x u32 LE) mapping field name to static index+1.")
    (params) (ret string) (effects)
    (return """
    body += lit(name_slots) + b"))\n\n"
    body += b"""  (fn static_same_next
    (doc "For each static table entry, index of the next entry with the same name or U64_MAX.")
    (params) (ret string) (effects)
    (return """
    body += lit(same_next) + b"))\n\n"
    body += b"""  (fn huff_pack
    (doc "Huffman encoder combined table: 257 little-endian u64 values (right-aligned code | nbits<<32).")
    (params) (ret string) (effects)
    (return """
    body += lit(huff_pack) + b"))\n\n"
    body += b"""  (fn huff_trie
    (doc "Huffman decoder binary trie: internal nodes, each two u16 children (high bit = leaf sym).")
    (params) (ret string) (effects)
    (return """
    body += lit(huff_trie) + b"))\n\n"
    body += b"""  (fn huff_root
    (doc "Huffman decoder 14-bit peek table: 16384 u32 entries (payload/node low 16, kind bits 30..31, bit count bits 25..29), followed by 1024 zero pad bytes at offset 65536.")
    (params) (ret string) (effects)
    (return """
    body += lit(huff_root + bytes(1024)) + b"))\n)\n"
    (ROOT / "src" / "tables.anl").write_bytes(body)
    print("wrote src/tables.anl", len(data), len(meta), len(sym), len(symlen), len(dec))


if __name__ == "__main__":
    main()
