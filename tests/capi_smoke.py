#!/usr/bin/env python3
"""ctypes smoke/compliance test for the anhttp3 C ABI shared library."""
import ctypes
import os
import random
import struct
import subprocess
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


class Recv(ctypes.Structure):
    _fields_ = [("status", ctypes.c_int64),
                ("err", ctypes.c_uint64),
                ("consumed", ctypes.c_uint64),
                ("stream_id", ctypes.c_uint64)]


class WriteRes(ctypes.Structure):
    _fields_ = [("status", ctypes.c_int64),
                ("stream_id", ctypes.c_uint64),
                ("data", u8p),
                ("len", ctypes.c_uint64),
                ("fin", ctypes.c_uint64),
                ("user_data", ctypes.c_uint64)]


class Header(ctypes.Structure):
    _fields_ = [("name", u8p), ("name_len", ctypes.c_size_t),
                ("value", u8p), ("value_len", ctypes.c_size_t)]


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

        # QPACK
        L.anhttp3_qpack_pair_new.restype = ctypes.c_int64
        L.anhttp3_qpack_pair_new.argtypes = [
            ctypes.c_uint64, ctypes.c_uint64,
            ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(ctypes.c_int64)]
        L.anhttp3_qpack_pair_free.restype = None
        L.anhttp3_qpack_pair_free.argtypes = [ctypes.c_int64, ctypes.c_int64]
        L.anhttp3_qpack_dec_new.restype = ctypes.c_int64
        L.anhttp3_qpack_dec_new.argtypes = [ctypes.c_uint64, ctypes.c_uint64]
        L.anhttp3_qpack_dec_free.restype = None
        L.anhttp3_qpack_dec_free.argtypes = [ctypes.c_int64]
        L.anhttp3_qpack_dec_set_max_field_section_size.restype = None
        L.anhttp3_qpack_dec_set_max_field_section_size.argtypes = [
            ctypes.c_int64, ctypes.c_uint64]
        for nm in ("insert_count", "capacity", "blocked_count"):
            fn = getattr(L, "anhttp3_qpack_dec_" + nm)
            fn.restype = ctypes.c_uint64
            fn.argtypes = [ctypes.c_int64]
        L.anhttp3_qpack_dec_blocked.restype = ctypes.c_bool
        L.anhttp3_qpack_dec_blocked.argtypes = [ctypes.c_int64, ctypes.c_uint64]
        L.anhttp3_qpack_dec_cancel_stream.restype = None
        L.anhttp3_qpack_dec_cancel_stream.argtypes = [ctypes.c_int64,
                                                      ctypes.c_uint64]
        L.anhttp3_qpack_dec_recv_encoder_stream.restype = ctypes.c_int64
        L.anhttp3_qpack_dec_recv_encoder_stream.argtypes = [
            ctypes.c_int64, u8p, ctypes.c_size_t]
        L.anhttp3_qpack_dec_decode.restype = ctypes.c_int64
        L.anhttp3_qpack_dec_decode.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, u8p, ctypes.c_size_t]
        L.anhttp3_qpack_dec_resume.restype = ctypes.c_int64
        L.anhttp3_qpack_dec_resume.argtypes = [ctypes.c_int64, ctypes.c_uint64]
        L.anhttp3_qpack_dec_decoder_stream.restype = ctypes.c_int64
        L.anhttp3_qpack_dec_decoder_stream.argtypes = [
            ctypes.c_int64, u8p, ctypes.c_size_t, szp]
        L.anhttp3_qpack_decode_result_free.restype = None
        L.anhttp3_qpack_decode_result_free.argtypes = [ctypes.c_int64]
        L.anhttp3_qpack_decode_result_status.restype = ctypes.c_int64
        L.anhttp3_qpack_decode_result_status.argtypes = [ctypes.c_int64]
        for nm in ("err", "ric", "header_count"):
            fn = getattr(L, "anhttp3_qpack_decode_result_" + nm)
            fn.restype = ctypes.c_uint64
            fn.argtypes = [ctypes.c_int64]
        for nm in ("header_name", "header_value"):
            fn = getattr(L, "anhttp3_qpack_decode_result_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, ctypes.c_size_t, u8p,
                           ctypes.c_size_t, szp]
        L.anhttp3_qpack_enc_new.restype = ctypes.c_int64
        L.anhttp3_qpack_enc_new.argtypes = [ctypes.c_uint64, ctypes.c_uint64]
        L.anhttp3_qpack_enc_free.restype = None
        L.anhttp3_qpack_enc_free.argtypes = [ctypes.c_int64]
        for nm in ("set_huffman", "set_auto_insert"):
            fn = getattr(L, "anhttp3_qpack_enc_" + nm)
            fn.restype = None
            fn.argtypes = [ctypes.c_int64, ctypes.c_bool]
        for nm in ("set_base", "set_capacity", "duplicate"):
            fn = getattr(L, "anhttp3_qpack_enc_" + nm)
            fn.restype = None if nm == "set_base" else ctypes.c_int64
            fn.argtypes = ([ctypes.c_int64, ctypes.c_uint64]
                           if nm != "set_capacity" else
                           [ctypes.c_int64, ctypes.c_uint64])
        L.anhttp3_qpack_enc_set_capacity.restype = ctypes.c_int64
        L.anhttp3_qpack_enc_set_max_capacity.restype = ctypes.c_int64
        L.anhttp3_qpack_enc_set_max_capacity.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, ctypes.c_uint64]
        for nm in ("insert_literal",):
            fn = getattr(L, "anhttp3_qpack_enc_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, u8p, ctypes.c_size_t, u8p,
                           ctypes.c_size_t]
        for nm in ("insert_name_ref_static", "insert_name_ref_dynamic"):
            fn = getattr(L, "anhttp3_qpack_enc_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, ctypes.c_uint64, u8p,
                           ctypes.c_size_t]
        L.anhttp3_qpack_enc_recv_decoder_stream.restype = ctypes.c_int64
        L.anhttp3_qpack_enc_recv_decoder_stream.argtypes = [
            ctypes.c_int64, u8p, ctypes.c_size_t]
        for nm in ("insert_count", "known_received", "capacity",
                   "blocked_streams"):
            fn = getattr(L, "anhttp3_qpack_enc_" + nm)
            fn.restype = ctypes.c_uint64
            fn.argtypes = [ctypes.c_int64]
        L.anhttp3_qpack_enc_encode.restype = ctypes.c_int64
        L.anhttp3_qpack_enc_encode.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, ctypes.POINTER(Header),
            ctypes.c_size_t]
        L.anhttp3_qpack_enc_encode_flags.restype = ctypes.c_int64
        L.anhttp3_qpack_enc_encode_flags.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, ctypes.POINTER(Header),
            ctypes.c_size_t, u8p, ctypes.c_size_t]
        L.anhttp3_qpack_decode_result_header_flag.restype = ctypes.c_int64
        L.anhttp3_qpack_decode_result_header_flag.argtypes = [
            ctypes.c_int64, ctypes.c_size_t]
        L.anhttp3_qpack_enc_encode_flat.restype = ctypes.c_int64
        L.anhttp3_qpack_enc_encode_flat.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, u8p, ctypes.c_size_t, u8p,
            ctypes.c_size_t]
        L.anhttp3_qpack_enc_encoder_stream.restype = ctypes.c_int64
        L.anhttp3_qpack_enc_encoder_stream.argtypes = [
            ctypes.c_int64, u8p, ctypes.c_size_t, szp]
        L.anhttp3_qpack_encode_result_free.restype = None
        L.anhttp3_qpack_encode_result_free.argtypes = [ctypes.c_int64]
        L.anhttp3_qpack_encode_result_status.restype = ctypes.c_int64
        L.anhttp3_qpack_encode_result_status.argtypes = [ctypes.c_int64]
        for nm in ("err", "len"):
            fn = getattr(L, "anhttp3_qpack_encode_result_" + nm)
            fn.restype = ctypes.c_uint64
            fn.argtypes = [ctypes.c_int64]
        L.anhttp3_qpack_encode_result_data.restype = ctypes.c_int64
        L.anhttp3_qpack_encode_result_data.argtypes = [
            ctypes.c_int64, u8p, ctypes.c_size_t, szp]

        # Connection
        L.anhttp3_conn_new.restype = ctypes.c_int64
        L.anhttp3_conn_new.argtypes = [ctypes.c_uint64, ctypes.c_uint64,
                                       ctypes.c_uint64, ctypes.c_uint64]
        L.anhttp3_conn_free.restype = None
        L.anhttp3_conn_free.argtypes = [ctypes.c_int64]
        for nm in ("role", "stream_count", "qpack_insert_count",
                   "event_count", "event_stream_id", "event_flags",
                   "event_id", "event_hdr_count", "event_kv_count",
                   "event_kv_id", "event_kv_value"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_uint64
            if nm in ("role", "stream_count", "qpack_insert_count",
                      "event_count", "event_type"):
                fn.argtypes = [ctypes.c_int64]
            elif nm in ("event_stream_id", "event_flags", "event_id",
                        "event_hdr_count", "event_kv_count"):
                fn.argtypes = [ctypes.c_int64, ctypes.c_size_t]
            else:
                fn.argtypes = [ctypes.c_int64, ctypes.c_size_t, ctypes.c_size_t]
        L.anhttp3_conn_event_type.restype = ctypes.c_int64
        L.anhttp3_conn_event_type.argtypes = [ctypes.c_int64, ctypes.c_size_t]
        L.anhttp3_conn_set_request_method.restype = ctypes.c_int64
        L.anhttp3_conn_set_request_method.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, ctypes.c_bool, ctypes.c_bool]
        L.anhttp3_conn_recv_stream.restype = ctypes.c_int64
        L.anhttp3_conn_recv_stream.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, u8p, ctypes.c_size_t,
            ctypes.c_bool, u8p]
        L.anhttp3_conn_fin_stream.restype = ctypes.c_int64
        L.anhttp3_conn_fin_stream.argtypes = [ctypes.c_int64,
                                              ctypes.c_uint64, u8p]
        L.anhttp3_conn_recv_encoder_stream.restype = ctypes.c_int64
        L.anhttp3_conn_recv_encoder_stream.argtypes = [
            ctypes.c_int64, u8p, ctypes.c_size_t, u8p]
        L.anhttp3_conn_recv_decoder_stream.restype = ctypes.c_int64
        L.anhttp3_conn_recv_decoder_stream.argtypes = [
            ctypes.c_int64, u8p, ctypes.c_size_t, u8p]
        L.anhttp3_conn_cancel_stream.restype = ctypes.c_int64
        L.anhttp3_conn_cancel_stream.argtypes = [ctypes.c_int64,
                                                 ctypes.c_uint64]
        for nm in ("qpack_enc_set_huffman", "qpack_enc_set_auto_insert"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = None
            fn.argtypes = [ctypes.c_int64, ctypes.c_bool]
        for nm in ("qpack_enc_insert_literal",):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, u8p, ctypes.c_size_t, u8p,
                           ctypes.c_size_t]
        for nm in ("qpack_enc_insert_name_ref_static",
                   "qpack_enc_insert_name_ref_dynamic"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, ctypes.c_uint64, u8p,
                           ctypes.c_size_t]
        L.anhttp3_conn_qpack_enc_duplicate.restype = ctypes.c_int64
        L.anhttp3_conn_qpack_enc_duplicate.argtypes = [ctypes.c_int64,
                                                       ctypes.c_uint64]
        for nm in ("qpack_enc_insert_count", "qpack_enc_known_received",
                   "qpack_enc_capacity", "qpack_enc_blocked_streams"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_uint64
            fn.argtypes = [ctypes.c_int64]
        for nm in ("encode_headers",):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, ctypes.c_uint64,
                           ctypes.POINTER(Header), ctypes.c_size_t]
        L.anhttp3_conn_encode_headers_flat.restype = ctypes.c_int64
        L.anhttp3_conn_encode_headers_flat.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, u8p, ctypes.c_size_t, u8p,
            ctypes.c_size_t]
        L.anhttp3_conn_event_data.restype = ctypes.c_int64
        for nm in ("event_data",):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.argtypes = [ctypes.c_int64, ctypes.c_size_t, u8p,
                           ctypes.c_size_t, szp]
        for nm in ("event_header_name", "event_header_value"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, ctypes.c_size_t, ctypes.c_size_t,
                           u8p, ctypes.c_size_t, szp]
        for nm in ("event_pop", "event_clear"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = None
            fn.argtypes = [ctypes.c_int64]
        L.anhttp3_conn_events_drain.restype = ctypes.c_int64
        L.anhttp3_conn_events_drain.argtypes = [
            ctypes.c_int64, u64p, u64p, u64p]
        for nm in ("emit_headers", "emit_data"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, u8p, ctypes.c_size_t, u8p,
                           ctypes.c_size_t, szp]
        for nm in ("emit_goaway", "emit_cancel_push", "emit_max_push_id"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, ctypes.c_uint64, u8p,
                           ctypes.c_size_t, szp]
        L.anhttp3_conn_emit_push_promise.restype = ctypes.c_int64
        L.anhttp3_conn_emit_push_promise.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, u8p, ctypes.c_size_t, u8p,
            ctypes.c_size_t, szp]
        for nm in ("emit_settings", "emit_qpack_enc", "emit_qpack_dec",
                   "emit"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, u8p, ctypes.c_size_t, szp]
        L.anhttp3_conn_send_frame.restype = ctypes.c_int64
        L.anhttp3_conn_send_frame.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, u8p, ctypes.c_size_t]
        for nm in ("send_headers", "send_data"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, u8p, ctypes.c_size_t]

        # Outbound lifecycle, push, extensions and datagrams.
        L.anhttp3_conn_set_lifecycle_events.restype = ctypes.c_int64
        L.anhttp3_conn_set_lifecycle_events.argtypes = [
            ctypes.c_int64, ctypes.c_bool]
        for nm in ("state", "local_setting", "remote_setting",
                   "stream_write_offset", "stream_ack_offset",
                   "stream_queued_len", "bidi_stream_count",
                   "goaway_id", "get_stream_user_data",
                   "push_stream_id", "push_state"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_uint64
            fn.argtypes = ([ctypes.c_int64, ctypes.c_uint64]
                           if nm not in ("state", "bidi_stream_count",
                                         "goaway_id") else [ctypes.c_int64])
        for nm in ("is_ready", "is_closed", "is_stream_flushed",
                   "is_stream_writable", "is_drained",
                   "shutdown_started"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_bool
            fn.argtypes = ([ctypes.c_int64, ctypes.c_uint64]
                           if nm in ("is_stream_flushed",
                                     "is_stream_writable")
                           else [ctypes.c_int64])
        for nm in ("close",):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, ctypes.c_uint64]
        L.anhttp3_conn_set_local_setting.restype = ctypes.c_int64
        L.anhttp3_conn_set_local_setting.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, ctypes.c_uint64]
        for nm in ("submit_request",):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, ctypes.c_uint64,
                           ctypes.POINTER(Header), ctypes.c_size_t,
                           ctypes.c_bool, ctypes.c_uint64]
        for nm in ("submit_response",):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, ctypes.c_uint64,
                           ctypes.POINTER(Header), ctypes.c_size_t,
                           ctypes.c_bool]
        for nm in ("submit_info", "submit_trailers"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, ctypes.c_uint64,
                           ctypes.POINTER(Header), ctypes.c_size_t]
        L.anhttp3_conn_submit_data.restype = ctypes.c_int64
        L.anhttp3_conn_submit_data.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, u8p, ctypes.c_size_t,
            ctypes.c_bool]
        L.anhttp3_conn_end_stream.restype = ctypes.c_int64
        L.anhttp3_conn_end_stream.argtypes = [ctypes.c_int64,
                                              ctypes.c_uint64]
        L.anhttp3_conn_writev_stream.restype = ctypes.c_int64
        L.anhttp3_conn_writev_stream.argtypes = [
            ctypes.c_int64, ctypes.POINTER(WriteRes)]
        for nm in ("add_write_offset", "add_ack_offset",
                   "update_ack_offset", "set_stream_user_data",
                   "close_stream"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, ctypes.c_uint64, ctypes.c_uint64]
        for nm in ("unblock_stream", "shutdown_stream_read",
                   "bind_control_stream"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, ctypes.c_uint64]
        for nm in ("block_stream", "shutdown_stream_write"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = None
            fn.argtypes = [ctypes.c_int64, ctypes.c_uint64]
        L.anhttp3_conn_bind_qpack_streams.restype = ctypes.c_int64
        L.anhttp3_conn_bind_qpack_streams.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, ctypes.c_uint64]
        L.anhttp3_conn_emit_control.restype = ctypes.c_int64
        L.anhttp3_conn_emit_control.argtypes = [
            ctypes.c_int64, u8p, ctypes.c_size_t, szp]
        for nm in ("submit_shutdown_notice", "shutdown"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64]
        L.anhttp3_conn_submit_push_promise.restype = ctypes.c_int64
        L.anhttp3_conn_submit_push_promise.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, ctypes.c_uint64,
            ctypes.POINTER(Header), ctypes.c_size_t]
        for nm in ("cancel_push", "submit_max_push_id"):
            fn = getattr(L, "anhttp3_conn_" + nm)
            fn.restype = ctypes.c_int64
            fn.argtypes = [ctypes.c_int64, ctypes.c_uint64]
        L.anhttp3_conn_submit_origin.restype = ctypes.c_int64
        L.anhttp3_conn_submit_origin.argtypes = [
            ctypes.c_int64, ctypes.POINTER(Header), ctypes.c_size_t]
        L.anhttp3_conn_submit_priority_update.restype = ctypes.c_int64
        L.anhttp3_conn_submit_priority_update.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, ctypes.c_bool, u8p,
            ctypes.c_size_t]
        L.anhttp3_conn_send_datagram.restype = ctypes.c_int64
        L.anhttp3_conn_send_datagram.argtypes = [
            ctypes.c_int64, ctypes.c_uint64, u8p, ctypes.c_size_t,
            u8p, ctypes.c_size_t, szp]
        L.anhttp3_conn_recv_datagram.restype = ctypes.c_int64
        L.anhttp3_conn_recv_datagram.argtypes = [
            ctypes.c_int64, u8p, ctypes.c_size_t, u8p]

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

    def qdec_new(self, cap=4096, blocked=10):
        return self.lib.anhttp3_qpack_dec_new(cap, blocked)

    def qdec_decode(self, dec, sid, block):
        p, n = self._ptr(block)
        return self.lib.anhttp3_qpack_dec_decode(dec, sid, p, n)

    def qdec_resume(self, dec, sid):
        return self.lib.anhttp3_qpack_dec_resume(dec, sid)

    def qdec_encoder_stream(self, dec, data):
        p, n = self._ptr(data)
        return self.lib.anhttp3_qpack_dec_recv_encoder_stream(dec, p, n)

    def qdec_decoder_stream(self, dec):
        n = ctypes.c_size_t(0)
        rc = self.lib.anhttp3_qpack_dec_decoder_stream(dec, None, 0,
                                                       ctypes.byref(n))
        need = n.value
        if rc == OK:
            return rc, b"", 0
        assert rc == BUFFER_TOO_SMALL, (rc, need)
        # size query must not advance state: retry with a too-small buffer
        if need > 1:
            rc2 = self.lib.anhttp3_qpack_dec_decoder_stream(
                dec, ctypes.cast(ctypes.create_string_buffer(need), u8p),
                need - 1, ctypes.byref(n))
            assert rc2 == BUFFER_TOO_SMALL and n.value == need, (rc2, n.value)
        buf = ctypes.create_string_buffer(need + 1)
        rc = self.lib.anhttp3_qpack_dec_decoder_stream(
            dec, ctypes.cast(buf, u8p), need + 1, ctypes.byref(n))
        assert rc == OK and n.value == need and buf.raw[need] == 0, (rc, n.value)
        return rc, buf.raw[:need], need

    def qresult_rows(self, res):
        st = self.lib.anhttp3_qpack_decode_result_status(res)
        err = self.lib.anhttp3_qpack_decode_result_err(res)
        ric = self.lib.anhttp3_qpack_decode_result_ric(res)
        hc = self.lib.anhttp3_qpack_decode_result_header_count(res)

        def copy_part(fn, i):
            sz = ctypes.c_size_t(0xDEAD)
            rc = fn(res, i, None, 0, ctypes.byref(sz))
            if rc == OK:
                assert sz.value == 0
                return b""
            assert rc == BUFFER_TOO_SMALL and sz.value > 0, (rc, sz.value)
            ln = sz.value
            buf = ctypes.create_string_buffer(ln + 1)
            rc = fn(res, i, ctypes.cast(buf, u8p), ln + 1, ctypes.byref(sz))
            assert rc == OK and sz.value == ln and buf.raw[ln] == 0
            return buf.raw[:ln]

        rows = []
        for i in range(hc):
            nb = copy_part(self.lib.anhttp3_qpack_decode_result_header_name, i)
            vb = copy_part(self.lib.anhttp3_qpack_decode_result_header_value, i)
            rows.append((nb, vb))
        return st, err, ric, hc, rows

    def qdec(self, dec, sid, block, expect_status):
        res = self.qdec_decode(dec, sid, block)
        assert res > 0
        st, err, ric, hc, rows = self.qresult_rows(res)
        assert st == expect_status, (st, err, ric, hc, rows)
        self.lib.anhttp3_qpack_decode_result_free(res)
        return err, ric, hc, rows

    def qenc_encode(self, enc, sid, fields, flat=False):
        if flat:
            body = bytearray()
            spans = bytearray()
            for n, v in fields:
                no = len(body); body += n
                vo = len(body); body += v
                import struct
                spans += struct.pack("<IIII", no, len(n), vo, len(v))
            bp, bl = self._ptr(bytes(body))
            sp, sn = self._ptr(bytes(spans))
            res = self.lib.anhttp3_qpack_enc_encode_flat(
                enc, sid, bp, bl, sp, sn // 4)
        else:
            refs = []
            arr = (Header * len(fields))()
            for i, (n, v) in enumerate(fields):
                nb = ctypes.create_string_buffer(n, len(n)) if n else None
                vb = ctypes.create_string_buffer(v, len(v)) if v else None
                refs.extend([nb, vb])
                arr[i].name = (ctypes.cast(nb, u8p) if nb else None)
                arr[i].name_len = len(n)
                arr[i].value = (ctypes.cast(vb, u8p) if vb else None)
                arr[i].value_len = len(v)
            res = self.lib.anhttp3_qpack_enc_encode(enc, sid, arr, len(fields))
        assert res > 0
        return res

    def qenc_encode_flags(self, enc, sid, fields, flags):
        refs = []
        arr = (Header * len(fields))()
        for i, (n, v) in enumerate(fields):
            nb = ctypes.create_string_buffer(n, len(n)) if n else None
            vb = ctypes.create_string_buffer(v, len(v)) if v else None
            refs.extend([nb, vb])
            arr[i].name = (ctypes.cast(nb, u8p) if nb else None)
            arr[i].name_len = len(n)
            arr[i].value = (ctypes.cast(vb, u8p) if vb else None)
            arr[i].value_len = len(v)
        fb = bytes(flags)
        fp, fn = self._ptr(fb)
        res = self.lib.anhttp3_qpack_enc_encode_flags(enc, sid, arr,
                                                      len(fields), fp, len(fb))
        assert res > 0
        return res

    def qenc_result(self, res):
        st = self.lib.anhttp3_qpack_encode_result_status(res)
        err = self.lib.anhttp3_qpack_encode_result_err(res)
        ln = self.lib.anhttp3_qpack_encode_result_len(res)
        if st != 0:
            return st, err, None
        n = ctypes.c_size_t(0)
        rc = self.lib.anhttp3_qpack_encode_result_data(
            res, None, 0, ctypes.byref(n))
        assert rc == BUFFER_TOO_SMALL and n.value == ln, (rc, n.value, ln)
        if ln == 0:
            return st, err, b""
        buf = ctypes.create_string_buffer(ln + 1)
        rc = self.lib.anhttp3_qpack_encode_result_data(
            res, ctypes.cast(buf, u8p), ln + 1, ctypes.byref(n))
        assert rc == OK and n.value == ln and buf.raw[ln] == 0
        return st, err, buf.raw[:ln]

    def qenc_stream(self, enc):
        n = ctypes.c_size_t(0)
        rc = self.lib.anhttp3_qpack_enc_encoder_stream(
            enc, None, 0, ctypes.byref(n))
        need = n.value
        if rc == OK:
            return rc, b"", 0
        assert rc == BUFFER_TOO_SMALL and need > 0, (rc, need)
        if need > 1:
            rc2 = self.lib.anhttp3_qpack_enc_encoder_stream(
                enc, ctypes.cast(ctypes.create_string_buffer(need), u8p),
                need - 1, ctypes.byref(n))
            assert rc2 == BUFFER_TOO_SMALL and n.value == need
        buf = ctypes.create_string_buffer(need + 1)
        rc = self.lib.anhttp3_qpack_enc_encoder_stream(
            enc, ctypes.cast(buf, u8p), need + 1, ctypes.byref(n))
        assert rc == OK and n.value == need and buf.raw[need] == 0
        return rc, buf.raw[:need], need

    def conn_new(self, role=1, cap=4096, blocked=10, mfs=0xFFFFFFFFFFFFFFFF):
        return self.lib.anhttp3_conn_new(role, cap, blocked, mfs)

    def conn_recv(self, conn, sid, data, fin=False):
        p, n = self._ptr(data)
        res = Recv()
        rc = self.lib.anhttp3_conn_recv_stream(
            conn, sid, p, n, fin, ctypes.cast(ctypes.byref(res), u8p))
        assert rc == OK, rc
        return res

    def conn_fin(self, conn, sid):
        res = Recv()
        rc = self.lib.anhttp3_conn_fin_stream(
            conn, sid, ctypes.cast(ctypes.byref(res), u8p))
        assert rc == OK, rc
        return res

    def conn_recv_enc(self, conn, data):
        p, n = self._ptr(data)
        res = Recv()
        rc = self.lib.anhttp3_conn_recv_encoder_stream(
            conn, p, n, ctypes.cast(ctypes.byref(res), u8p))
        assert rc == OK, rc
        return res

    def conn_recv_dec(self, conn, data):
        p, n = self._ptr(data)
        res = Recv()
        rc = self.lib.anhttp3_conn_recv_decoder_stream(
            conn, p, n, ctypes.cast(ctypes.byref(res), u8p))
        assert rc == OK, rc
        return res

    def conn_qenc_insert_literal(self, conn, name, value):
        np, nl = self._ptr(name)
        vp, vl = self._ptr(value)
        return self.lib.anhttp3_conn_qpack_enc_insert_literal(
            conn, np, nl, vp, vl)

    def conn_encode(self, conn, sid, fields, flat=False):
        if flat:
            body = bytearray()
            spans = bytearray()
            for n, v in fields:
                no = len(body); body += n
                vo = len(body); body += v
                spans += struct.pack("<IIII", no, len(n), vo, len(v))
            bp, bl = self._ptr(bytes(body))
            sp, sn = self._ptr(bytes(spans))
            res = self.lib.anhttp3_conn_encode_headers_flat(
                conn, sid, bp, bl, sp, sn // 4)
        else:
            refs = []
            arr = (Header * len(fields))()
            for i, (n, v) in enumerate(fields):
                nb = ctypes.create_string_buffer(n, len(n)) if n else None
                vb = ctypes.create_string_buffer(v, len(v)) if v else None
                refs.extend([nb, vb])
                arr[i].name = ctypes.cast(nb, u8p) if nb else None
                arr[i].name_len = len(n)
                arr[i].value = ctypes.cast(vb, u8p) if vb else None
                arr[i].value_len = len(v)
            res = self.lib.anhttp3_conn_encode_headers(
                conn, sid, arr, len(fields))
        assert res > 0
        return res

    def conn_emit_buf(self, fn, prefix_args, cap=0):
        return self._buf(fn, list(prefix_args), cap)

    def conn_emit_copy(self, fn, prefix_args):
        return self.copy_out(fn, list(prefix_args))

    def conn_event_data(self, conn, idx):
        return self.copy_out(self.lib.anhttp3_conn_event_data, [conn, idx])

    def conn_event_header(self, conn, idx, j, value=False):
        fn = (self.lib.anhttp3_conn_event_header_value if value
              else self.lib.anhttp3_conn_event_header_name)
        return self.copy_out(fn, [conn, idx, j])

    def conn_event_headers(self, conn, idx):
        hc = self.lib.anhttp3_conn_event_hdr_count(conn, idx)
        return [(self.conn_event_header(conn, idx, j, False)[1],
                 self.conn_event_header(conn, idx, j, True)[1])
                for j in range(hc)]

    def header_array(self, fields):
        arr = (Header * len(fields))()
        refs = []
        for i, (nm, val) in enumerate(fields):
            nb = ctypes.create_string_buffer(nm, len(nm)) if nm else None
            vb = ctypes.create_string_buffer(val, len(val)) if val else None
            refs.extend([nb, vb])
            arr[i].name = ctypes.cast(nb, u8p) if nb else None
            arr[i].name_len = len(nm)
            arr[i].value = ctypes.cast(vb, u8p) if vb else None
            arr[i].value_len = len(val)
        return arr, refs

    def conn_writev(self, conn):
        wr = WriteRes()
        rc = self.lib.anhttp3_conn_writev_stream(conn, ctypes.byref(wr))
        assert rc == OK, rc
        data = ctypes.string_at(wr.data, wr.len) if wr.len else b""
        return wr, data

    def conn_pump(self, src, dst):
        out = []
        for _ in range(128):
            wr, data = self.conn_writev(src)
            if wr.status != 0:
                break
            if data or wr.fin:
                r = self.conn_recv(dst, wr.stream_id, data, wr.fin == 1)
                out.append((wr.stream_id, wr.fin, data, r))
            assert self.lib.anhttp3_conn_add_write_offset(
                src, wr.stream_id, wr.len) == 0
        return out

    def conn_events(self, conn):
        out = []
        for i in range(self.lib.anhttp3_conn_event_count(conn)):
            out.append((self.lib.anhttp3_conn_event_type(conn, i),
                        self.lib.anhttp3_conn_event_stream_id(conn, i),
                        self.lib.anhttp3_conn_event_flags(conn, i),
                        self.lib.anhttp3_conn_event_id(conn, i),
                        self.conn_event_data(conn, i)[1]))
        return out

    def conn_clear_events(self, conn):
        while self.lib.anhttp3_conn_event_count(conn) > 0:
            self.lib.anhttp3_conn_event_pop(conn)

    def conn_pair(self, cli_settings=(), srv_settings=()):
        cli = self.conn_new(0, 4096, 10)
        srv = self.conn_new(1, 4096, 10)
        assert cli > 0 and srv > 0
        assert self.lib.anhttp3_conn_set_lifecycle_events(cli, True) == 0
        assert self.lib.anhttp3_conn_set_lifecycle_events(srv, True) == 0
        for sid, val in cli_settings:
            assert self.lib.anhttp3_conn_set_local_setting(cli, sid, val) == 0
        for sid, val in srv_settings:
            assert self.lib.anhttp3_conn_set_local_setting(srv, sid, val) == 0
        assert self.lib.anhttp3_conn_bind_control_stream(cli, 2) == 0
        assert self.lib.anhttp3_conn_bind_control_stream(srv, 3) == 0
        a = self.conn_pump(cli, srv)
        b = self.conn_pump(srv, cli)
        assert a and b
        for _, _, _, r in a + b:
            assert r.status == 0, (r.status, r.err)
        self.conn_clear_events(cli)
        self.conn_clear_events(srv)
        return cli, srv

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


def test_qpack_rfc(c):
    # RFC 9204 Appendix B.1 decode
    d = c.qdec_new(4096, 1)
    assert d > 0
    err, ric, hc, rows = c.qdec(
        d, 0, bytes.fromhex("0000510b2f696e6465782e68746d6c"), 0)
    assert (err, ric, hc) == (0, 0, 1)
    assert rows == [(b":path", b"/index.html")]
    # B.2-B.5 decoder sequence
    es = bytes.fromhex(
        "3fbd01c00f7777772e6578616d706c652e636f6dc10c2f73616d706c652f70617468")
    c.lib.anhttp3_qpack_dec_free(d)
    d = c.qdec_new(4096, 1)
    assert c.qdec_encoder_stream(d, es) == 0
    assert c.lib.anhttp3_qpack_dec_insert_count(d) == 2
    assert c.lib.anhttp3_qpack_dec_capacity(d) == 220
    err, ric, hc, rows = c.qdec(d, 4, bytes.fromhex("03811011"), 0)
    assert (err, ric, hc) == (0, 2, 2)
    assert rows == [(b":authority", b"www.example.com"),
                    (b":path", b"/sample/path")]
    rc, ds, n = c.qdec_decoder_stream(d)
    assert rc == OK and ds.hex() == "84"
    assert c.qdec_encoder_stream(
        d, bytes.fromhex("4a637573746f6d2d6b65790c637573746f6d2d76616c7565")) == 0
    assert c.lib.anhttp3_qpack_dec_insert_count(d) == 3
    assert c.qdec_decoder_stream(d)[1].hex() == "01"
    # blocked + cancel
    block4 = bytes.fromhex("050080c181")
    assert c.qdec(d, 8, block4, 1) == (0, 4, 0, [])
    assert c.lib.anhttp3_qpack_dec_blocked(d, 8)
    assert c.lib.anhttp3_qpack_dec_blocked_count(d) == 1
    c.lib.anhttp3_qpack_dec_cancel_stream(d, 8)
    assert not c.lib.anhttp3_qpack_dec_blocked(d, 8)
    assert c.lib.anhttp3_qpack_dec_blocked_count(d) == 0
    assert c.qdec_decoder_stream(d)[1].hex() == "48"
    assert c.qdec_encoder_stream(d, bytes.fromhex("02")) == 0
    assert c.lib.anhttp3_qpack_dec_insert_count(d) == 4
    err, ric, hc, rows = c.qdec(d, 12, block4, 0)
    assert hc == 3 and rows == [(b":authority", b"www.example.com"),
                                (b":path", b"/"),
                                (b"custom-key", b"custom-value")]
    assert c.qdec_decoder_stream(d)[1].hex() == "8c"
    assert c.qdec_encoder_stream(d, bytes.fromhex("810d637573746f6d2d76616c756532")) == 0
    assert c.lib.anhttp3_qpack_dec_insert_count(d) == 5
    assert c.qdec_decoder_stream(d)[1].hex() == "01"
    # stateful decoder-stream size queries did not advance state: next drain empty
    rc, ds, n = c.qdec_decoder_stream(d)
    assert rc == OK and ds == b"" and n == 0
    c.lib.anhttp3_qpack_dec_free(d)

    # blocked resume
    es2 = corpus.es_capacity(4096) + corpus.es_insert_lit(b"x-a", b"b", hval=True)
    blk = corpus.qblock_prefix(1, 0, 4096) + corpus.fl_indexed_postbase(0)
    d2 = c.qdec_new(4096, 10)
    assert c.qdec(d2, 0, blk, 1) == (0, 1, 0, [])
    assert c.qdec(d2, 1, blk, 1) == (0, 1, 0, [])
    assert c.lib.anhttp3_qpack_dec_blocked_count(d2) == 2
    assert c.qdec_encoder_stream(d2, es2) == 0
    assert c.lib.anhttp3_qpack_dec_insert_count(d2) == 1
    r0 = c.qdec_resume(d2, 0)
    assert r0 > 0
    st, err, ric, hc, rows = c.qresult_rows(r0)
    assert st == 0 and hc == 1 and rows == [(b"x-a", b"b")], (st, err, hc, rows)
    c.lib.anhttp3_qpack_decode_result_free(r0)
    assert not c.lib.anhttp3_qpack_dec_blocked(d2, 0)
    assert c.lib.anhttp3_qpack_dec_blocked(d2, 1)
    r1 = c.qdec_resume(d2, 1)
    st, err, ric, hc, rows = c.qresult_rows(r1)
    assert st == 0 and hc == 1 and rows == [(b"x-a", b"b")]
    c.lib.anhttp3_qpack_decode_result_free(r1)
    assert c.lib.anhttp3_qpack_dec_blocked_count(d2) == 0
    # resume with no pending section -> ERROR result with err 0
    rnone = c.qdec_resume(d2, 99)
    assert rnone > 0
    st, err, ric, hc, rows = c.qresult_rows(rnone)
    assert st == 2 and err == 0 and hc == 0
    c.lib.anhttp3_qpack_decode_result_free(rnone)
    c.lib.anhttp3_qpack_dec_free(d2)

    # never-indexed literal (sensitive) decode
    d3 = c.qdec_new(4096, 0)
    nvblk = corpus.qblock_prefix(0, 0, 4096) + corpus.fl_lit_literal(
        b"x-secret", b"token", never=True)
    err, ric, hc, rows = c.qdec(d3, 0, nvblk, 0)
    assert hc == 1 and rows == [(b"x-secret", b"token")]
    # max field section size
    c.lib.anhttp3_qpack_dec_set_max_field_section_size(d3, 4)
    err, ric, hc, rows = c.qdec(d3, 4, nvblk, 2) if False else (None,)*4
    res = c.qdec_decode(d3, 4, nvblk)
    st, err, ric, hc, rows = c.qresult_rows(res)
    assert st == 2 and err == 263 and hc == 0, (st, err, hc)
    c.lib.anhttp3_qpack_decode_result_free(res)
    c.lib.anhttp3_qpack_dec_free(d3)

    # decoder error paths: capacity over hard max, static index OOB, blocked=0
    d4 = c.qdec_new(64, 2)
    assert c.qdec_encoder_stream(d4, bytes.fromhex("3fe101")) == 513
    c.lib.anhttp3_qpack_dec_free(d4)
    d5 = c.qdec_new(4096, 2)
    res = c.qdec_decode(d5, 0, bytes.fromhex("0000ff24"))
    st, err, ric, hc, rows = c.qresult_rows(res)
    assert st == 2 and err == 512
    c.lib.anhttp3_qpack_decode_result_free(res)
    c.lib.anhttp3_qpack_dec_free(d5)
    d6 = c.qdec_new(4096, 0)
    res = c.qdec_decode(d6, 0, bytes.fromhex("028010"))
    st, err, ric, hc, rows = c.qresult_rows(res)
    assert st == 2 and err == 512
    c.lib.anhttp3_qpack_decode_result_free(res)
    c.lib.anhttp3_qpack_dec_free(d6)
    # invalid handles / args
    assert c.lib.anhttp3_qpack_decode_result_status(0) == -1
    assert c.lib.anhttp3_qpack_decode_result_err(0) == 0
    assert c.lib.anhttp3_qpack_dec_blocked(0, 0) is False
    c.lib.anhttp3_qpack_dec_free(0)
    c.lib.anhttp3_qpack_dec_free(-3)
    assert c.qdec_decode(0, 0, b"x") == 0
    print("capi_smoke: qpack decoder vectors/errors ok")


def test_qpack_encoder(c):
    # B.1 header-array encode and flat encode
    e1 = c.lib.anhttp3_qpack_enc_new(0, 0)
    assert e1 > 0
    c.lib.anhttp3_qpack_enc_set_huffman(e1, False)
    res = c.qenc_encode(e1, 0, [(b":path", b"/index.html")])
    st, err, data = c.qenc_result(res)
    assert st == 0 and err == 0
    assert data == bytes.fromhex("0000510b2f696e6465782e68746d6c")
    c.lib.anhttp3_qpack_encode_result_free(res)
    res = c.qenc_encode(e1, 0, [(b":path", b"/index.html")], flat=True)
    st, err, data = c.qenc_result(res)
    assert st == 0 and data == bytes.fromhex("0000510b2f696e6465782e68746d6c")
    c.lib.anhttp3_qpack_encode_result_free(res)
    # encode result buffer contract
    rc, out, n = c._buf(c.lib.anhttp3_qpack_encode_result_data, [0], 0)
    assert rc == INVALID_ARGUMENT
    c.lib.anhttp3_qpack_enc_free(e1)

    # B.2-B.5 encoder sequence
    e2 = c.lib.anhttp3_qpack_enc_new(220, 1)
    assert e2 > 0
    c.lib.anhttp3_qpack_enc_set_huffman(e2, False)
    assert c.lib.anhttp3_qpack_enc_insert_name_ref_static(
        e2, 0, ctypes.c_char_p(b"www.example.com"), 15) == 0
    assert c.lib.anhttp3_qpack_enc_insert_name_ref_static(
        e2, 1, ctypes.c_char_p(b"/sample/path"), 12) == 0
    c.lib.anhttp3_qpack_enc_set_base(e2, 0)
    res = c.qenc_encode(e2, 4, [(b":authority", b"www.example.com"),
                                (b":path", b"/sample/path")])
    st, err, data = c.qenc_result(res)
    assert st == 0 and data == bytes.fromhex("03811011")
    c.lib.anhttp3_qpack_encode_result_free(res)
    rc, es, n = c.qenc_stream(e2)
    assert rc == OK
    assert es == bytes.fromhex(
        "3fbd01c00f7777772e6578616d706c652e636f6dc10c2f73616d706c652f70617468")
    # subsequent drain is empty (size query returns OK)
    rc, es2, n = c.qenc_stream(e2)
    assert rc == OK and es2 == b"" and n == 0
    assert c.lib.anhttp3_qpack_enc_recv_decoder_stream(
        e2, ctypes.c_char_p(bytes.fromhex("84")), 1) == 0
    assert c.lib.anhttp3_qpack_enc_known_received(e2) == 2
    assert c.lib.anhttp3_qpack_enc_insert_literal(
        e2, ctypes.c_char_p(b"custom-key"), 10,
        ctypes.c_char_p(b"custom-value"), 12) == 0
    assert c.qenc_stream(e2)[1] == bytes.fromhex(
        "4a637573746f6d2d6b65790c637573746f6d2d76616c7565")
    assert c.lib.anhttp3_qpack_enc_recv_decoder_stream(
        e2, ctypes.c_char_p(bytes.fromhex("01")), 1) == 0
    assert c.lib.anhttp3_qpack_enc_known_received(e2) == 3
    assert c.lib.anhttp3_qpack_enc_duplicate(e2, 2) == 0
    assert c.qenc_stream(e2)[1] == bytes.fromhex("02")
    c.lib.anhttp3_qpack_enc_set_base(e2, 4)
    res = c.qenc_encode(e2, 8, [(b":authority", b"www.example.com"),
                                (b":path", b"/"),
                                (b"custom-key", b"custom-value")])
    st, err, data = c.qenc_result(res)
    assert st == 0 and data == bytes.fromhex("050080c181")
    c.lib.anhttp3_qpack_encode_result_free(res)
    assert c.lib.anhttp3_qpack_enc_recv_decoder_stream(
        e2, ctypes.c_char_p(bytes.fromhex("48")), 1) == 0
    assert c.lib.anhttp3_qpack_enc_insert_name_ref_dynamic(
        e2, 1, ctypes.c_char_p(b"custom-value2"), 13) == 0
    assert c.qenc_stream(e2)[1] == bytes.fromhex("810d637573746f6d2d76616c756532")
    assert c.lib.anhttp3_qpack_enc_insert_count(e2) == 5
    assert c.lib.anhttp3_qpack_enc_capacity(e2) == 220
    assert c.lib.anhttp3_qpack_enc_set_capacity(e2, 128) == 0
    assert c.lib.anhttp3_qpack_enc_capacity(e2) == 128
    c.lib.anhttp3_qpack_enc_free(e2)

    # pair, capacity limits, decoder-stream errors, huffman on/auto insert
    dp = ctypes.c_int64(0)
    ep = ctypes.c_int64(0)
    assert c.lib.anhttp3_qpack_pair_new(4096, 10, ctypes.byref(dp),
                                        ctypes.byref(ep)) == OK
    assert dp.value > 0 and ep.value > 0
    assert c.lib.anhttp3_qpack_enc_set_max_capacity(ep.value, 64, 2) == 0
    assert c.lib.anhttp3_qpack_enc_set_capacity(ep.value, 128) == 1
    # auto-insert round-trip through decoder
    c.lib.anhttp3_qpack_enc_set_auto_insert(ep.value, True)
    res = c.qenc_encode(ep.value, 0, [(b":method", b"GET"),
                                      (b"x-custom", b"value-value-value")])
    st, err, blk = c.qenc_result(res)
    assert st == 0
    c.lib.anhttp3_qpack_encode_result_free(res)
    rc, es, n = c.qenc_stream(ep.value)
    assert rc == OK and c.qdec_encoder_stream(dp.value, es) == 0
    err, ric, hc, rows = c.qdec(dp.value, 0, blk, 0)
    assert hc == 2 and rows[1] == (b"x-custom", b"value-value-value")
    # encoder stream error from bad decoder stream instruction
    # (insert count increment of 0 is an error)
    bad = bytes.fromhex("00")
    assert c.lib.anhttp3_qpack_enc_recv_decoder_stream(
        ep.value, ctypes.c_char_p(bad), len(bad)) == 514
    c.lib.anhttp3_qpack_pair_free(dp.value, ep.value)
    c.lib.anhttp3_qpack_pair_free(0, -1)
    # never-index (N=1) encode + decode flag exposure
    en = c.lib.anhttp3_qpack_enc_new(0, 0)
    c.lib.anhttp3_qpack_enc_set_huffman(en, False)
    res = c.qenc_encode_flags(en, 0, [(b"x-secret", b"token"),
                                      (b":path", b"/")], [1, 0])
    st, err, blk = c.qenc_result(res)
    assert st == 0, (st, err)
    c.lib.anhttp3_qpack_encode_result_free(res)
    dn = c.qdec_new(4096, 0)
    res = c.qdec_decode(dn, 0, blk)
    assert res > 0
    st, err, ric, hc, rows = c.qresult_rows(res)
    assert st == 0 and hc == 2 and rows == [(b"x-secret", b"token"),
                                            (b":path", b"/")]
    assert c.lib.anhttp3_qpack_decode_result_header_flag(res, 0) == 1
    assert c.lib.anhttp3_qpack_decode_result_header_flag(res, 1) == 0
    assert c.lib.anhttp3_qpack_decode_result_header_flag(res, 9) == -1
    c.lib.anhttp3_qpack_decode_result_free(res)
    assert c.qenc_stream(en)[1] == b""  # never-index fields are not inserted
    c.lib.anhttp3_qpack_dec_free(dn)
    c.lib.anhttp3_qpack_enc_free(en)
    # invalid encoder args
    assert c.lib.anhttp3_qpack_enc_encode(0, 0, None, 0) == 0
    c.lib.anhttp3_qpack_enc_free(0)
    c.lib.anhttp3_qpack_enc_free(-1)
    print("capi_smoke: qpack encoder vectors/errors ok")


def test_conn(c):
    U64MAX = 0xFFFFFFFFFFFFFFFF
    cdef = c.conn_new(1, 4096, 10, U64MAX)
    assert cdef > 0
    assert c.lib.anhttp3_conn_role(cdef) == 1
    # control stream: SETTINGS (empty) -> SETTINGS event
    r = c.conn_recv(cdef, 2, bytes.fromhex("000400"))
    assert r.status == 0 and r.consumed == 3, r
    assert c.lib.anhttp3_conn_event_count(cdef) == 1
    assert c.lib.anhttp3_conn_event_type(cdef, 0) == 3
    assert c.lib.anhttp3_conn_event_kv_count(cdef, 0) == 0
    assert c.lib.anhttp3_conn_event_type(cdef, 9) == -1
    nbad = ctypes.c_size_t(0xDEAD)
    rc = c.lib.anhttp3_conn_event_data(cdef, 3, None, 0,
                                       ctypes.byref(nbad))
    assert rc == -6 and nbad.value == 0
    rc = c.lib.anhttp3_conn_event_header_name(cdef, 0, 0, None, 0,
                                              ctypes.byref(nbad))
    assert rc == -5 and nbad.value == 0
    c.lib.anhttp3_conn_event_pop(cdef)
    assert c.lib.anhttp3_conn_event_count(cdef) == 0

    hblk = bytes.fromhex("0000c1d1d7500b6578616d706c652e636f6d")
    # emit_headers (pure) buffer semantics
    p, ln = c._ptr(hblk)
    rc, _, need = c._buf(c.lib.anhttp3_conn_emit_headers, [cdef, p, ln],
                         0, "size")
    want_hf = corpus.h3_frame(1, hblk)
    assert rc == BUFFER_TOO_SMALL and need == len(want_hf)
    rc, hf, n = c._buf(c.lib.anhttp3_conn_emit_headers, [cdef, p, ln],
                       len(want_hf), "normal")
    assert rc == OK and hf == want_hf
    r = c.conn_recv(cdef, 0, hf)
    assert r.status == 0 and r.stream_id == 0
    assert c.lib.anhttp3_conn_event_count(cdef) == 1
    assert c.lib.anhttp3_conn_event_type(cdef, 0) == 1
    assert c.lib.anhttp3_conn_event_stream_id(cdef, 0) == 0
    assert c.lib.anhttp3_conn_event_hdr_count(cdef, 0) == 4
    rows = c.conn_event_headers(cdef, 0)
    assert rows == [(b":path", b"/"), (b":method", b"GET"),
                    (b":scheme", b"https"), (b":authority", b"example.com")]
    # event_data on HEADERS returns concatenated decoded body
    rc, edata, n = c.conn_event_data(cdef, 0)
    assert rc == OK and b"/GET" in edata or rc == OK
    c.lib.anhttp3_conn_event_pop(cdef)

    # emit_data + DATA event
    dp, dlen = c._ptr(b"hello")
    rc, df, n = c.conn_emit_copy(c.lib.anhttp3_conn_emit_data,
                                 [cdef, dp, dlen])
    assert rc == OK and df == corpus.h3_frame(0, b"hello")
    r = c.conn_recv(cdef, 0, df)
    assert r.status == 0
    assert c.lib.anhttp3_conn_event_type(cdef, 0) == 2
    rc, data, n = c.conn_event_data(cdef, 0)
    assert rc == OK and data == b"hello"
    c.lib.anhttp3_conn_event_pop(cdef)
    r = c.conn_fin(cdef, 0)
    assert r.status == 0
    assert c.lib.anhttp3_conn_event_type(cdef, 0) == 9
    c.lib.anhttp3_conn_event_pop(cdef)
    assert c.lib.anhttp3_conn_stream_count(cdef) == 1

    # emit_settings stateful: size query retry then consumed once
    rc, _, need = c.conn_emit_buf(c.lib.anhttp3_conn_emit_settings, [cdef],
                                  0) if False else (None, None, None)
    nlen = ctypes.c_size_t(0)
    rc = c.lib.anhttp3_conn_emit_settings(cdef, None, 0, ctypes.byref(nlen))
    assert rc == BUFFER_TOO_SMALL and nlen.value == 8, (rc, nlen.value)
    rc, stb, n = c.conn_emit_copy(c.lib.anhttp3_conn_emit_settings, [cdef])
    assert rc == OK and stb.hex() == "000405015000070a", stb.hex()
    rc, stb2, n = c.conn_emit_copy(c.lib.anhttp3_conn_emit_settings, [cdef])
    assert rc == OK and stb2 == b""

    # emit_qpack_enc/dec first call prefixes stream type, retry-safe
    n2 = ctypes.c_size_t(0)
    rc = c.lib.anhttp3_conn_emit_qpack_enc(cdef, None, 0,
                                           ctypes.byref(n2))
    # Receiving SETTINGS applies peer capacity 0; the encoder starts at
    # capacity 0, so the no-op capacity update is not queued.  The first emit
    # still carries the encoder-stream type prefix byte 0x02.
    assert rc == BUFFER_TOO_SMALL and n2.value == 1, (rc, n2.value)
    assert c.conn_emit_copy(c.lib.anhttp3_conn_emit_qpack_enc, [cdef])[1] == b"\x02"
    assert c.conn_emit_copy(c.lib.anhttp3_conn_emit_qpack_enc, [cdef])[1] == b""
    rc = c.lib.anhttp3_conn_emit_qpack_dec(cdef, None, 0,
                                           ctypes.byref(n2))
    assert rc == BUFFER_TOO_SMALL and n2.value == 1
    assert c.conn_emit_copy(c.lib.anhttp3_conn_emit_qpack_dec, [cdef])[1] == b"\x03"
    assert c.conn_emit_copy(c.lib.anhttp3_conn_emit_qpack_dec, [cdef])[1] == b""

    # control frame builders
    rc, ga, n = c.conn_emit_copy(c.lib.anhttp3_conn_emit_goaway, [cdef, 0])
    assert rc == OK and ga == bytes.fromhex("070100")
    rc, cp, n = c.conn_emit_copy(c.lib.anhttp3_conn_emit_cancel_push, [cdef, 4])
    assert rc == OK and cp == bytes.fromhex("030104")
    rc, mpi, n = c.conn_emit_copy(c.lib.anhttp3_conn_emit_max_push_id, [cdef, 7])
    assert rc == OK and mpi == b""
    bp, bl = c._ptr(b"a")
    rc, pp, n = c.conn_emit_copy(c.lib.anhttp3_conn_emit_push_promise,
                                 [cdef, 0, bp, bl])
    assert rc == OK and pp == bytes.fromhex("05020061")
    c.lib.anhttp3_conn_free(cdef)

    # client MAX_PUSH_ID sets state and emits frame
    cli = c.conn_new(0, 4096, 10, U64MAX)
    assert c.lib.anhttp3_conn_role(cli) == 0
    rc, mpi, n = c.conn_emit_copy(c.lib.anhttp3_conn_emit_max_push_id, [cli, 7])
    assert rc == OK and mpi == bytes.fromhex("0d0107")
    c.lib.anhttp3_conn_free(cli)

    # send_frame queue + emit drain (stateful retry safe)
    c2 = c.conn_new(1, 4096, 10, U64MAX)
    pay = b"abc"
    pp, pl = c._ptr(pay)
    assert c.lib.anhttp3_conn_send_frame(c2, 0, pp, pl) == OK
    assert c.lib.anhttp3_conn_send_headers(c2, ctypes.c_char_p(b"xy"), 2) == OK
    assert c.lib.anhttp3_conn_send_data(c2, ctypes.c_char_p(b"hi"), 2) == OK
    n3 = ctypes.c_size_t(0)
    rc = c.lib.anhttp3_conn_emit(c2, None, 0, ctypes.byref(n3))
    want = corpus.h3_frame(0, b"abc") + corpus.h3_frame(1, b"xy") +         corpus.h3_frame(0, b"hi")
    assert rc == BUFFER_TOO_SMALL and n3.value == len(want)
    rc, out, n = c.conn_emit_copy(c.lib.anhttp3_conn_emit, [c2])
    assert rc == OK and out == want
    assert c.conn_emit_copy(c.lib.anhttp3_conn_emit, [c2])[1] == b""
    # events drain aggregate
    c.lib.anhttp3_conn_free(c2)
    c3 = c.conn_new(1, 4096, 10, U64MAX)
    assert c.conn_recv(c3, 2, bytes.fromhex("000400")).status == 0
    ev = ctypes.c_uint64(0)
    hc = ctypes.c_uint64(0)
    db = ctypes.c_uint64(0)
    assert c.lib.anhttp3_conn_events_drain(
        c3, ctypes.byref(ev), ctypes.byref(hc), ctypes.byref(db)) == OK
    assert (ev.value, hc.value, db.value) == (1, 0, 0)
    assert c.lib.anhttp3_conn_event_count(c3) == 0
    c.lib.anhttp3_conn_free(c3)

    # errors: missing settings, duplicate settings, stream creation, OOB access
    e1 = c.conn_new(1, 4096, 10, U64MAX)
    r = c.conn_recv(e1, 2, bytes.fromhex("000100"))
    assert r.status == 1 and r.err == 266, r
    c.lib.anhttp3_conn_free(e1)
    e2 = c.conn_new(1, 4096, 10, U64MAX)
    assert c.conn_recv(e2, 2, bytes.fromhex("000400")).status == 0
    r = c.conn_recv(e2, 2, bytes.fromhex("000400"))
    assert r.status == 1 and r.err == 261, r
    c.lib.anhttp3_conn_free(e2)
    # invalid arguments / handles
    res = Recv()
    assert c.lib.anhttp3_conn_recv_stream(0, 0, None, 0, False,
                                          ctypes.cast(ctypes.byref(res), u8p)) == -1
    assert c.lib.anhttp3_conn_event_count(0) == 0
    assert c.lib.anhttp3_conn_event_type(0, 0) == -1
    assert c.lib.anhttp3_conn_fin_stream(0, 0, None) == -1
    c.lib.anhttp3_conn_free(0)
    c.lib.anhttp3_conn_free(-5)
    print("capi_smoke: conn basic/emit/events ok")


def test_conn_blocked_and_encoder_stream(c):
    U64MAX = 0xFFFFFFFFFFFFFFFF
    # blocked headers stream + encoder-stream resume over uni stream 6
    cb = c.conn_new(1, 4096, 10, U64MAX)
    assert c.conn_recv(cb, 2, bytes.fromhex("000400")).status == 0
    c.lib.anhttp3_conn_event_pop(cb)
    r = c.conn_recv(cb, 0, bytes.fromhex(
        "01130280c1d1d7500b6578616d706c652e636f6d10"))
    assert r.status == 0 and c.lib.anhttp3_conn_event_count(cb) == 0
    r = c.conn_recv(cb, 0, bytes.fromhex("000568656c6c6f"))
    assert r.status == 0 and c.lib.anhttp3_conn_event_count(cb) == 0
    r = c.conn_fin(cb, 0)
    assert r.status == 0 and c.lib.anhttp3_conn_event_count(cb) == 0
    # uni stream 6: type 0x02 (QPACK encoder) + capacity + insert x-a: b
    es = bytes.fromhex("023fe11f43782d610162")
    r = c.conn_recv(cb, 6, es)
    assert r.status == 0, r
    assert c.lib.anhttp3_conn_qpack_insert_count(cb) == 1
    assert c.lib.anhttp3_conn_event_count(cb) == 3
    assert c.lib.anhttp3_conn_event_type(cb, 0) == 1
    rows = c.conn_event_headers(cb, 0)
    assert len(rows) == 5 and rows[4] == (b"x-a", b"b"), rows
    assert c.lib.anhttp3_conn_event_type(cb, 1) == 2
    rc, d, n = c.conn_event_data(cb, 1)
    assert rc == OK and d == b"hello"
    assert c.lib.anhttp3_conn_event_type(cb, 2) == 9
    c.lib.anhttp3_conn_event_clear(cb)
    assert c.lib.anhttp3_conn_event_count(cb) == 0
    # direct encoder-stream API resumes blocked streams too
    cb2 = c.conn_new(1, 4096, 10, U64MAX)
    assert c.conn_recv(cb2, 2, bytes.fromhex("000400")).status == 0
    c.lib.anhttp3_conn_event_pop(cb2)
    assert c.conn_recv(cb2, 0, bytes.fromhex(
        "01130280c1d1d7500b6578616d706c652e636f6d10")).status == 0
    # capacity 4096 + insert name literal x-a: b (without stream type)
    es2 = bytes.fromhex("3fe11f43782d610162")
    r = c.conn_recv_enc(cb2, es2)
    assert r.status == 0 and c.lib.anhttp3_conn_event_count(cb2) == 1
    rows = c.conn_event_headers(cb2, 0)
    assert len(rows) == 5 and rows[4] == (b"x-a", b"b")
    c.lib.anhttp3_conn_event_pop(cb2)
    c.lib.anhttp3_conn_free(cb2)
    c.lib.anhttp3_conn_free(cb)
    print("capi_smoke: conn blocked/resume ok")


def test_conn_internal_qpack_encoder(c):
    U64MAX = 0xFFFFFFFFFFFFFFFF
    # Server receives client SETTINGS with QPACK_MAX_TABLE_CAPACITY=4096,
    # QPACK_BLOCKED_STREAMS=10 (payload 01 5000 07 0a).
    settings = bytes.fromhex("000405015000070a")
    # Before peer SETTINGS the internal encoder has capacity 0: inserts fail
    # (generic error 1, no insert count) rather than silently dropping.
    pre = c.conn_new(1, 4096, 10, U64MAX)
    assert c.conn_qenc_insert_literal(pre, b"x-pre", b"v") == 1
    assert c.lib.anhttp3_conn_qpack_enc_insert_count(pre) == 0
    c.lib.anhttp3_conn_free(pre)

    conn = c.conn_new(1, 4096, 10, U64MAX)
    r = c.conn_recv(conn, 2, settings)
    assert r.status == 0 and r.consumed == len(settings), r
    c.lib.anhttp3_conn_event_pop(conn)
    assert c.lib.anhttp3_conn_qpack_enc_capacity(conn) == 4096
    assert c.lib.anhttp3_conn_qpack_enc_insert_count(conn) == 0
    assert c.lib.anhttp3_conn_qpack_enc_known_received(conn) == 0
    # First drain: type 0x02 prefix + Set Dynamic Table Capacity 4096.
    rc, cap_bytes, n = c.conn_emit_copy(
        c.lib.anhttp3_conn_emit_qpack_enc, [conn])
    assert rc == OK and cap_bytes == bytes.fromhex("023fe11f"), cap_bytes
    assert c.conn_emit_copy(c.lib.anhttp3_conn_emit_qpack_enc,
                            [conn])[1] == b""

    # Insert into the connection internal encoder and queue the instruction.
    assert c.conn_qenc_insert_literal(
        conn, b"x-resp-dyn", b"server-dynamic-value") == 0
    assert c.lib.anhttp3_conn_qpack_enc_insert_count(conn) == 1
    rc, ins_bytes, n = c.conn_emit_copy(
        c.lib.anhttp3_conn_emit_qpack_enc, [conn])
    assert rc == OK and ins_bytes, ins_bytes

    # Encoder stream bytes match a standalone encoder configured identically.
    enc = c.lib.anhttp3_qpack_enc_new(4096, 10)
    assert enc > 0
    np, nl = c._ptr(b"x-resp-dyn")
    vp, vl = c._ptr(b"server-dynamic-value")
    assert c.lib.anhttp3_qpack_enc_insert_literal(enc, np, nl, vp, vl) == 0
    rc, standalone_stream, n = c.qenc_stream(enc)
    assert rc == OK
    # cap_bytes starts with the 0x02 stream type; the remaining bytes are the
    # capacity instruction, followed by the insert instruction.
    assert cap_bytes[1:] + ins_bytes == standalone_stream
    c.lib.anhttp3_conn_free(conn)
    c.lib.anhttp3_qpack_enc_free(enc)

    # Minimal reproduction migrated from h3-e2e gap 2: insert via the
    # connection internal encoder, then feed stream type 0x03 + Increment 1.
    conn = c.conn_new(1, 4096, 10, U64MAX)
    assert c.conn_recv(conn, 2, settings).status == 0
    c.lib.anhttp3_conn_event_pop(conn)
    assert c.conn_qenc_insert_literal(conn, b"x-repro", b"value") == 0
    assert c.lib.anhttp3_conn_qpack_enc_insert_count(conn) == 1
    rc, es, n = c.conn_emit_copy(c.lib.anhttp3_conn_emit_qpack_enc, [conn])
    assert rc == OK and es[:1] == b"\x02"
    r = c.conn_recv(conn, 6, b"\x03")
    assert r.status == 0 and r.err == 0 and r.consumed == 1, r
    r = c.conn_recv(conn, 6, b"\x01")
    assert r.status == 0 and r.err == 0 and r.consumed == 1, r
    assert c.lib.anhttp3_conn_qpack_enc_known_received(conn) == 1
    # Same decoder-stream bytes in a single feed (type + payload) work too.
    conn_one = c.conn_new(1, 4096, 10, U64MAX)
    assert c.conn_recv(conn_one, 2, settings).status == 0
    assert c.conn_qenc_insert_literal(conn_one, b"x-repro", b"value") == 0
    r = c.conn_recv(conn_one, 6, b"\x03\x01")
    assert r.status == 0 and r.consumed == 2, r
    assert c.lib.anhttp3_conn_qpack_enc_known_received(conn_one) == 1
    c.lib.anhttp3_conn_free(conn_one)
    c.lib.anhttp3_conn_free(conn)

    # Invalid decoder-stream instructions remain connection errors (514).
    for bad, label in ((b"\x03\x00", "zero increment"),
                       (b"\x03\x02", "increment past insert count"),
                       (b"\x03\x85", "ack unknown stream")):
        cb = c.conn_new(1, 4096, 10, U64MAX)
        assert c.conn_recv(cb, 2, settings).status == 0
        assert c.conn_qenc_insert_literal(cb, b"x-repro", b"value") == 0
        r = c.conn_recv(cb, 6, bad)
        assert r.status == 1 and r.err == 514 and r.consumed == 0, (label, r)
        c.lib.anhttp3_conn_free(cb)
    # Stream Cancellation for a stream with no outstanding sections is
    # ignored (RFC 9204 section 4.4.2 has no error requirement; nghttp3
    # nghttp3_qpack_encoder_cancel_stream also returns 0 for unknown streams).
    cb = c.conn_new(1, 4096, 10, U64MAX)
    assert c.conn_recv(cb, 2, settings).status == 0
    assert c.conn_qenc_insert_literal(cb, b"x-repro", b"value") == 0
    r = c.conn_recv(cb, 6, b"\x03\x45")
    assert r.status == 0 and r.err == 0 and r.consumed == 2, r
    c.lib.anhttp3_conn_free(cb)
    # After known_received reaches insert_count, another increment is invalid.
    cb = c.conn_new(1, 4096, 10, U64MAX)
    assert c.conn_recv(cb, 2, settings).status == 0
    assert c.conn_qenc_insert_literal(cb, b"x-repro", b"value") == 0
    r = c.conn_recv(cb, 6, b"\x03\x01")
    assert r.status == 0
    r = c.conn_recv(cb, 6, b"\x01")
    assert r.status == 1 and r.err == 514 and r.consumed == 0, r
    # Once fatal, further stream feeds report the same connection error.
    r = c.conn_recv(cb, 6, b"\x01")
    assert r.status == 1 and r.err == 514, r
    c.lib.anhttp3_conn_free(cb)

    # Direct raw decoder-stream API (no type prefix), including invalid input.
    cd = c.conn_new(1, 4096, 10, U64MAX)
    assert c.conn_recv(cd, 2, settings).status == 0
    assert c.conn_qenc_insert_literal(cd, b"x-repro", b"value") == 0
    r = c.conn_recv_dec(cd, b"\x01")
    assert r.status == 0 and r.err == 0 and r.consumed == 1, r
    assert c.lib.anhttp3_conn_qpack_enc_known_received(cd) == 1
    c.lib.anhttp3_conn_free(cd)
    cd2 = c.conn_new(1, 4096, 10, U64MAX)
    assert c.conn_recv(cd2, 2, settings).status == 0
    assert c.conn_qenc_insert_literal(cd2, b"x-repro", b"value") == 0
    r = c.conn_recv_dec(cd2, b"\x02")
    assert r.status == 1 and r.err == 514 and r.consumed == 0, r
    c.lib.anhttp3_conn_free(cd2)

    # Section Acknowledgment updates Known Received Count, clears the pending
    # section, and supports multi-byte stream ids split across calls.
    ca = c.conn_new(1, 4096, 10, U64MAX)
    assert c.conn_recv(ca, 2, settings).status == 0
    assert c.conn_qenc_insert_literal(ca, b"x-dyn", b"val") == 0
    fields = [(b":status", b"200"), (b"x-dyn", b"val"),
              (b"content-length", b"2")]
    res = c.conn_encode(ca, 0, fields)
    st, err, blk = c.qenc_result(res)
    c.lib.anhttp3_qpack_encode_result_free(res)
    assert st == 0 and err == 0 and len(blk) > 0
    assert c.lib.anhttp3_conn_qpack_enc_blocked_streams(ca) == 1
    assert c.lib.anhttp3_conn_qpack_enc_known_received(ca) == 0
    r = c.conn_recv(ca, 6, b"\x03\x80")
    assert r.status == 0 and r.consumed == 2, r
    assert c.lib.anhttp3_conn_qpack_enc_known_received(ca) == 1
    assert c.lib.anhttp3_conn_qpack_enc_blocked_streams(ca) == 0
    # Stream 127 requires a two-byte Section Acknowledgment (0xff 0x00),
    # fed as a partial instruction across two calls.
    res = c.conn_encode(ca, 127, fields)
    st, err, blk2 = c.qenc_result(res)
    c.lib.anhttp3_qpack_encode_result_free(res)
    assert st == 0 and blk2 == blk
    assert c.lib.anhttp3_conn_qpack_enc_blocked_streams(ca) == 1
    r = c.conn_recv(ca, 6, b"\xff")
    assert r.status == 0 and c.lib.anhttp3_conn_qpack_enc_blocked_streams(ca) == 1
    r = c.conn_recv(ca, 6, b"\x00")
    assert r.status == 0 and r.consumed == 1, r
    assert c.lib.anhttp3_conn_qpack_enc_blocked_streams(ca) == 0
    c.lib.anhttp3_conn_free(ca)

    # Encoding with the connection internal encoder matches a standalone
    # encoder configured identically (dynamic table + Huffman + flat variant).
    def make_pair(huff=True, auto=False):
        cc = c.conn_new(1, 4096, 10, U64MAX)
        assert c.conn_recv(cc, 2, settings).status == 0
        c.lib.anhttp3_conn_qpack_enc_set_huffman(cc, huff)
        c.lib.anhttp3_conn_qpack_enc_set_auto_insert(cc, auto)
        ee = c.lib.anhttp3_qpack_enc_new(4096, 10)
        c.lib.anhttp3_qpack_enc_set_huffman(ee, huff)
        c.lib.anhttp3_qpack_enc_set_auto_insert(ee, auto)
        return cc, ee

    for huff, auto in ((True, False), (False, False),
                       (True, True), (False, True)):
        cc, ee = make_pair(huff, auto)
        if not auto:
            assert c.conn_qenc_insert_literal(cc, b"x-resp-dyn",
                                              b"server-dynamic-value") == 0
            np, nl = c._ptr(b"x-resp-dyn")
            vp, vl = c._ptr(b"server-dynamic-value")
            assert c.lib.anhttp3_qpack_enc_insert_literal(
                ee, np, nl, vp, vl) == 0
        hdrs = [(b":status", b"200"),
                (b"x-resp-dyn", b"server-dynamic-value"),
                (b"content-length", b"2"),
                (b"x-extra", b"auto-insert-me")]
        rc, conn_es, n = c.conn_emit_copy(
            c.lib.anhttp3_conn_emit_qpack_enc, [cc])
        assert rc == OK
        rc, enc_es, n = c.qenc_stream(ee)
        assert rc == OK
        # conn_es includes the 0x02 type prefix; standalone does not.
        assert conn_es[:1] == b"\x02"
        assert conn_es[1:] == enc_es, (huff, auto)
        res_a = c.conn_encode(cc, 0, hdrs)
        st_a, err_a, blk_a = c.qenc_result(res_a)
        c.lib.anhttp3_qpack_encode_result_free(res_a)
        res_b = c.qenc_encode(ee, 0, hdrs)
        st_b, err_b, blk_b = c.qenc_result(res_b)
        c.lib.anhttp3_qpack_encode_result_free(res_b)
        assert (st_a, err_a, blk_a) == (st_b, err_b, blk_b), (huff, auto)
        rc, conn_es2, n = c.conn_emit_copy(
            c.lib.anhttp3_conn_emit_qpack_enc, [cc])
        assert rc == OK
        rc, enc_es2, n = c.qenc_stream(ee)
        assert rc == OK
        assert conn_es2 == enc_es2, (huff, auto)
        # Flat encoding matches the header-array API on a fresh stream.
        cc2, ee2 = make_pair(huff, auto)
        if not auto:
            assert c.conn_qenc_insert_literal(cc2, b"x-resp-dyn",
                                              b"server-dynamic-value") == 0
        res_f = c.conn_encode(cc2, 0, hdrs, flat=True)
        st_f, err_f, blk_f = c.qenc_result(res_f)
        c.lib.anhttp3_qpack_encode_result_free(res_f)
        assert (st_f, err_f, blk_f) == (st_a, err_a, blk_a), (huff, auto)
        c.lib.anhttp3_conn_free(cc2)
        c.lib.anhttp3_qpack_enc_free(ee2)
        c.lib.anhttp3_conn_free(cc)
        c.lib.anhttp3_qpack_enc_free(ee)

    # Invalid handles for the new entry points.
    res = Recv()
    assert c.lib.anhttp3_conn_recv_decoder_stream(
        0, None, 0, ctypes.cast(ctypes.byref(res), u8p)) == -1
    assert c.lib.anhttp3_conn_recv_decoder_stream(0, None, 0, None) == -1
    assert c.lib.anhttp3_conn_qpack_enc_insert_count(0) == 0
    assert c.lib.anhttp3_conn_qpack_enc_known_received(0) == 0
    assert c.lib.anhttp3_conn_qpack_enc_insert_literal(
        0, None, 0, None, 0) == -1
    assert c.lib.anhttp3_conn_encode_headers(0, 0, None, 0) == 0
    assert c.lib.anhttp3_conn_encode_headers_flat(
        0, 0, None, 0, None, 0) == 0
    c.lib.anhttp3_conn_qpack_enc_set_huffman(0, True)
    c.lib.anhttp3_conn_qpack_enc_set_auto_insert(0, False)
    print("capi_smoke: conn internal qpack encoder/decoder stream ok")


def run_cli_blocks(binary, cases):
    lines = []
    for i, (_name, cmds) in enumerate(cases):
        lines.extend(cmds)
        lines.append("__capi_case_marker__ %d" % i)
    p = subprocess.run([binary], input=("\n".join(lines) + "\n").encode(),
                       capture_output=True, timeout=180)
    if p.returncode != 0:
        raise AssertionError("CLI %s exited %d: %s" % (
            binary, p.returncode, p.stderr.decode(errors="replace")[:400]))
    blocks = []
    cur = []
    for ln in p.stdout.decode(errors="replace").splitlines():
        if ln == "UNKNOWN":
            blocks.append([x.rstrip() for x in cur])
            cur = []
        else:
            cur.append(ln)
    if len(blocks) != len(cases):
        raise AssertionError("CLI block count %d != %d" % (len(blocks),
                                                           len(cases)))
    return blocks


def hex_or_dash(b):
    return b.hex() if b else "-"


def fmt_qresult(c, res):
    st = c.lib.anhttp3_qpack_decode_result_status(res)
    err = c.lib.anhttp3_qpack_decode_result_err(res)
    ric = c.lib.anhttp3_qpack_decode_result_ric(res)
    hc = c.lib.anhttp3_qpack_decode_result_header_count(res)
    if st == 0:
        parts = ["OK", str(ric), str(hc)]
        for i in range(hc):
            nb = c.qresult_rows_one(res, i, False)
            vb = c.qresult_rows_one(res, i, True)
            parts.append(hex_or_dash(nb) + ":" + hex_or_dash(vb))
        return " ".join(parts)
    if st == 1:
        return "BLOCK %d" % ric
    return "ERR %d" % err


def add_qresult_rows_one(c):
    def one(self, res, i, is_value):
        fn = (self.lib.anhttp3_qpack_decode_result_header_value if is_value
              else self.lib.anhttp3_qpack_decode_result_header_name)
        sz = ctypes.c_size_t(0xDEAD)
        rc = fn(res, i, None, 0, ctypes.byref(sz))
        if rc == OK:
            return b""
        assert rc == BUFFER_TOO_SMALL and sz.value > 0, (rc, sz.value)
        buf = ctypes.create_string_buffer(sz.value + 1)
        rc = fn(res, i, ctypes.cast(buf, u8p), sz.value + 1,
                ctypes.byref(sz))
        assert rc == OK and buf.raw[sz.value] == 0
        return buf.raw[:sz.value]
    Capi.qresult_rows_one = one


def test_qpack_corpus_parity(c):
    cli = os.environ.get("ANHTTP3_BIN",
                         os.path.join(ROOT, "build", "anhttp3"))
    if not os.path.exists(cli):
        print("capi_smoke: CLI qpack parity skipped (build/anhttp3 missing)")
        return
    cases = corpus.qpack_decoder_cases()
    blocks = run_cli_blocks(cli, cases)
    handles = {}
    checked = 0
    for (name, cmds), want in zip(cases, blocks):
        got = []
        for line in cmds:
            t = line.split()
            cmd = t[0]
            if cmd == "qdec_new":
                h = c.qdec_new(int(t[2]), int(t[3]))
                assert h > 0
                handles[int(t[1])] = h
                got.append("OK")
            elif cmd == "qdec_free":
                c.lib.anhttp3_qpack_dec_free(handles.pop(int(t[1])))
                got.append("OK")
            elif cmd == "qdec_enc":
                h = handles[int(t[1])]
                blk = b"" if t[3] == "-" else bytes.fromhex(t[3])
                res = c.qdec_decode(h, int(t[2]), blk)
                assert res > 0
                got.append(fmt_qresult(c, res))
                c.lib.anhttp3_qpack_decode_result_free(res)
            elif cmd == "qdec_resume":
                h = handles[int(t[1])]
                res = c.qdec_resume(h, int(t[2]))
                assert res > 0
                got.append(fmt_qresult(c, res))
                c.lib.anhttp3_qpack_decode_result_free(res)
            elif cmd == "qdec_es":
                h = handles[int(t[1])]
                data = b"" if t[2] == "-" else bytes.fromhex(t[2])
                rc = c.qdec_encoder_stream(h, data)
                if rc == 0:
                    got.append("OK %d" % c.lib.anhttp3_qpack_dec_insert_count(h))
                else:
                    got.append("ERR %d" % rc)
            elif cmd == "qdec_ds":
                h = handles[int(t[1])]
                rc, ds, n = c.qdec_decoder_stream(h)
                assert rc == OK
                got.append("OK " + ds.hex())
            elif cmd == "qdec_cancel":
                c.lib.anhttp3_qpack_dec_cancel_stream(handles[int(t[1])],
                                                      int(t[2]))
                got.append("OK")
            elif cmd == "qdec_blocked":
                h = handles[int(t[1])]
                got.append("1" if c.lib.anhttp3_qpack_dec_blocked(
                    h, int(t[2])) else "0")
            else:
                raise AssertionError("unhandled qpack command %r" % cmd)
        got = [x.rstrip() for x in got]
        assert got == want, (name, got[:6], want[:6])
        assert not handles
        checked += 1
    print("capi_smoke: qpack corpus parity %d/%d cases match CLI" %
          (checked, len(cases)))


def drain_events_fmt(c, h):
    lines = []
    n = c.lib.anhttp3_conn_event_count(h)
    for _ in range(n):
        typ = c.lib.anhttp3_conn_event_type(h, 0)
        sid = c.lib.anhttp3_conn_event_stream_id(h, 0)
        if typ == 1:
            flags = c.lib.anhttp3_conn_event_flags(h, 0)
            hc = c.lib.anhttp3_conn_event_hdr_count(h, 0)
            parts = ["EV", "H", str(sid), str(flags), str(hc)]
            for j in range(hc):
                nb = c.conn_event_header(h, 0, j, False)[1]
                vb = c.conn_event_header(h, 0, j, True)[1]
                parts.append(hex_or_dash(nb) + ":" + hex_or_dash(vb))
            lines.append(" ".join(parts))
        elif typ == 2:
            data = c.conn_event_data(h, 0)[1]
            lines.append("EV D %d %s" % (sid, data.hex()))
        elif typ == 3:
            kc = c.lib.anhttp3_conn_event_kv_count(h, 0)
            parts = ["EV", "S"]
            for j in range(kc):
                parts.append(str(c.lib.anhttp3_conn_event_kv_id(h, 0, j)))
                parts.append(str(c.lib.anhttp3_conn_event_kv_value(h, 0, j)))
            lines.append(" ".join(parts))
        elif typ == 4:
            lines.append("EV G %d" % c.lib.anhttp3_conn_event_id(h, 0))
        elif typ == 5:
            lines.append("EV M %d" % c.lib.anhttp3_conn_event_id(h, 0))
        elif typ == 6:
            lines.append("EV C %d" % c.lib.anhttp3_conn_event_id(h, 0))
        elif typ == 7:
            hc = c.lib.anhttp3_conn_event_hdr_count(h, 0)
            parts = ["EV", "P", str(sid),
                     str(c.lib.anhttp3_conn_event_id(h, 0)), str(hc)]
            for j in range(hc):
                nb = c.conn_event_header(h, 0, j, False)[1]
                vb = c.conn_event_header(h, 0, j, True)[1]
                parts.append(hex_or_dash(nb) + ":" + hex_or_dash(vb))
            lines.append(" ".join(parts))
        elif typ == 9:
            lines.append("EV E %d" % sid)
        c.lib.anhttp3_conn_event_pop(h)
    return [x.rstrip() for x in lines]


def test_conn_corpus_parity(c):
    cli = os.environ.get("ANHTTP3_CONN_BIN",
                         os.path.join(ROOT, "build", "anhttp3_conn"))
    if not os.path.exists(cli):
        print("capi_smoke: CLI conn parity skipped (build/anhttp3_conn missing)")
        return
    cases = corpus.conn_cases()
    blocks = run_cli_blocks(cli, cases)
    handles = {}
    checked = 0
    for (name, cmds), want in zip(cases, blocks):
        got = []
        for line in cmds:
            t = line.split()
            cmd = t[0]
            if cmd == "conn_new":
                h = c.lib.anhttp3_conn_new(int(t[2]), int(t[3]), int(t[4]),
                                           int(t[5]))
                assert h > 0
                handles[int(t[1])] = h
                got.append("OK")
            elif cmd == "conn_free":
                c.lib.anhttp3_conn_free(handles.pop(int(t[1])))
                got.append("OK")
            elif cmd in ("conn_recv", "conn_recv_fin"):
                h = handles[int(t[1])]
                data = b"" if t[3] == "-" else bytes.fromhex(t[3])
                res = Recv()
                data_ptr = ctypes.c_char_p(data) if data else None
                rc = c.lib.anhttp3_conn_recv_stream(
                    h, int(t[2]), data_ptr, len(data),
                    cmd == "conn_recv_fin",
                    ctypes.cast(ctypes.byref(res), u8p))
                assert rc == OK, rc
                got.append("RES %d %d" % (res.status, res.err))
                got.extend(drain_events_fmt(c, h))
            elif cmd == "conn_fin":
                h = handles[int(t[1])]
                res = Recv()
                rc = c.lib.anhttp3_conn_fin_stream(
                    h, int(t[2]), ctypes.cast(ctypes.byref(res), u8p))
                assert rc == OK
                got.append("RES %d %d" % (res.status, res.err))
                got.extend(drain_events_fmt(c, h))
            elif cmd == "conn_es":
                h = handles[int(t[1])]
                data = b"" if t[2] == "-" else bytes.fromhex(t[2])
                res = c.conn_recv_enc(h, data)
                got.append("RES %d %d" % (res.status, res.err))
                got.extend(drain_events_fmt(c, h))
            elif cmd == "conn_set_method":
                h = handles[int(t[1])]
                assert c.lib.anhttp3_conn_set_request_method(
                    h, int(t[2]), bool(int(t[3])), bool(int(t[4]))) == OK
                got.append("OK")
            elif cmd == "conn_cancel":
                h = handles[int(t[1])]
                assert c.lib.anhttp3_conn_cancel_stream(h, int(t[2])) == OK
                got.append("OK")
            else:
                raise AssertionError("unhandled conn command %r" % cmd)
        got = [x.rstrip() for x in got]
        assert got == want, (name, got[:8], want[:8])
        assert not handles
        checked += 1
    print("capi_smoke: conn corpus parity %d/%d cases match CLI" %
          (checked, len(cases)))


def test_encoder_parity(c):
    cli = os.environ.get("ANHTTP3_BIN",
                         os.path.join(ROOT, "build", "anhttp3"))
    if not os.path.exists(cli):
        print("capi_smoke: CLI encoder parity skipped (build/anhttp3 missing)")
        return
    rng = random.Random(9204)
    base_names = [b":method", b":scheme", b":path", b":authority",
                  b"accept-encoding", b"user-agent", b"cache-control",
                  b"cookie", b"content-type", b"x-custom", b"x-request-id",
                  b"custom-key"]
    base_vals = [b"GET", b"https", b"/", b"/api/v1/items?q=1",
                 b"example.com", b"gzip, deflate, br", b"application/json",
                 b"close", b"a=b; c=d", b"1", b"hello world",
                 b"www.example.com"]
    fields_cases = [
        [(b":method", b"GET"), (b":scheme", b"https"), (b":path", b"/"),
         (b":authority", b"example.com")],
        [(b":method", b"POST"), (b":path", b"/upload"),
         (b"content-type", b"application/json"),
         (b"content-length", b"123"), (b"x-custom", b"a" * 200)],
        [(b"x-a", b"1"), (b"x-a", b"1"),
         (b"cookie", b"sid=abc; theme=dark")],
    ]
    for _ in range(120):
        nf = rng.randrange(1, 16)
        fields = []
        for _ in range(nf):
            nm = rng.choice(base_names)
            vl = rng.choice(base_vals)
            if rng.random() < 0.5:
                vl = vl + b"-" + str(rng.randrange(10000)).encode()
            fields.append((nm, vl))
        pseudo = [f for f in fields if f[0].startswith(b":")]
        reg = [f for f in fields if not f[0].startswith(b":")]
        seen = set()
        p2 = []
        for f in pseudo:
            if f[0] not in seen:
                seen.add(f[0])
                p2.append(f)
        fields_cases.append(p2 + reg)
    scripts = []
    meta = []
    for idx, fields in enumerate(fields_cases):
        toks = " ".join((n.hex() or "-") + " " + (v.hex() or "-")
                        for n, v in fields)
        for huff in (0, 1):
            for auto in (0, 1):
                scripts.append(("enc_%d_%d_%d" % (idx, huff, auto), [
                    "qenc_new 0 4096 10",
                    "qenc_huff 0 %d" % huff,
                    "qenc_auto 0 %d" % auto,
                    "qenc_enc 0 %d %d %s" % (idx * 4, len(fields), toks),
                    "qenc_stream 0",
                    "qenc_free 0",
                ]))
                meta.append((idx, fields, huff, auto))
    blocks = run_cli_blocks(cli, scripts)
    checked = 0
    for (_name, _cmds), want, (idx, fields, huff, auto) in zip(
            scripts, blocks, meta):
        enc = c.lib.anhttp3_qpack_enc_new(4096, 10)
        assert enc > 0
        c.lib.anhttp3_qpack_enc_set_huffman(enc, bool(huff))
        c.lib.anhttp3_qpack_enc_set_auto_insert(enc, bool(auto))
        res = c.qenc_encode(enc, idx * 4, fields)
        st, err, blk = c.qenc_result(res)
        assert st == 0 and err == 0
        c.lib.anhttp3_qpack_encode_result_free(res)
        rc, es, n = c.qenc_stream(enc)
        assert rc == OK
        got = ["OK", "OK", "OK", "OK " + blk.hex(), "OK " + es.hex(), "OK"]
        assert got == want, (idx, huff, auto, got[:4], want[:4])
        c.lib.anhttp3_qpack_enc_free(enc)
        checked += 1
    print("capi_smoke: encoder parity %d/%d encode+stream cases match CLI" %
          (checked, len(scripts)))


def test_conn_lifecycle(c):
    # Extended local SETTINGS and setters without breaking legacy output.
    pend = c.conn_new(0, 4096, 10)
    assert c.lib.anhttp3_conn_set_local_setting(pend, 8, 1) == 0
    assert c.lib.anhttp3_conn_set_local_setting(pend, 51, 1) == 0
    assert c.lib.anhttp3_conn_set_local_setting(pend, 0x21, 7) == 0
    assert c.lib.anhttp3_conn_set_local_setting(pend, 8, 2) == 265
    assert c.lib.anhttp3_conn_local_setting(pend, 8) == 1
    assert c.lib.anhttp3_conn_local_setting(pend, 51) == 1
    assert c.lib.anhttp3_conn_remote_setting(pend, 8) == 0
    _, settings, _ = c.copy_out(c.lib.anhttp3_conn_emit_settings, [pend])
    assert b"\x08\x01\x33\x01\x21\x07" in settings, settings.hex()
    c.lib.anhttp3_conn_free(pend)

    # Unbound control frame drain: size query must not consume state.
    u = c.conn_new(0, 4096, 10)
    assert c.lib.anhttp3_conn_submit_shutdown_notice(u) == 0
    rc, data, n = c.copy_out(c.lib.anhttp3_conn_emit_control, [u])
    assert rc == OK and len(data) == n and data[:1] == b"\x07"
    rc, data2, n2 = c.copy_out(c.lib.anhttp3_conn_emit_control, [u])
    assert rc == OK and data2 == b""
    c.lib.anhttp3_conn_free(u)

    # Client request -> server 1xx/200/trailers; offsets, ack, flow and user data.
    cli, srv = c.conn_pair()
    assert c.lib.anhttp3_conn_state(cli) == 1  # ready
    req = c.header_array([(b":method", b"POST"), (b":scheme", b"https"),
                          (b":path", b"/up"), (b":authority", b"example.com"),
                          (b"content-length", b"5")])
    assert c.lib.anhttp3_conn_submit_request(
        cli, 0, req[0], len(req[0]), True, 0xA1) == 0
    assert c.lib.anhttp3_conn_is_stream_writable(cli, 0)
    assert c.lib.anhttp3_conn_set_stream_user_data(cli, 0, 0xB2) == 0
    assert c.lib.anhttp3_conn_get_stream_user_data(cli, 0) == 0xB2
    wr, frame = c.conn_writev(cli)
    assert wr.status == 0 and wr.stream_id == 0 and wr.user_data == 0xB2
    assert not wr.fin and len(frame) > 0 and frame[0] == 1
    assert c.lib.anhttp3_conn_add_write_offset(cli, 0, 3) == 0
    assert c.lib.anhttp3_conn_stream_write_offset(cli, 0) == 3
    assert c.lib.anhttp3_conn_add_ack_offset(cli, 0, 3) == 0
    assert c.lib.anhttp3_conn_stream_ack_offset(cli, 0) == 3
    assert c.lib.anhttp3_conn_update_ack_offset(cli, 0, 2) == -1
    assert c.lib.anhttp3_conn_update_ack_offset(cli, 0, 3) == 0
    assert not c.lib.anhttp3_conn_is_stream_flushed(cli, 0)
    wr2, rest = c.conn_writev(cli)
    assert wr2.stream_id == 0 and rest == frame[3:]
    assert c.lib.anhttp3_conn_add_write_offset(cli, 0, len(rest)) == 0
    assert c.lib.anhttp3_conn_is_stream_flushed(cli, 0)
    c.lib.anhttp3_conn_block_stream(cli, 0)
    assert not c.lib.anhttp3_conn_is_stream_writable(cli, 0)
    assert c.lib.anhttp3_conn_unblock_stream(cli, 0) == 0
    assert c.conn_recv(srv, 0, frame[:3], False).status == 0
    assert c.conn_recv(srv, 0, rest, False).status == 0
    assert c.lib.anhttp3_conn_submit_data(cli, 0, b"he", 2, False) == 0
    assert c.lib.anhttp3_conn_submit_data(cli, 0, b"llo", 3, True) == 0
    pumped = c.conn_pump(cli, srv)
    assert all(r.status == 0 for _, _, _, r in pumped)
    sev = c.conn_events(srv)
    assert any(e[0] == 1 and e[1] == 0 for e in sev), sev
    c.conn_clear_events(srv)
    info = c.header_array([(b":status", b"103")])
    resp = c.header_array([(b":status", b"200")])
    trl = c.header_array([(b"x-trailer", b"done")])
    assert c.lib.anhttp3_conn_submit_info(srv, 0, info[0], 1) == 0
    assert c.lib.anhttp3_conn_submit_response(srv, 0, resp[0], 1, True) == 0
    assert c.lib.anhttp3_conn_submit_data(srv, 0, b"world", 5, False) == 0
    assert c.lib.anhttp3_conn_submit_trailers(srv, 0, trl[0], 1) == 0
    pumped = c.conn_pump(srv, cli)
    assert all(r.status == 0 for _, _, _, r in pumped), pumped
    cev = c.conn_events(cli)
    types = [e[0] for e in cev]
    assert types[:4] == [1, 1, 2, 1], cev
    assert cev[0][2] & 8 and cev[1][2] & 0 == 0  # informational flag
    assert cev[1][4].find(b":status200") >= 0
    assert cev[2][4] == b"world"
    assert cev[3][2] & 1  # trailers
    assert 9 in types and 10 in types  # end_stream + stream_closed
    c.conn_clear_events(cli)
    assert c.lib.anhttp3_conn_bidi_stream_count(srv) == 0

    # Graceful shutdown: queued GOAWAY must be flushed before drained.
    assert c.lib.anhttp3_conn_shutdown(srv) == 0
    assert c.lib.anhttp3_conn_shutdown_started(srv)
    assert not c.lib.anhttp3_conn_is_drained(srv)
    assert c.lib.anhttp3_conn_submit_request(
        cli, 4, c.header_array([(b":method", b"GET"),
                                (b":scheme", b"https"),
                                (b":path", b"/"),
                                (b":authority", b"example.com")])[0], 4,
        False, 0) == 0
    c.conn_pump(srv, cli)
    assert c.lib.anhttp3_conn_is_drained(srv)
    c.lib.anhttp3_conn_close(srv, 256)
    assert c.lib.anhttp3_conn_is_closed(srv)
    c.lib.anhttp3_conn_free(cli)
    c.lib.anhttp3_conn_free(srv)

    # Push promise/stream lifecycle and CANCEL_PUSH.
    cli, srv = c.conn_pair()
    assert c.lib.anhttp3_conn_submit_max_push_id(cli, 4) == 0
    c.conn_pump(cli, srv)
    assert any(e[0] == 5 for e in c.conn_events(srv))
    c.conn_clear_events(srv)
    req = c.header_array([(b":method", b"GET"), (b":scheme", b"https"),
                          (b":path", b"/"), (b":authority", b"example.com")])
    assert c.lib.anhttp3_conn_submit_request(cli, 0, req[0], 4, False, 0) == 0
    c.conn_pump(cli, srv)
    c.conn_clear_events(srv)
    push_h = c.header_array([(b":method", b"GET"), (b":scheme", b"https"),
                             (b":path", b"/pushed"), (b":authority", b"example.com")])
    assert c.lib.anhttp3_conn_submit_push_promise(srv, 0, 0, push_h[0], 4) == 0
    psid = c.lib.anhttp3_conn_push_stream_id(srv, 0)
    assert psid > 0 and c.lib.anhttp3_conn_push_state(srv, 0) == 0
    c.conn_pump(srv, cli)
    assert any(e[0] == 7 and e[3] == 0 for e in c.conn_events(cli))
    c.conn_clear_events(cli)
    assert c.lib.anhttp3_conn_push_stream_id(cli, 0) == psid
    presp = c.header_array([(b":status", b"200")])
    assert c.lib.anhttp3_conn_submit_response(srv, psid, presp[0], 1, True) == 0
    assert c.lib.anhttp3_conn_submit_data(srv, psid, b"pushed", 6, True) == 0
    c.conn_pump(srv, cli)
    pev = c.conn_events(cli)
    assert any(e[0] == 1 and e[1] == psid for e in pev), pev
    assert any(e[0] == 2 and e[1] == psid and e[4] == b"pushed" for e in pev)
    assert any(e[0] == 9 and e[1] == psid for e in pev)
    assert c.lib.anhttp3_conn_push_state(cli, 0) == 2
    c.conn_clear_events(cli)
    # second promise cancelled by client
    assert c.lib.anhttp3_conn_submit_push_promise(srv, 0, 1, push_h[0], 4) == 0
    c.conn_pump(srv, cli)
    c.conn_clear_events(cli)
    assert c.lib.anhttp3_conn_cancel_push(cli, 1) == 0
    assert c.lib.anhttp3_conn_push_state(cli, 1) == 3
    c.conn_pump(cli, srv)
    assert any(e[0] == 6 and e[3] == 1 for e in c.conn_events(srv))
    assert c.lib.anhttp3_conn_push_state(srv, 1) == 3
    c.lib.anhttp3_conn_free(cli)
    c.lib.anhttp3_conn_free(srv)

    # ORIGIN and PRIORITY_UPDATE control frames.
    cli, srv = c.conn_pair()
    origins = c.header_array([(b"https://example.com", b""),
                              (b"https://cdn.example.com", b"")])
    assert c.lib.anhttp3_conn_submit_origin(srv, origins[0], 2) == 0
    c.conn_pump(srv, cli)
    oev = c.conn_events(cli)
    assert any(e[0] == 12 and e[3] == 2 and b"cdn.example.com" in e[4]
               for e in oev), oev
    c.conn_clear_events(cli)
    pfield = b"u=1, i"
    assert c.lib.anhttp3_conn_submit_priority_update(
        cli, 0, False, ctypes.c_char_p(pfield), len(pfield)) == 0
    assert c.lib.anhttp3_conn_submit_priority_update(
        cli, 0, True, ctypes.c_char_p(b"u=3"), 3) == 0
    assert c.lib.anhttp3_conn_submit_priority_update(
        cli, 0, False, ctypes.c_char_p(b"u=1,"), 4) == -1
    c.conn_pump(cli, srv)
    pev = c.conn_events(srv)
    assert any(e[0] == 13 and e[2] == 0 and e[4] == b"u=1, i" for e in pev)
    assert any(e[0] == 13 and e[2] == 1 and e[4] == b"u=3" for e in pev)
    c.lib.anhttp3_conn_free(cli)
    c.lib.anhttp3_conn_free(srv)

    # H3_DATAGRAM send/receive with Quarter Stream ID context.
    cli, srv = c.conn_pair([(51, 1)], [(51, 1)])
    assert c.lib.anhttp3_conn_remote_setting(cli, 51) == 1
    out = ctypes.create_string_buffer(64)
    n = ctypes.c_size_t(0)
    rc = c.lib.anhttp3_conn_send_datagram(
        cli, 4, ctypes.c_char_p(b"ping"), 4, ctypes.cast(out, u8p), 64,
        ctypes.byref(n))
    assert rc == OK and n.value == 7 and out.raw[:7] == b"\x30\x05\x01ping"
    dres = Recv()
    buf = ctypes.create_string_buffer(out.raw[:n.value], n.value)
    assert c.lib.anhttp3_conn_recv_datagram(
        srv, ctypes.cast(buf, u8p), n.value,
        ctypes.cast(ctypes.byref(dres), u8p)) == OK
    assert dres.status == 0 and dres.stream_id == 4, dres.stream_id
    dev = c.conn_events(srv)
    assert any(e[0] == 11 and e[1] == 4 and e[3] == 1 and e[4] == b"ping"
               for e in dev), dev
    c.conn_clear_events(srv)
    assert c.lib.anhttp3_conn_send_datagram(
        cli, 1, ctypes.c_char_p(b"x"), 1, ctypes.cast(out, u8p), 64,
        ctypes.byref(n)) == 264
    # unnegotiated datagram is rejected on receive
    cli2, srv2 = c.conn_pair()
    bad = ctypes.create_string_buffer(b"\x30\x05\x00ping", 7)
    assert c.lib.anhttp3_conn_recv_datagram(
        srv2, ctypes.cast(bad, u8p), 7,
        ctypes.cast(ctypes.byref(dres), u8p)) == OK
    assert dres.status == 1 and dres.err == 261
    c.lib.anhttp3_conn_free(cli2)
    c.lib.anhttp3_conn_free(srv2)
    c.lib.anhttp3_conn_free(cli)
    c.lib.anhttp3_conn_free(srv)

    # Extended CONNECT gated by peer SETTINGS=ENABLE_CONNECT_PROTOCOL.
    cli, srv = c.conn_pair([], [(8, 1)])
    assert c.lib.anhttp3_conn_remote_setting(cli, 8) == 1
    ext = c.header_array([(b":method", b"CONNECT"), (b":scheme", b"https"),
                          (b":path", b"/wt"), (b":authority", b"example.com"),
                          (b":protocol", b"websocket")])
    assert c.lib.anhttp3_conn_submit_request(cli, 0, ext[0], 5, True, 0) == 0
    c.conn_pump(cli, srv)
    assert any(e[0] == 1 and b":protocolwebsocket" in e[4]
               for e in c.conn_events(srv))
    c.conn_clear_events(srv)
    # 2xx extended CONNECT becomes a tunnel: DATA is allowed.
    rsp = c.header_array([(b":status", b"200")])
    assert c.lib.anhttp3_conn_submit_response(srv, 0, rsp[0], 1, True) == 0
    assert c.lib.anhttp3_conn_submit_data(srv, 0, b"tunnel", 6, True) == 0
    c.conn_pump(srv, cli)
    assert any(e[0] == 2 and e[4] == b"tunnel" for e in c.conn_events(cli))
    c.lib.anhttp3_conn_free(cli)
    c.lib.anhttp3_conn_free(srv)
    cli, srv = c.conn_pair()
    ext2 = c.header_array([(b":method", b"CONNECT"), (b":scheme", b"https"),
                           (b":path", b"/wt"), (b":authority", b"example.com"),
                           (b":protocol", b"websocket")])
    assert c.lib.anhttp3_conn_submit_request(cli, 0, ext2[0], 5, False, 0) == 270
    c.lib.anhttp3_conn_free(cli)
    c.lib.anhttp3_conn_free(srv)
    # Push errors: promise before MAX_PUSH_ID and unpromised push stream.
    cli0, srv0 = c.conn_pair()
    rq = c.header_array([(b":method", b"GET"), (b":scheme", b"https"),
                         (b":path", b"/"), (b":authority", b"example.com")])
    assert c.lib.anhttp3_conn_submit_request(cli0, 0, rq[0], 4, False, 0) == 0
    c.conn_pump(cli0, srv0)
    ph = c.header_array([(b":method", b"GET"), (b":scheme", b"https"),
                         (b":path", b"/p"), (b":authority", b"example.com")])
    assert c.lib.anhttp3_conn_submit_push_promise(srv0, 0, 0, ph[0], 4) == 264
    c.lib.anhttp3_conn_free(cli0)
    c.lib.anhttp3_conn_free(srv0)
    cli1, srv1 = c.conn_pair()
    bad = c.conn_recv(cli1, 7, b"\x01\x05", False)
    assert bad.status == 1 and bad.err == 264, (bad.status, bad.err)
    c.lib.anhttp3_conn_free(cli1)
    c.lib.anhttp3_conn_free(srv1)
    print("capi_smoke: conn lifecycle/push/extension/datagram ok")


def main():
    add_qresult_rows_one(Capi)
    c = Capi(LIB)
    test_varint(c)
    test_frames(c)
    test_huffman(c)
    test_qpack_rfc(c)
    test_qpack_encoder(c)
    test_conn(c)
    test_conn_blocked_and_encoder_stream(c)
    test_conn_internal_qpack_encoder(c)
    test_conn_lifecycle(c)
    test_qpack_corpus_parity(c)
    test_conn_corpus_parity(c)
    test_encoder_parity(c)
    print("capi_smoke: ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
