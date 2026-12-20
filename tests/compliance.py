"""Whitelist classification for differences between anhttp3 and nghttp3.

Each category has an RFC citation and an explanation in docs/COMPLIANCE.md.
"""


def _fatal_reuse(a, o):
    """True when the only difference is the error code returned after a QPACK
    decoder fatal state: anhttp3 repeats the original error while nghttp3
    returns NGHTTP3_ERR_QPACK_FATAL (mapped to 0x202 by the test oracle)."""
    if len(a) != len(o):
        return False
    last = None
    for x, y in zip(a, o):
        yy = y
        if (isinstance(y, tuple) and len(y) == 2 and y[0] == "ERR"
                and y[1] == "514" and last in ("512", "513")):
            yy = ("ERR", last)
        if tuple(x) != tuple(yy):
            return False
        if isinstance(y, tuple) and len(y) == 2 and y[0] == "ERR" and y[1] in ("512", "513"):
            last = y[1]
    return True


def _has_err(seq, code):
    return any(isinstance(t, tuple) and len(t) == 2 and t[0] == "ERR" and t[1] == code for t in seq)


def _script_has_control_frame(script, want):
    for line in script:
        parts = line.split()
        if len(parts) >= 4 and parts[0] in ("conn_recv", "conn_recv_fin"):
            try:
                b = bytes.fromhex(parts[3]) if parts[3] != "-" else b""
            except ValueError:
                continue
            if not b:
                continue
            pos = 0
            # optional unidirectional stream type prefix for control streams
            if b[0] == 0:
                pos = 1
            while pos < len(b):
                first = b[pos]
                tag = first >> 6
                n = 1 << tag
                if pos + n > len(b):
                    break
                v = first & 0x3F
                for i in range(1, n):
                    v = (v << 8) | b[pos + i]
                pos += n
                if v == want:
                    return True
                # length
                if pos >= len(b):
                    break
                first = b[pos]
                tag = first >> 6
                n = 1 << tag
                if pos + n > len(b):
                    break
                ln = first & 0x3F
                for i in range(1, n):
                    ln = (ln << 8) | b[pos + i]
                pos += n + ln
                if pos > len(b):
                    break
    return False


def classify(suite, name, a, o, a_raw, o_raw, script=()):
    if a == o:
        return None
    if suite == "qpack":
        if _fatal_reuse(a, o):
            return "qpack_fatal_error_reuse"
        if _has_err(o, "263") and not _has_err(a, "263"):
            # nghttp3 enforces internal MAX_NAMELEN=256 limit; RFC 9204 has no
            # such fixed bound, so anhttp3 keeps buffering the incomplete frame.
            return "nghttp3_field_length_limit"
        return None
    if suite == "conn":
        if name.startswith("cancel_push") or (script and _script_has_control_frame(script, 3)):
            return "nghttp3_push_not_supported"
        if (a and o and tuple(a[0][0]) == (0, 0)
                and tuple(o[0][0]) == (1, 265) and not a[1]):
            # nghttp3 validates SETTINGS entries while the declared frame
            # payload is still incomplete; anhttp3 validates after the frame
            # is complete. On complete input both return H3_SETTINGS_ERROR.
            return "incomplete_settings_validation_timing"
        return None
    return None
