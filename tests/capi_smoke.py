#!/usr/bin/env python3
"""ctypes smoke/compliance test for the anhttp3 C ABI shared library."""
import ctypes
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.environ.get("ANHTTP3_LIB", os.path.join(ROOT, "build", "libanhttp3.so"))

OK = 0
MORE = 1
INVALID_ARGUMENT = -1
NO_MEMORY = -2
BUFFER_TOO_SMALL = -3
HUFFMAN = -7

u8p = ctypes.c_void_p
szp = ctypes.POINTER(ctypes.c_size_t)
u64p = ctypes.POINTER(ctypes.c_uint64)


class Frame(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint64),
                ("length", ctypes.c_uint64),
                ("payload_offset", ctypes.c_uint64),
                ("payload_length", ctypes.c_uint64),
                ("header_length", ctypes.c_uint64)]


class Capi:
    def __init__(self, path):
        self.lib = ctypes.CDLL(path)
        L = self.lib
        L.anhttp3_abi_version.restype = ctypes.c_uint64
        L.anhttp3_abi_version.argtypes = []
        L.anhttp3_error_name.restype = ctypes.c_int64
        L.anhttp3_error_name.argtypes = [ctypes.c_int64, u8p, ctypes.c_size_t, szp]
        L.anhttp3_varint_size.restype = ctypes.c_uint64
        L.anhttp3_varint_size.argtypes = [ctypes.c_uint64]
        L.anhttp3_varint_encode.restype = ctypes.c_int64
        L.anhttp3_varint_encode.argtypes = [ctypes.c_uint64, u8p,
                                            ctypes.c_size_t, szp]
        L.anhttp3_varint_decode.restype = ctypes.c_int64
        L.anhttp3_varint_decode.argtypes = [u8p, ctypes.c_size_t, u64p, szp]
        L.anhttp3_frame_parse.restype = ctypes.c_int64
        L.anhttp3_frame_parse.argtypes = [u8p, ctypes.c_size_t, u8p]
        L.anhttp3_frame_build.restype = ctypes.c_int64
        L.anhttp3_frame_build.argtypes = [ctypes.c_uint64, u8p, ctypes.c_size_t,
                                          u8p, ctypes.c_size_t, szp]
        L.anhttp3_settings_validate.restype = ctypes.c_int64
        L.anhttp3_settings_validate.argtypes = [u8p, ctypes.c_size_t,
                                                ctypes.c_uint64]
        L.anhttp3_settings_put_entry.restype = ctypes.c_int64
        L.anhttp3_settings_put_entry.argtypes = [
            ctypes.c_uint64, ctypes.c_uint64, u8p, ctypes.c_size_t, szp]
        L.anhttp3_huffman_encode.restype = ctypes.c_int64
        L.anhttp3_huffman_encode.argtypes = [u8p, ctypes.c_size_t, u8p,
                                             ctypes.c_size_t, szp]
        L.anhttp3_huffman_decode.restype = ctypes.c_int64
        L.anhttp3_huffman_decode.argtypes = [u8p, ctypes.c_size_t, u8p,
                                             ctypes.c_size_t, szp]

    @staticmethod
    def _ptr(data):
        if data is None:
            return None, 0
        if isinstance(data, bytes):
            return ctypes.c_char_p(data), len(data)
        b = bytes(data)
        return ctypes.c_char_p(b), len(b)

    def _buf(self, fn, args, cap, mode="normal"):
        n = ctypes.c_size_t(0xDEAD)
        if mode == "size":
            rc = fn(*(args + [None, 0, ctypes.byref(n)]))
            return rc, b"", n.value
        if mode == "bad_null":
            rc = fn(*(args + [None, max(cap, 1), ctypes.byref(n)]))
            return rc, b"", n.value
        if mode == "null_outlen":
            rc = fn(*(args + [None, 0, None]))
            return rc, b"", 0
        buf = ctypes.create_string_buffer(b"\xAA" * max(cap + 2, 2))
        rc = fn(*(args + [ctypes.cast(buf, u8p), cap, ctypes.byref(n)]))
        return rc, buf.raw[:n.value], n.value

    def copy_out(self, fn, args, mode="normal"):
        rc, _, need = self._buf(fn, args, 0, "size")
        if rc == OK:
            return rc, b"", 0
        assert rc == BUFFER_TOO_SMALL, (rc, need)
        rc, data, n = self._buf(fn, args, need, "normal")
        assert rc == OK and n == need, (rc, n, need)
        return rc, data, n

    def varint_encode(self, v, cap=None, mode="normal"):
        if mode == "size":
            n = ctypes.c_size_t(0)
            rc = self.lib.anhttp3_varint_encode(v, None, 0, ctypes.byref(n))
            return rc, b"", n.value
        if cap is None:
            cap = 9
        n = ctypes.c_size_t(0)
        buf = ctypes.create_string_buffer(b"\xAA" * max(cap + 2, 2))
        rc = self.lib.anhttp3_varint_encode(v, ctypes.cast(buf, u8p), cap,
                                            ctypes.byref(n))
        return rc, buf.raw[:n.value], n.value

    def varint_decode(self, data):
        p, n = self._ptr(data)
        v = ctypes.c_uint64(0)
        c = ctypes.c_size_t(0)
        rc = self.lib.anhttp3_varint_decode(p, n, ctypes.byref(v),
                                            ctypes.byref(c))
        return rc, v.value, c.value

    def frame_parse(self, data):
        p, n = self._ptr(data)
        f = Frame()
        rc = self.lib.anhttp3_frame_parse(p, n, ctypes.cast(ctypes.byref(f), u8p))
        return rc, f

    def frame_build(self, ftype, payload):
        p, n = self._ptr(payload)
        return self._buf(self.lib.anhttp3_frame_build, [ftype, p, n], 0)

    def settings_validate(self, data, role):
        p, n = self._ptr(data)
        return self.lib.anhttp3_settings_validate(p, n, role)

    def settings_entry(self, sid, val):
        return self._buf(self.lib.anhttp3_settings_put_entry, [sid, val], 0)

    def huffman_encode(self, data):
        p, n = self._ptr(data)
        return self._buf(self.lib.anhttp3_huffman_encode, [p, n], 0)

    def huffman_decode(self, data):
        p, n = self._ptr(data)
        return self._buf(self.lib.anhttp3_huffman_decode, [p, n], 0)

    def error_name(self, code):
        n = ctypes.c_size_t(0)
        rc = self.lib.anhttp3_error_name(code, None, 0, ctypes.byref(n))
        need = n.value
        if rc == OK:
            assert need == 0
            return b""
        assert rc == BUFFER_TOO_SMALL and need > 0, (code, rc, need)
        buf = ctypes.create_string_buffer(need + 1)
        rc = self.lib.anhttp3_error_name(code, ctypes.cast(buf, u8p), need + 1,
                                         ctypes.byref(n))
        assert rc == OK and n.value == need and buf.raw[need] == 0
        return buf.raw[:need]


def test_varint(c):
    assert c.lib.anhttp3_abi_version() == 1
    vals = [0, 1, 62, 63, 64, 16383, 16384, 1073741823, 1073741824,
            4611686018427387903]
    count = 0
    for v in vals:
        want = corpus.qint(v)
        assert c.lib.anhttp3_varint_size(v) == len(want), v
        rc, enc, n = c.varint_encode(v, cap=len(want) + 1)
        assert rc == OK and n == len(want), (v, rc, n)
        assert enc == want, (v, enc.hex(), want.hex())
        rc, dec, used = c.varint_decode(want)
        assert rc == OK and dec == v and used == len(want), (v, rc, dec, used)
        # size query and too-small
        rc, _, need = c.varint_encode(v, mode="size")
        assert rc == BUFFER_TOO_SMALL and need == len(want), (v, rc, need)
        rc, _, need = c.varint_encode(v, cap=len(want) - 1)
        if len(want) > 1:
            assert rc == BUFFER_TOO_SMALL and need == len(want), (v, rc, need)
        count += 1
    # NUL with cap + 1
    n = ctypes.c_size_t(0)
    buf = ctypes.create_string_buffer(b"\xAA" * 4)
    rc = c.lib.anhttp3_varint_encode(16384, ctypes.cast(buf, u8p), 5,
                                     ctypes.byref(n))
    assert rc == OK and n.value == 4 and buf.raw[:5] == b"\x80\x00\x40\x00\x00"
    # incomplete and invalid
    for prefix in (b"\x40", b"\x80\x00", b"\xc0\x00\x00", b"\xc0\x00\x00\x00\x00\x00\x00"):
        rc, v, used = c.varint_decode(prefix)
        assert rc == MORE and v == 0 and used == 0, (prefix, rc, v, used)
    assert c.varint_decode(b"")[0] == MORE
    assert c.lib.anhttp3_varint_encode(4611686018427387904, None, 0, None) == INVALID_ARGUMENT
    print("capi_smoke: varint %d values ok" % count)


def test_frames(c):
    cases = [
        (0, b"abc"),
        (1, b"\x00\x00\xc1\xd1\xd7"),
        (3, b"\x04"),
        (4, b"\x01\x50"),
        (5, b"\x00\x00\x00"),
        (7, b"\x00"),
        (13, b"\x00"),
        (0x21, b"abcd"),
        (0x21, b""),
    ]
    for ftype, payload in cases:
        rc, built, n = c.copy_out(c.lib.anhttp3_frame_build,
                                  [ftype] + list(c._ptr(payload)))
        assert rc == OK, (ftype, rc)
        want = corpus.h3_frame(ftype, payload)
        assert built == want, (ftype, built.hex(), want.hex())
        rc, f = c.frame_parse(built)
        assert rc == 1, (ftype, rc)
        assert (f.type, f.length, f.payload_offset, f.payload_length,
                f.header_length) == (ftype, len(payload),
                                     len(want) - len(payload), len(payload),
                                     len(want) - len(payload)), ftype
    # partial header and partial payload
    full = corpus.h3_frame(1, b"\x00\x00\xc1\xd1\xd7")
    for cut in (0, 1, 2, len(full) - 1):
        rc, f = c.frame_parse(full[:cut])
        assert rc == 0, (cut, rc)
    # frame_build buffer semantics
    p, ln = c._ptr(b"hello")
    rc, _, need = c._buf(c.lib.anhttp3_frame_build, [0, p, ln], 0, "size")
    assert rc == BUFFER_TOO_SMALL and need == 7
    rc, _, need = c._buf(c.lib.anhttp3_frame_build, [0, p, ln], 3)
    assert rc == BUFFER_TOO_SMALL and need == 7
    # settings validation
    assert c.settings_validate(b"", 1) == 0
    assert c.settings_validate(bytes.fromhex("0150002121"), 1) == 0
    assert c.settings_validate(bytes.fromhex("01010101"), 1) == 265
    assert c.settings_validate(bytes.fromhex("0201"), 1) == 265
    assert c.settings_validate(bytes.fromhex("0802"), 1) == 0
    assert c.settings_validate(bytes.fromhex("0802"), 0) == 265
    assert c.settings_validate(bytes.fromhex("01"), 1) == 262
    rc, enc, n = c.copy_out(c.lib.anhttp3_settings_put_entry, [1, 4096])
    assert rc == OK and enc == bytes.fromhex("015000")
    rc, enc, n = c.copy_out(c.lib.anhttp3_settings_put_entry, [7, 10])
    assert rc == OK and enc == bytes.fromhex("070a")
    print("capi_smoke: frames/settings ok")


def test_huffman(c):
    vecs = [
        b"www.example.com",
        b"",
        bytes(range(256)),
        b"The quick brown fox jumps over the lazy dog",
    ]
    for raw in vecs:
        rc, enc, n = c.copy_out(c.lib.anhttp3_huffman_encode, list(c._ptr(raw)))
        assert rc == OK, (len(raw), rc)
        assert enc == corpus.huffman_encode(raw), raw[:20]
        p, ln = c._ptr(enc)
        rc, dec, n = c.copy_out(c.lib.anhttp3_huffman_decode, [p, ln])
        assert rc == OK and dec == raw, (len(raw), rc, dec[:20])
    # RFC 7541 vector
    rc, enc, n = c.copy_out(c.lib.anhttp3_huffman_encode, list(c._ptr(b"www.example.com")))
    assert enc.hex() == "f1e3c2e5f23a6ba0ab90f4ff"
    # invalid all-ones input
    p, ln = c._ptr(b"\xff\xff\xff")
    rc, _, n = c._buf(c.lib.anhttp3_huffman_decode, [p, ln], 0)
    assert rc == HUFFMAN, rc
    # buffer semantics
    p, ln = c._ptr(b"abc")
    rc, _, need = c._buf(c.lib.anhttp3_huffman_encode, [p, ln], 0, "size")
    assert rc == BUFFER_TOO_SMALL and need > 0
    rc, _, need = c._buf(c.lib.anhttp3_huffman_encode, [p, ln], 1)
    assert rc == BUFFER_TOO_SMALL and need > 1
    p, ln = c._ptr(b"www.example.com")
    rc, _, n = c._buf(c.lib.anhttp3_huffman_encode, [p, ln], 0, "bad_null")
    assert rc == INVALID_ARGUMENT
    rc, _, n = c._buf(c.lib.anhttp3_huffman_encode, [p, ln], 0, "null_outlen")
    assert rc == INVALID_ARGUMENT
    # error names
    assert c.error_name(0) == b"ok"
    assert c.error_name(-1) == b"invalid argument"
    assert c.error_name(270) == b"H3_MESSAGE_ERROR"
    assert c.error_name(513) == b"QPACK_ENCODER_STREAM_ERROR"
    assert c.error_name(9999) == b"unknown error"
    print("capi_smoke: huffman/error_name ok")


def main():
    c = Capi(LIB)
    test_varint(c)
    test_frames(c)
    test_huffman(c)
    print("capi_smoke: ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
