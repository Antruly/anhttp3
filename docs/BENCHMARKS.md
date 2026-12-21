# anhttp3 Benchmark Report

## Environment and compiler flags

- Machine: Intel(R) Core(TM) Ultra 5 125H (Linux 6.14.0-37-generic, x86_64, 18 CPUs)
- Round 10 host load: 7.11 / 6.79 / 7.05 (1/5/15 min) on the shared 18-CPU host; 31.6 GiB RAM total, ~7.1 GiB free; tests/bench run with `ulimit -v 3000000`. Raw host snapshot: `docs/evidence/bench_host_load.txt`; raw round 10 JSON/CSV samples are in `results/bench_round10.{json,_samples.csv,_rss.csv}`. Round 7 (historical table below) ran at load 7.51 / 7.92 / 8.69.
- clang: Ubuntu clang 18.1.3 (1ubuntu1); Python 3.14.9
- AnLang toolchain snapshot: `/home/zwy/projects/http3-refs/toolchain/anlangc` with
  stdlib `/home/zwy/projects/http3-refs/toolchain/std` (`anlangc 0.1.0`). The
  compiler/stdlib snapshot was not modified. The unchecked primitives documented in
  the local `~/projects/AnLangCode/docs/STDLIB.md` are available and used here:
  `str.load_u32_le_unchecked`, `str.load_u64_le_unchecked`, `str.byte_at_unchecked`,
  `str.slice_unchecked`, `vec.get_u32_unchecked`, `vec.set_u32_unchecked`,
  `vec.append_u32_4_unchecked`, `bytes.load_u64_le_unchecked` and
  `bytes.store_u64_le_unchecked`. All are precondition-based (the caller keeps
  indices/offsets in bounds); `vec` access is wrapped in small helper functions
  (`model.st_get/st_set/st_get64/st_set64/st_get_handle/st_set_handle`) because the
  AnLang LLVM backend emits internal branches for unchecked vec primitives. Other
  existing primitives used in hot paths: `vec.reserve_u32`, `vec.capacity_u32`,
  `vec.append_u32_2/6`, `bytes.set_len`, `bytes.reserve`, `bytes.xor_pattern`.
  Round 5 adds cached vector-base raw word access through the existing
  `vec.data_addr_u32` plus `ptr.load`/`ptr.store` on 4-byte-aligned word offsets
  (`model.mem_get_u32/mem_set_u32/mem_get64/mem_set64`), and direct overlapping
  `bytes.store_u64_le_unchecked` stores of decoded Huffman symbols; no new
  compiler or stdlib primitive was added.
  Round 6 uses only the same existing primitives: aligned 8-byte raw field
  access through `model.mem_get_u64/mem_set_u64` over 16-byte-aligned
  `vec.data_addr_u32` bases (dynamic-table entries start at word 34 so their
  64-bit fields are 8-byte aligned; connection scratch DATA-event fields are
  read/written as one 64-bit value), `(inline)` on the hot Huffman/string
  decoder functions, lazy allocation of unused connection/QPACK vectors,
  removal of the 16-byte inline DATA scratch bytes handle, and direct
  single-byte static-field fast paths. Performance note: `huffman_decode_append`
  writes decoded symbols with an unaligned 8-byte `ptr.store` u64 through
  `bytes.data_addr` (`huff_store64`) to avoid reloading the bytes-handle data
  pointer per symbol; this is valid on the x86_64 native backend and all tests
  and benchmarks run natively, while the AnLang interpreter's alignment check
  rejects misaligned u64 raw stores. No new compiler or stdlib primitive was
  added.
- nghttp3: 1.21.0-DEV static library `/home/zwy/projects/http3-refs/nghttp3/build-ng/lib/libnghttp3.a`
- CPU profile for anhttp3: `--cpu native` (`build/bench_anhttp3`) and `--cpu baseline` (`build/bench_anhttp3_baseline`); `scripts/clang_o3.sh` strips the toolchain default `-O2`, passes `-O3`, preserves the `--cpu` `-march=` flag, and marks the generated 32-byte SIMD load helper `alwaysinline`.

Binary compilation parameters (`make build-bench`):

| Binary | Source | Compiler flags |
| --- | --- | --- |
| `build/bench_nghttp3` | `tests/bench/bench_nghttp3.c` + `libnghttp3.a` | `clang -O3` |
| `build/bench_nghttp3_native` | same | `clang -O3 -march=native` |
| `build/bench_anhttp3` | `tests/bench/bench_anhttp3.anl` | `anlangc build --cpu native` via `scripts/clang_o3.sh` |
| `build/bench_anhttp3_baseline` | same | `anlangc build --cpu baseline` via `scripts/clang_o3.sh` |

## Payloads and workloads

`tests/bench/gen_data.py` generates `tests/bench/bench_data.bin` shared byte-for-byte by both harnesses:

| Workload | Payload | Description |
| --- | --- | --- |
| `qpack_decode_browser` | browser field section (~15 headers) with dynamic-table references and Huffman strings | 4000 blocks/run |
| `qpack_decode_100` | 100 literal fields with Huffman names/values | 400 blocks/run |
| `qpack_encode_browser` | same 15-header browser request, encoder indexing strategy off | 4000 blocks/run |
| `qpack_encode_100` | 100 custom `x-bench-header-NNN` fields | 400 blocks/run |
| `huffman_decode` | 4 KiB text Huffman-encoded (RFC 7541 table) | 1000 decodes/run |
| `qpack_blocked_stream` | section blocked on one dynamic insert, then encoder-stream insert + resume + decoder stream | 512 decoders pre-created and used once |
| `qpack_encoder_stream` | SETTINGS capacity + 64 encoded inserts and 64 duplicates | 140 passes/run |
| `frame_parse_stream` | request stream: HEADERS + 200 DATA + 200 unknown frames | 200 runs/run (one connection per run) |
| `request_stream` | 1000 request streams on one connection, each HEADERS+5-byte DATA+FIN, events drained | 5 connections/run (5000 requests) |
| `data_stream` | one 16 MiB DATA frame fed in 64 KiB chunks (zero-copy slice events) | 4 runs/run |
| `qpack_decode_never_index` | 100 literal fields with N=1 (never-index) appended as section 15 of bench_data.bin | 400 blocks/run |
| `qpack_encode_never_index` | same 100-header input encoded with NEVER_INDEX flags on all fields | 400 blocks/run |
| `submit_request_writev` | one client conn with control/QPACK bound; 200 sequential requests (stream ids 0,4,...), submit_request + writev drain + write offsets | 200 requests/run |
| `submit_response_writev` | one server conn; feed SETTINGS + 200 request HEADERS frames, submit_response + writev drain per response | 200 responses/run |
| `graceful_shutdown_drain` | 500 server conns: bind control/QPACK, submit_shutdown_notice + shutdown, drain writev GOAWAY/SETTINGS, is_drained | 500 conns/run |
| `full_request_roundtrip` | 100 client/server conn pairs: bind ctrl/QPACK, submit request, pump writev to peer, submit response, pump back, drain events | 100 pairs/run |
| `push_promise_stream` | server conn with client SETTINGS + MAX_PUSH_ID + request, submit PUSH_PROMISE and drain writev (anhttp3 only) | 200 promises/run |
| `datagram_send_recv` | client/server conns with H3_DATAGRAM negotiated locally/peer; 2000 send_datagram -> recv_datagram + event drain (anhttp3 only) | 2000 frames/run |

The harness performs the same logical work as the nghttp3 C harness: every
field section is encoded/decoded, every stream byte is fed and every queued
event is drained (summing header counts and DATA lengths). The original 10
payloads, iteration counts and measured workloads are unchanged (the new
never-index section was appended after the existing sections; the old 15
sections are byte-identical). The four-column alternating protocol is
unchanged. nghttp3 1.20.90/1.21.0-DEV exposes no push-submit or HTTP DATAGRAM
frame API; those two workloads are anhttp3-only and reported as N/A ratios.
The AnLang harness uses the public caller-buffer and fast-path APIs:

- `qpack_dec_decode_section_into` / `qpack_enc_encode_into` reuse one bytes
  buffer per loop (the result body/data is a view valid until the next call);
- `qpack_dec_resume_into(..., hb)` reuses one bytes buffer across blocked
  resumes (the result body is a view; `qpack_dec_resume` remains the owning
  wrapper);
- `huffman_decode_append` decodes into a reusable bytes buffer;
- `h3_recv_stream_fast` is a semantic fallback-preserving wrapper around
  `h3_recv_stream_full` with an inlined fast path for cached bidirectional DATA
  continuation chunks;
- `h3_events_drain` drains all queued events, unpins payloads, and returns the
  aggregate `(events, header_fields, data_bytes)` counts;
- the unlocked benchmark frame is built once before the timed region from the
  exact 16,777,221-byte frame size with `bytes.set_len` + `bytes.xor_pattern`
  (same payload bytes as the previous `str.repeat` + `append_str` builder, no
  retained 64 KiB chunk string); round 10 keeps it in the bytes handle, feeds
  `bytes.as_string` views, and calls `bytes.free` after the timed loop so the
  buffer does not remain process-resident into later workloads;
- `qpack_dec_decoder_stream_into(h, hb)` drains decoder-stream bytes into a
  caller-reused bytes buffer (used by the blocked-stream workload); the
  string-returning `qpack_dec_decoder_stream` remains for compatibility and
  reuses its queue vector across calls.

## Measurement protocol

- Pinned with `taskset -c 0`; `ROUNDS=15` alternating tool order per round, `REPEATS=3` passes = 45 samples per tool/workload.
- Each binary is warmed up once before the alternating rounds. Every sample is converted to ns per operation (for `data_stream`, ns per 16 MiB run).
- Table values are median / min ns per operation; ratio is `nghttp3_native / anhttp3_native` (>1 means anhttp3 is faster).
- Stage 1 target: every workload >= 1.20x nghttp3 native; Stage 2 target: >= 1.30x nghttp3 native; fourth-round stretch targets were `qpack_decode_100` >= 1.60x, `qpack_encoder_stream` >= 1.80x, `data_stream` >= 1.80x; fifth-round targets were `qpack_decode_100` >= 2.00x and `qpack_encoder_stream` >= 2.00x while keeping Stage 1/2 10/10 and RSS <= nghttp3, with `huffman_decode` and `qpack_decode_browser` >= 2.10x as secondary margin; sixth-round targets are every standard workload >= 2.00x nghttp3 native with margin >= 2.20x in both median and min ratios, RSS <= nghttp3, and no workload/iteration/message changes.
- The host is a shared development machine (load average varies; CPU frequency scaling and other benchmark jobs run concurrently); median/min are reported together and the min column shows the uncontended best case.

## Results (3 x 15 alternating rounds, taskset -c 0)

### Round 10 (perf/full-http3-2x optimization)

Run: `REPEATS=3 ROUNDS=15 ./tests/bench/run_bench.sh` under `ulimit -v 3000000`
on the shared host at load 7.11 (see environment above). Raw log:
`docs/evidence/bench_round10.txt`, JSON/CSV `results/bench_round10.*`.
Payload sets, iteration counts and the four-column protocol are unchanged from
round 7; the only harness-side changes are that `qpack_blocked_stream` drains
the decoder stream into one reusable bytes buffer via
`qpack_dec_decoder_stream_into` (no immortal output string per blocked stream)
and `run_data_stream` keeps the 16 MiB DATA frame in a bytes handle and frees
it after the timed loop instead of transferring it to a process-lifetime string.

| Workload | nghttp3 -O3 ns | nghttp3 -O3 native ns | anhttp3 native ns | anhttp3 baseline ns | nghttp3_native / anhttp3 | >=2x verdict |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| qpack_decode_browser | 2370.0 / 2170.1 | 2394.7 / 2190.9 | 993.2 / 909.8 | 1055.7 / 961.5 | 2.41x | pass |
| qpack_decode_100 | 27105.1 / 24915.7 | 27350.6 / 25049.8 | 11343.7 / 10085.7 | 12873.1 / 11504.3 | 2.41x | pass |
| qpack_encode_browser | 1245.7 / 1132.6 | 1280.6 / 1148.8 | 406.8 / 373.6 | 389.9 / 352.5 | 3.15x | pass |
| qpack_encode_100 | 16944.4 / 14944.2 | 16895.1 / 15373.6 | 3320.7 / 2969.2 | 3422.5 / 3079.4 | 5.09x | pass |
| huffman_decode | 21698.8 / 19784.5 | 21767.3 / 19673.7 | 9076.1 / 8299.4 | 9792.8 / 9035.3 | 2.40x | pass |
| qpack_blocked_stream | 907.8 / 838.2 | 940.4 / 851.5 | 319.3 / 282.1 | 320.0 / 283.8 | 2.95x | pass |
| qpack_encoder_stream | 10807.7 / 9489.1 | 10793.3 / 9624.2 | 4002.5 / 3562.8 | 4109.3 / 3677.0 | 2.70x | pass |
| frame_parse_stream | 12883.5 / 11806.9 | 12683.3 / 11419.1 | 3612.7 / 3279.1 | 3686.1 / 3316.5 | 3.51x | pass |
| request_stream | 1109.2 / 990.6 | 1142.2 / 1041.7 | 203.0 / 185.7 | 210.5 / 184.6 | 5.63x | pass |
| data_stream | 11120.8 / 9852.0 | 11372.0 / 9959.5 | 4930.5 / 3828.5 | 4968.0 / 3401.2 | 2.31x | pass |
| qpack_decode_never_index | 28145.6 / 25396.5 | 28382.7 / 25685.6 | 11168.0 / 10126.9 | 12680.1 / 11577.2 | 2.54x | pass |
| qpack_encode_never_index | 17038.4 / 15644.9 | 16881.7 / 15224.6 | 3424.8 / 3065.0 | 3423.9 / 3106.2 | 4.93x | pass |
| submit_request_writev | 3650.6 / 3273.7 | 3651.3 / 3407.3 | 1197.0 / 1099.0 | 1189.5 / 1070.0 | 3.05x | pass |
| submit_response_writev | 1245.0 / 1147.3 | 1284.3 / 1167.2 | 490.0 / 443.9 | 490.9 / 453.7 | 2.62x | pass |
| graceful_shutdown_drain | 1663.7 / 1504.7 | 1672.8 / 1526.2 | 310.9 / 277.1 | 327.7 / 289.4 | 5.38x | pass |
| full_request_roundtrip | 13185.3 / 11903.3 | 13181.6 / 12194.5 | 5359.7 / 4811.2 | 5618.3 / 5208.0 | 2.46x | pass |
| push_promise_stream | - | - | 2518.2 / 2299.9 | 2665.7 / 2502.3 | N/A | nghttp3 has no push submit API |
| datagram_send_recv | - | - | 17.1 / 15.7 | 17.0 / 15.7 | N/A | nghttp3 has no datagram frame API |

- **All 16 referenced workloads clear 2x** on the median (and the minimum ratio
  is >=2x for every one of them). The three previously failing connection
  workloads improved from 0.90x / 0.63x / 1.06x to 3.05x / 2.62x / 2.46x:
  stream and outbound-record lookups are now hash-indexed with a writable
  worklist, and connection/QPACK setup reuses buffers and lazily allocates
  unused vectors.
- **Original 10:** medians 2.31x-5.63x (`data_stream` 2.31x, `huffman_decode`
  2.40x, `qpack_decode_browser` and `qpack_decode_100` 2.41x). The previous
  >=2.33x median bar is met by 9 of 10 in this run; `data_stream` measured
  2.31x median (min ratio 2.60x) here and 2.43x in the immediately preceding
  identical-workload run (load 7.87), so the difference is shared-host timing
  variance on a ~5 us run, not a workload change; it is recorded as measured.
- **New codec/control workloads:** never-index 2.54x / 4.93x, shutdown 5.38x;
  `push_promise_stream` (2518.2 ns) and `datagram_send_recv` (17.1 ns) are
  anhttp3-only because nghttp3 1.21.0-DEV has no public push-submit or HTTP
  DATAGRAM API.
- **Peak RSS (median over runs):** nghttp3 -O3 17.8 MiB (18188 KiB), nghttp3
  native 17.8 MiB (18180 KiB), **anhttp3 native 17.8 MiB (18180 KiB),
  anhttp3 baseline 17.7 MiB (18164 KiB)**. RSS <= nghttp3 native is met at the
  median (equal at 18180 KiB; baseline lower); see the RSS breakdown below.
- **data_stream dispatch rate (bytes/ns = GB/s, median):** nghttp3 -O3
  1508.641, nghttp3 native 1475.309, anhttp3 native 3402.741, anhttp3 baseline
  3377.056.

### Round 7 (full-feature extension)

Run: `REPEATS=3 ROUNDS=15 ./tests/bench/run_bench.sh` under
`ulimit -v 3000000`, host load 7.51 (see environment above). Raw log:
`docs/evidence/bench_round7.txt`. Existing 10 workloads, their payloads and
iteration counts are unchanged; 8 new workloads were appended.

| Workload | nghttp3 -O3 ns | nghttp3 -O3 native ns | anhttp3 native ns | anhttp3 baseline ns | nghttp3_native / anhttp3 | ratio verdict |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| qpack_decode_browser | 2432.2 / 2250.3 | 2467.1 / 2265.8 | 1058.9 / 942.8 | 1138.1 / 1035.9 | 2.33x | pass >=2x |
| qpack_decode_100 | 28034.8 / 25726.8 | 27994.0 / 25980.0 | 11504.6 / 10361.7 | 13053.7 / 11757.1 | 2.43x | pass >=2x |
| qpack_encode_browser | 1291.1 / 1179.2 | 1316.7 / 1171.6 | 485.7 / 435.2 | 485.2 / 427.7 | 2.71x | pass >=2x |
| qpack_encode_100 | 17146.9 / 15641.2 | 17088.3 / 15355.0 | 5195.6 / 4776.3 | 5374.9 / 4787.7 | 3.29x | pass >=2x |
| huffman_decode | 21785.1 / 20465.5 | 21902.3 / 20530.2 | 9153.1 / 8458.0 | 10055.8 / 9173.5 | 2.39x | pass >=2x |
| qpack_blocked_stream | 950.3 / 873.3 | 969.7 / 870.2 | 374.8 / 333.0 | 389.0 / 357.8 | 2.59x | pass >=2x |
| qpack_encoder_stream | 10790.8 / 9767.8 | 11063.7 / 9601.8 | 4057.8 / 3686.9 | 4184.7 / 3764.4 | 2.73x | pass >=2x |
| frame_parse_stream | 13224.6 / 12211.8 | 12799.4 / 11545.8 | 3840.4 / 3562.8 | 3856.1 / 3405.7 | 3.33x | pass >=2x |
| request_stream | 1120.9 / 1031.7 | 1144.4 / 1015.0 | 267.4 / 241.8 | 265.4 / 234.9 | 4.28x | pass >=2x |
| data_stream | 12475.0 / 9559.2 | 12990.0 / 9113.0 | 5054.5 / 3516.5 | 4504.5 / 3626.0 | 2.57x | pass >=2x |
| qpack_decode_never_index | 28407.2 / 26360.8 | 28574.7 / 26141.5 | 11743.8 / 10433.1 | 13280.7 / 12261.3 | 2.43x | pass >=2x |
| qpack_encode_never_index | 17738.4 / 15766.3 | 17453.5 / 15497.8 | 5199.8 / 4701.6 | 5414.0 / 4923.4 | 3.36x | pass >=2x |
| submit_request_writev | 3817.6 / 3512.6 | 3779.0 / 3530.1 | 4222.3 / 3823.3 | 4257.4 / 3863.7 | 0.90x | FAIL <2x |
| submit_response_writev | 1287.7 / 1189.6 | 1310.1 / 1183.7 | 2080.8 / 1861.7 | 2064.9 / 1865.0 | 0.63x | FAIL <2x |
| graceful_shutdown_drain | 1713.9 / 1565.5 | 1724.3 / 1545.8 | 595.4 / 528.2 | 604.1 / 548.3 | 2.90x | pass >=2x |
| full_request_roundtrip | 13528.7 / 12486.0 | 13480.6 / 12242.9 | 12700.6 / 11307.1 | 13142.6 / 11550.3 | 1.06x | FAIL <2x |
| push_promise_stream | - | - | 5884.8 / 5418.1 | 6042.4 / 5506.4 | N/A | nghttp3 has no push submit API |
| datagram_send_recv | - | - | 72.2 / 66.9 | 72.1 / 64.0 | N/A | nghttp3 has no datagram frame API |

- **Existing 10:** all remain >=2.33x median against nghttp3 native (weakest
  `qpack_decode_browser` 2467.1/1058.9 = 2.33x; min ratio 2265.8/942.8 = 2.40x).
- **New codec/control workloads meeting >=2x:** `qpack_decode_never_index`
  2.43x, `qpack_encode_never_index` 3.36x, `graceful_shutdown_drain` 2.90x.
- **New workloads below 2x (reported, not hidden):**
  - `submit_request_writev` 0.90x (4222.3 vs 3779.0 ns per sequential request):
    reusing one connection exposes the linear scan in `obs_find` (outbound
    record lookup by stream id) and `stream_find` as the stream/record tables
    grow over 200 sequential streams; nghttp3 uses hash-indexed stream maps.
    Request validation/header encoding is otherwise competitive (the
    per-connection variant measured ~1.0x).
  - `submit_response_writev` 0.63x (2080.8 vs 1310.1 ns): same linear
    stream/record lookup plus per-stream receive record lookup for 200
    responses on one server connection.
  - `full_request_roundtrip` 1.06x (12700.6 vs 13480.6 ns per pair): each pair
    creates two connections and binds control/QPACK streams; anhttp3 conn
    creation + QPACK encoder/decoder setup roughly offsets its faster frame
    handling, so the ratio is near parity rather than >=2x.
  - `push_promise_stream` and `datagram_send_recv` are anhttp3-only because
    nghttp3 1.21.0-DEV (bundled 1.20.90 headers/library) has no public push
    submit or HTTP DATAGRAM frame API; no ratio is claimed.
- **Peak RSS (median over runs):** nghttp3 -O3 17.7 MiB, nghttp3 native
  17.8 MiB, **anhttp3 native 18.2 MiB, anhttp3 baseline 18.1 MiB**. This is
  +0.4 MiB over the previous 17.7 MiB round and is above nghttp3 native by
  0.4 MiB; the increase comes from the larger AnLang benchmark code/image and
  the added push/datagram connection workloads, not from changed payloads or
  the 16 MiB data_stream frame. RSS <= nghttp3 is therefore **not met** in
  this round (recorded honestly).
- **C ABI:** new `conn_submit_writev` row in the C ABI table below; raw log
  `docs/evidence/bench_capi.txt`.

### Sixth round (final)

Host load average before/after the 3 x 15 run: 7.37 / 7.24 (shared machine;
`taskset -c 0`; no benchmark/test inputs, iteration counts, payloads or harness
workloads changed).

| Workload | nghttp3 -O3 ns | nghttp3 -O3 native ns | anhttp3 native ns | anhttp3 baseline ns | nghttp3_native / anhttp3 | round 5 ratio | >=2.00x | >=2.20x |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| qpack_decode_browser | 2201.1 / 2081.1 | 2181.5 / 2076.3 | 933.2 / 889.7 | 984.7 / 943.8 | 2.34x | 2.19x | pass | pass |
| qpack_decode_100 | 24679.3 / 23843.3 | 24744.3 / 24036.1 | 10121.5 / 9612.5 | 11486.0 / 11117.0 | 2.44x | 2.21x | pass | pass |
| qpack_encode_browser | 1169.5 / 1120.3 | 1133.7 / 1085.4 | 415.3 / 383.7 | 392.1 / 367.0 | 2.73x | 2.72x | pass | pass |
| qpack_encode_100 | 14810.2 / 14256.1 | 15498.1 / 14590.2 | 4328.2 / 4145.2 | 4350.0 / 4114.0 | 3.58x | 3.39x | pass | pass |
| huffman_decode | 19553.1 / 18964.0 | 19438.7 / 19005.6 | 8131.5 / 7994.7 | 8759.1 / 8635.0 | 2.39x | 2.19x | pass | pass |
| qpack_blocked_stream | 863.3 / 821.6 | 865.3 / 817.1 | 339.3 / 317.6 | 331.5 / 315.8 | 2.55x | 2.51x | pass | pass |
| qpack_encoder_stream | 9742.3 / 9193.0 | 9698.7 / 9092.4 | 3649.4 / 3404.7 | 3642.8 / 3494.5 | 2.66x | 2.35x | pass | pass |
| frame_parse_stream | 11208.7 / 10784.6 | 11865.4 / 11264.6 | 3492.4 / 3287.4 | 3346.3 / 3162.1 | 3.40x | 3.52x | pass | pass |
| request_stream | 1028.3 / 949.7 | 1026.8 / 959.1 | 215.9 / 210.3 | 216.4 / 206.6 | 4.76x | 3.37x | pass | pass |
| data_stream | 11482.2 / 9001.8 | 11144.5 / 8315.2 | 4483.2 / 3331.2 | 4371.8 / 3015.0 | 2.49x | 2.02x | pass | pass |

- **Stage 1:** 10 / 10 workloads pass.
- **Stage 2:** 10 / 10 workloads pass.
- **Sixth-round targets:** all 10 workloads pass both >=2.00x and >=2.20x on
  medians; min ratios are also >=2.20x for every workload (weakest min ratio
  `qpack_decode_browser` 2076.3 / 889.7 = 2.33x; `huffman_decode`
  19005.6 / 7994.7 = 2.38x; `qpack_decode_100` 24036.1 / 9612.5 = 2.50x;
  `data_stream` 8315.2 / 3331.2 = 2.50x; `qpack_encoder_stream`
  9092.4 / 3404.7 = 2.67x).
- **Peak RSS (median over runs):** nghttp3 -O3 17.8 MiB, nghttp3 native
  17.8 MiB, **anhttp3 native 17.7 MiB, anhttp3 baseline 17.7 MiB** (unchanged;
  the 16 MiB `data_stream` frame dominates both harnesses).
- **data_stream dispatch rate (bytes/ns = GB/s, median):** nghttp3 -O3 1461.1,
  nghttp3 native 1505.4, anhttp3 native 3742.2, anhttp3 baseline 3837.6.

### Round 5 -> round 6 comparison

| Workload | Round 5 ratio | Round 6 ratio | Change |
| --- | ---: | ---: | ---: |
| qpack_decode_browser | 2.19x | 2.34x | +7% |
| qpack_decode_100 | 2.21x | 2.44x | +10% |
| qpack_encode_browser | 2.72x | 2.73x | 0% |
| qpack_encode_100 | 3.39x | 3.58x | +6% |
| huffman_decode | 2.19x | 2.39x | +9% |
| qpack_blocked_stream | 2.51x | 2.55x | +2% |
| qpack_encoder_stream | 2.35x | 2.66x | +13% |
| frame_parse_stream | 3.52x | 3.40x | -3% |
| request_stream | 3.37x | 4.76x | +41% |
| data_stream | 2.02x | 2.49x | +23% |
| Peak RSS (MiB) | 17.7 (ng 17.8) | 17.7 (ng 17.8) | 0 |

Round 6 targets every workload's wall ratio at >=2.20x. The weakest remaining
margins are `qpack_decode_browser` (2.34x), `huffman_decode` (2.39x) and
`qpack_decode_100` (2.44x); `frame_parse_stream` moved -3% while remaining at
3.40x, and the `qpack_encoder_stream` / `data_stream` gains came from fixing
store-forwarding stalls in the aligned 64-bit field paths and removing setup
allocations rather than changing the measured workload.

### Fifth round



| Workload | nghttp3 -O3 ns | nghttp3 -O3 native ns | anhttp3 native ns | anhttp3 baseline ns | nghttp3_native / anhttp3 | Stage 1 (>=1.20x) | Stage 2 (>=1.30x) |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| qpack_decode_browser | 2540.3 / 2463.2 | 2504.8 / 2441.6 | 1141.3 / 1098.8 | 1196.6 / 1166.7 | 2.19x | pass | pass |
| qpack_decode_100 | 29236.8 / 28145.1 | 28925.3 / 28231.1 | 13093.8 / 12773.0 | 14769.7 / 14353.7 | 2.21x | pass | pass |
| qpack_encode_browser | 1348.4 / 1308.8 | 1315.4 / 1271.1 | 483.3 / 454.7 | 476.7 / 438.8 | 2.72x | pass | pass |
| qpack_encode_100 | 17326.6 / 16832.9 | 17823.4 / 17202.9 | 5256.6 / 5066.8 | 5108.0 / 4915.0 | 3.39x | pass | pass |
| huffman_decode | 22742.7 / 22315.1 | 22727.0 / 22231.5 | 10393.6 / 10123.9 | 10684.7 / 10570.5 | 2.19x | pass | pass |
| qpack_blocked_stream | 988.0 / 938.3 | 978.7 / 924.1 | 389.6 / 381.3 | 395.2 / 362.9 | 2.51x | pass | pass |
| qpack_encoder_stream | 11365.9 / 10866.1 | 11155.1 / 10640.2 | 4740.0 / 4545.6 | 4751.6 / 4605.6 | 2.35x | pass | pass |
| frame_parse_stream | 12952.1 / 12683.0 | 13595.7 / 13202.9 | 3860.9 / 3654.7 | 3677.1 / 3571.7 | 3.52x | pass | pass |
| request_stream | 1167.9 / 1130.6 | 1188.2 / 1116.2 | 352.5 / 341.0 | 370.5 / 354.2 | 3.37x | pass | pass |
| data_stream | 12320.8 / 10682.0 | 12770.2 / 10466.0 | 6321.2 / 4715.8 | 6061.8 / 4526.2 | 2.02x | pass | pass |

- **Stage 1:** 10 / 10 workloads pass.
- **Stage 2:** 10 / 10 workloads pass.
- **Fifth-round targets:** `qpack_decode_100` 2.21x (target >=2.00x) and
  `qpack_encoder_stream` 2.35x (target >=2.00x); secondary targets
  `huffman_decode` 2.19x and `qpack_decode_browser` 2.19x (both >=2.10x).
  `data_stream` is unchanged at 2.02x and remains above the Stage 2 threshold.
- **Peak RSS (median over runs):** nghttp3 -O3 17.8 MiB, nghttp3 native 17.8 MiB,
  **anhttp3 native 17.7 MiB, anhttp3 baseline 17.7 MiB** (unchanged from round 4;
  the repacked 14-bit Huffman table keeps the same 64 KiB footprint).
- **data_stream dispatch rate (bytes/ns = GB/s, median):** nghttp3 -O3 1361.7,
  nghttp3 native 1313.8, anhttp3 native 2654.1, anhttp3 baseline 2767.7.

### Round 4 -> round 5 comparison

| Workload | Round 4 ratio | Round 5 ratio | Change |
| --- | ---: | ---: | ---: |
| qpack_decode_browser | 2.00x | 2.19x | +10% |
| qpack_decode_100 | 1.77x | 2.21x | +25% |
| qpack_encode_browser | 2.93x | 2.72x | -7% |
| qpack_encode_100 | 3.40x | 3.39x | 0% |
| huffman_decode | 2.10x | 2.19x | +4% |
| qpack_blocked_stream | 2.52x | 2.51x | 0% |
| qpack_encoder_stream | 1.88x | 2.35x | +25% |
| frame_parse_stream | 3.65x | 3.52x | -4% |
| request_stream | 3.29x | 3.37x | +2% |
| data_stream | 2.02x | 2.02x | 0% |
| Peak RSS (MiB) | 17.7 (ng 17.8) | 17.7 (ng 17.8) | 0 |

The encode/parse workloads not targeted in round 5 show small run-to-run
variation (the host is shared); `qpack_encode_browser` callgrind Ir changed by
only +0.8% while its wall ratio moved -7% (code-layout/noise). The fifth-round
host was also under load from unrelated processes during part of the 3x15 run,
so the median/min pair is reported for both sides.

### Fourth round (final)

| Workload | nghttp3 -O3 ns | nghttp3 -O3 native ns | anhttp3 native ns | anhttp3 baseline ns | nghttp3_native / anhttp3 | Stage 1 (>=1.20x) | Stage 2 (>=1.30x) |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| qpack_decode_browser | 2486.1 / 2361.5 | 2430.3 / 2350.7 | 1214.7 / 1159.0 | 1287.7 / 1247.0 | 2.00x | pass | pass |
| qpack_decode_100 | 27795.0 / 26937.0 | 27568.7 / 26964.8 | 15565.7 / 15134.8 | 17268.4 / 16666.9 | 1.77x | pass | pass |
| qpack_encode_browser | 1305.5 / 1261.2 | 1280.8 / 1222.0 | 437.3 / 410.3 | 442.3 / 420.0 | 2.93x | pass | pass |
| qpack_encode_100 | 16543.9 / 16110.0 | 17214.1 / 16260.8 | 5062.2 / 4773.5 | 4839.5 / 4657.8 | 3.40x | pass | pass |
| huffman_decode | 21748.7 / 21332.1 | 21655.9 / 21329.8 | 10334.8 / 10153.4 | 10934.7 / 10743.1 | 2.10x | pass | pass |
| qpack_blocked_stream | 935.2 / 903.4 | 935.0 / 886.5 | 371.1 / 355.3 | 378.7 / 361.5 | 2.52x | pass | pass |
| qpack_encoder_stream | 10910.2 / 10431.5 | 10831.3 / 10155.4 | 5761.5 / 5546.3 | 5863.9 / 5595.5 | 1.88x | pass | pass |
| frame_parse_stream | 12598.9 / 12115.5 | 13036.3 / 12384.8 | 3575.7 / 3432.8 | 3648.0 / 3436.0 | 3.65x | pass | pass |
| request_stream | 1126.5 / 1081.5 | 1134.2 / 1075.9 | 345.2 / 330.1 | 345.0 / 322.9 | 3.29x | pass | pass |
| data_stream | 12461.2 / 10348.0 | 12151.5 / 10383.2 | 6029.8 / 4950.2 | 6085.5 / 5084.8 | 2.02x | pass | pass |

- **Stage 1:** 10 / 10 workloads pass.
- **Stage 2:** 10 / 10 workloads pass (maintained from round 3).
- **Stretch targets:** `qpack_decode_100` 1.77x (target >=1.60x), `qpack_encoder_stream` 1.88x (target >=1.80x), `data_stream` 2.02x (target >=1.80x).
- **Peak RSS (median over runs):** nghttp3 -O3 17.8 MiB, nghttp3 native 17.8 MiB, **anhttp3 native 17.7 MiB, anhttp3 baseline 17.7 MiB** (round 3: 19.1 MiB; round 2: 37.1 MiB). Direct `/usr/bin/time` samples: anhttp3 18,132 KiB median (17.71 MiB) vs nghttp3-native 18,212 KiB median (17.79 MiB).
- **data_stream dispatch rate (bytes/ns = GB/s, median):** nghttp3 -O3 1346.4, nghttp3 native 1380.7, anhttp3 native 2782.4, anhttp3 baseline 2756.9.

### Round 3 -> round 4 comparison

| Workload | Round 3 ratio | Round 4 ratio | Change |
| --- | ---: | ---: | ---: |
| qpack_decode_browser | 1.68x | 2.00x | +19% |
| qpack_decode_100 | 1.40x | 1.77x | +26% |
| qpack_encode_browser | 2.83x | 2.93x | +4% |
| qpack_encode_100 | 3.44x | 3.40x | -1% |
| huffman_decode | 1.63x | 2.10x | +29% |
| qpack_blocked_stream | 2.34x | 2.52x | +8% |
| qpack_encoder_stream | 1.53x | 1.88x | +23% |
| frame_parse_stream | 2.82x | 3.65x | +29% |
| request_stream | 2.11x | 3.29x | +56% |
| data_stream | 1.53x | 2.02x | +32% |
| Peak RSS (MiB) | 19.1 (ng 17.8) | 17.7 (ng 17.8) | -1.4 MiB |

## RSS breakdown (round 10)

Round 10 peak RSS (median of 45 runs each) is nghttp3 native 18,180 KiB
(17.8 MiB), nghttp3 -O3 18,188 KiB (17.8 MiB), anhttp3 native 18,180 KiB
(17.8 MiB), anhttp3 baseline 18,164 KiB (17.7 MiB): RSS <= nghttp3 native is
met (equal median, 16 KiB lower in the same binary's baseline build). The
earlier round 7 gap (+0.4 MiB) came from the 16 MiB DATA frame being
transferred with `bytes.take_string` into an AnLang string (AnLang strings live
until process exit), so the frame stayed resident while the later
never-index/submit/roundtrip workloads allocated more heap. The round 10
harness keeps the frame in a bytes handle and calls `bytes.free` after the
timed loop, and the blocked workload drains the decoder stream through
`qpack_dec_decoder_stream_into` with a reusable buffer. Massif on the round 10
binary shows peak live heap at the `data_stream` stage of 16,824,263 B vs
16,820,364 B for nghttp3 native (both are the 16 MiB frame plus ~47 KiB vs
~43 KiB of small allocations); maximum live heap before the frame is ~156 KiB
for anhttp3 vs ~757 KiB for nghttp3. Pending blocked-section records now keep
only their owned bytes handle and length (no `str.pin` node) and the QPACK
decoder-stream queue vector is reused until `qpack_dec_free` instead of
malloc/free per decode.

## RSS breakdown (round 6)

Round 6 does not add retained allocations: the inline DATA event now lives in
existing connection state words (the 16-byte scratch bytes handle and its
malloc/free are removed), unused connection k/v and output vectors and QPACK
encoder pending/output vectors are allocated lazily, and dynamic-table entries
shift from word 33 to word 34 in the same 44-word state allocation. Peak RSS
remains **17.7 MiB vs 17.8 MiB** for nghttp3 in the 3 x 15 run.

## RSS breakdown (round 5)

Round 5 does not add retained allocations: the 14-bit Huffman peek table is
repacked in place with the same 16,384 x u32 (64 KiB) footprint, decoded output
uses the existing caller/pooled bytes buffers, and the cached-base raw word
helpers replace per-access handle reloads without new storage. Peak RSS remains
**17.7 MiB vs 17.8 MiB** for nghttp3 in the 3x15 run.

## RSS breakdown (round 4)

`/usr/bin/time -v` on the full benchmark reports 18,132 KiB median peak RSS
(17.71 MiB), versus 18,212 KiB (17.79 MiB) for `bench_nghttp3_native`; the
3x15 run_bench median is 17.7 MiB vs 17.8 MiB. Both harnesses hold the same
16 MiB `data_stream` frame (~16.0 MiB), so the comparison is dominated by the
frame + runtime/code pages.

Massif measurements (`valgrind --tool=massif ./build/bench_anhttp3`):

- Peak live heap at the `data_stream` stage: **16,834,405 B**, of which
  16,777,221 B is the exact-size DATA frame string and **57,184 B** is all
  other live harness/workspace data (bench input sections, headers/stacks,
  dynamic-table state, freed-page overhead).
- Maximum live heap before the `data_stream` stage: **162,282 B** (+42,910 B
  allocator overhead) during `qpack_blocked_stream`'s 512 simultaneously live
  decoder instances. Round 3 live heap peaked around 18.1 MB with ~1 MB of
  retained per-workload allocations.
- Isolated `data_stream` harness RSS is ~17.8 MiB, matching the full run; the
  remaining lower bound is the 16 MiB input frame required by the workload plus
  code/rodata (including the 64 KiB 14-bit Huffman table) and libc/runtime.

Memory reductions in this round:

1. **Stream staging buffers:** complete frame payloads already in the caller's
   buffer are processed directly (no per-stream `bytes.new` staging allocation);
   multi-chunk frames reuse the bytes handle kept on the stream record and
   `stream_buf_take` returns a zero-copy view that is truncated for reuse;
   `stream_remove`/free releases the buffer. Removes the ~0.8 MiB retained
   allocation observed in `request_stream`.
2. **QPACK dynamic table ownership:** Huffman-decoded names/values in
   encoder-stream inserts are owned `bytes` buffers released on eviction (via a
   single-slot decoder pool) and at `qpack_dec_free`; duplicate/name-reference
   copies use the same pool. Table entries were compacted from 16 to 10 u32
   words and the decoder state/entry base shrunk to 33/43 words. This removes
   the ~0.2 MiB tracked-string leak from `qpack_encoder_stream` and shrinks the
   `qpack_blocked_stream` decoder vectors.
3. **Decoder buffers/queues:** `pending` and decoder-stream output vectors are
   allocated lazily and released when empty; a 1-byte decoder-stream result
   returns a slice of a static 256-byte table (no allocation/pin); cached
   multi-byte results reuse a pinned string; `qpack_dec_resume_into` lets the
   benchmark reuse one caller bytes buffer for all 512 blocked resumes instead
   of allocating/leaking one owned string per resume (~40.9 KiB at the blocked
   stage), and temporary owned Huffman buffers are transferred and freed.
4. **Frame construction:** `build_data_frame` allocates exactly 16,777,221
   bytes, uses `bytes.set_len` + `bytes.xor_pattern` for the 16 MiB payload,
   and no longer retains the 64 KiB `str.repeat` chunk.
5. **Remaining non-reducible/transient cost:** 512 live `qpack_dec` instances
   (~150 KiB including pinned table entries and headers) are required by the
   `qpack_blocked_stream` workload shape; the 64 KiB 14-bit Huffman peek table
   is read-only `.rodata` used by `qpack_decode_*`/`huffman_decode`.

## Callgrind Ir per operation (round 6 vs nghttp3 native)

Collected with the same reduced-iteration micro-harness shapes used for the
round 5 Ir table (browser 400, decode_100 40, encode_browser 400, encode_100
40, huffman 100, blocked 64, encoder_stream 14, frame 20, request 1000 ops,
data_stream difference between 2 and 1 full 16 MiB runs). The nghttp3 native
column was measured by running the same reduced harness shapes against
`libnghttp3.a` compiled with `-O3 -march=native`; both columns include shared
loader/startup cost. Anhttp3 Ir is deterministic (independent of host load).

| Workload | nghttp3 native Ir/op | round 5 anhttp3 Ir/op | round 6 anhttp3 Ir/op | change | nghttp3/anhttp3 Ir |
| --- | ---: | ---: | ---: | ---: | ---: |
| qpack_decode_browser | 16,021 | 9,720 | 8,702 | -10.5% | 1.84x |
| qpack_decode_100 | 192,475 | 115,506 | 96,714 | -16.3% | 1.99x |
| qpack_encode_browser | 14,128 | 6,995 | 6,994 | 0.0% | 2.02x |
| qpack_encode_100 | 194,405 | 79,305 | 79,288 | 0.0% | 2.45x |
| huffman_decode | 73,450 | 51,707 | 47,064 | -9.0% | 1.56x |
| qpack_blocked_stream | 10,063 | 8,261 | 8,173 | -1.1% | 1.23x |
| qpack_encoder_stream | 137,015 | 75,102 | 72,254 | -3.8% | 1.90x |
| frame_parse_stream | 137,689 | 62,001 | 65,932 | +6.3% | 2.09x |
| request_stream | 5,000 | 4,650 | 3,730 | -19.8% | 1.34x |
| data_stream | 78,320 | 28,606 | 22,249 | -22.2% | 3.52x |

Key changes by area in round 6:

- **Huffman / QPACK decode (`qpack_decode_100`, `qpack_decode_browser`,
  `huffman_decode`, `qpack_encoder_stream`):** the decoded output base pointer
  is cached once per call and written through one 8-byte raw store per pair of
  symbols; the 14-bit lookup loop processes two symbols per iteration when
  `nbits >= 28` and otherwise falls through to the single-peek loop for trie
  entries, short tail bytes are loaded in one pass, and
  `huffman_decode_append` / `dec_read_string_into` / `dec_read_name_into` are
  inlined into their hot callers. Huffman Ir drops 9.0% (round 5 -> 6),
  decode_100 drops 16.3% and browser drops 10.5%.
- **QPACK dynamic table / encoder stream (`qpack_encoder_stream`,
  `qpack_blocked_stream`):** dynamic-table entries start at word 34 (8-byte
  aligned) and 64-bit entry/state fields use `model.mem_get_u64/mem_set_u64`
  over `vec.data_addr_u32`, eliminating store-to-load forwarding mismatches;
  single-byte static indexed and static name-reference field lines use a
  fast path without the generic prefixed-integer result structure; unused
  encoder/connection vectors are allocated lazily and capacity updates with
  unchanged capacity do not enqueue a duplicate instruction. Encoder stream Ir
  drops 3.8% and wall ratio rises 2.35x -> 2.66x.
- **Connection / data stream (`data_stream`, `request_stream`,
  `frame_parse_stream`):** DATA events and event drain use cached connection
  vector bases, the inline DATA event is stored in connection state words with
  aligned 64-bit pin/stream-id access (removing the 16-byte scratch bytes
  handle and its malloc/free), and matching 64-bit stores/loads avoid
  store-forwarding stalls. Header validation uses scalar state helpers instead
  of a per-message allocated vector, and complete one-byte HEADERS frames skip
  the byte-at-a-time frame state machine. `data_stream` Ir drops 22.2% and its
  wall ratio rises 2.02x -> 2.49x; `request_stream` drops 19.8% Ir and reaches
  4.76x wall. `frame_parse_stream` Ir increases 6.3% because the HEADERS fast
  path adds a per-frame check to the existing frame loop; its wall ratio
  remains 3.40x.

### Ir ratio discussion

Wall ratios are >=2.34x on every workload, while Ir ratios against nghttp3 are
below 2x for `huffman_decode` (1.56x), `qpack_blocked_stream` (1.23x),
`request_stream` (1.34x), `qpack_decode_browser` (1.84x),
`qpack_encoder_stream` (1.90x) and `qpack_decode_100` (1.99x). This is not a
claim of Ir parity: nghttp3 executes more instructions per decoded byte or
request in several workloads, while anhttp3's remaining instructions are
dominated by longer dependency chains (Huffman table lookups), per-event
`str.pin`/`str.unpin` bookkeeping and per-request connection setup. Those are
the remaining Ir gaps; closing them would require a non-zeroing bytes length-set
primitive or a larger Huffman peek table (the 16-bit table would add 192 KiB
above the 0.1 MiB RSS margin).

## Callgrind Ir per operation (round 4 -> round 5)

Collected with `valgrind --tool=callgrind` on the same reduced-iteration
micro-harness shapes as round 4 (browser 400, decode_100 40, encode_browser 400,
encode_100 40, huffman 100, blocked 64, encoder_stream 14, frame 20, request
1000 ops, data_stream difference between 2 and 1 full 16 MiB runs cancelling
frame construction). The round 4 commit was rebuilt with the identical harness
and compiler for the "before" column. Values include shared loader/startup cost.

| Workload | Round 4 Ir/op | Round 5 Ir/op | Change |
| --- | ---: | ---: | ---: |
| qpack_decode_browser | 11,988 | 9,720 | -18.9% |
| qpack_decode_100 | 152,494 | 115,506 | -24.3% |
| qpack_encode_browser | 6,939 | 6,995 | +0.8% |
| qpack_encode_100 | 78,024 | 79,305 | +1.6% |
| huffman_decode | 78,931 | 51,707 | -34.5% |
| qpack_blocked_stream | 8,283 | 8,261 | -0.3% |
| qpack_encoder_stream | 87,448 | 75,102 | -14.1% |
| frame_parse_stream | 64,456 | 62,001 | -3.8% |
| request_stream | 4,696 | 4,650 | -1.0% |
| data_stream | 28,675 | 28,606 | -0.2% |

Key changes by area in round 5:

- **Huffman decode (`huffman_decode`, `qpack_decode_100`, `qpack_decode_browser`):**
  the 14-bit peek table was repacked so the consumed bit count sits in the top
  nibble (single-shift extraction, k=0 marks trie fallback) and output length
  sits in bits 16..17; the 8-byte refill consumes 7/6 input bytes with a masked
  refill that keeps low window bits zero; decoded symbols are written with one
  overlapping unchecked 8-byte store instead of a 4-byte accumulator flush; the
  redundant `k <= nbits` check was removed from the main loop (nbits >= 14 and
  k <= 14); all-ones padding <=7 bits is validated before any table lookup; and
  the bit count is derived in place after the payload store to shorten the
  load->shift critical path. `huffman_decode_append` Ir drops 34.5% and
  `qpack_decode_100` drops 24.3% with `qpack_decode_browser` down 18.9%.
- **QPACK dynamic table and encoder stream (`qpack_encoder_stream`):**
  dynamic-table eviction/insertion now use cached vector-base word loads/stores
  (`model.mem_*`), keep count/head/bytes/insert-count in registers and write them
  once, cache the pooled buffer handle and pooling flag across an eviction pass,
  and store per-field owned-buffer flags (bit0 name, bit1 value) so owned
  strings skip `str.pin`/`str.unpin` traffic and reconstruct views from their
  buffers. The encoder-stream parser uses single-byte and two-byte prefixed-int
  fast paths, unchecked byte loads, and cached state-word access for the pooled
  decode buffer and slot 28; decoder string parsing uses the same fast lengths.
  `qpack_encoder_stream` Ir drops 14.1% and its wall ratio rises 1.88x -> 2.35x.
- **Unchanged areas:** connection/event hot paths (data_stream), encoder field
  encoding, and RSS ownership strategy were not materially changed this round;
  their Ir deltas are within run-to-run/code-layout variation. No new AnLang
  primitives were required.

## Callgrind Ir per operation (round 3 -> round 4)

Collected with `valgrind --tool=callgrind` on reduced-iteration micro-harnesses
matching the workload loops (iterations: browser 400, decode_100 40,
encode_browser 400, encode_100 40, huffman 100, blocked 64, encoder_stream 14,
frame 20, request 1000 ops, data_stream difference between 2 and 1 full 16 MiB
runs cancelling frame construction). Values include shared loader/startup cost
(~0.1-0.3M Ir per run, most visible on the smallest loops).

| Workload | Round 3 Ir/op | Round 4 Ir/op | Change |
| --- | ---: | ---: | ---: |
| qpack_decode_browser | 15,036 | 11,998 | -20.2% |
| qpack_decode_100 | 197,987 | 152,495 | -23.0% |
| qpack_encode_browser | 7,673 | 6,842 | -10.8% |
| qpack_encode_100 | 93,103 | 78,347 | -15.8% |
| huffman_decode | 95,541 | 78,934 | -17.4% |
| qpack_blocked_stream | 9,599 | 8,288 | -13.7% |
| qpack_encoder_stream | 109,125 | 87,576 | -19.8% |
| frame_parse_stream | 73,004 | 64,041 | -12.3% |
| request_stream | 6,297 | 4,909 | -22.0% |
| data_stream | 48,378 | 28,883 | -40.3% |

Key changes by area:

- **Huffman / short strings (`qpack_decode_100`, `huffman_decode`):** the root
  decode table was widened from 12-bit to 14-bit (kind/bit-count/payload
  packed per u32, trie fallback preserved), output is accumulated in
  little-endian u64 chunks and flushed with unchecked 8-byte stores, and input
  refills/table loads use unchecked loads after bounds checks. `huffman_decode`
  Ir drops 17%, `qpack_decode_100` Ir drops 23% and wall ratio reaches 1.77x.
- **QPACK encoder stream (`qpack_encoder_stream`, `qpack_blocked_stream`):**
  dynamic table uses 10-word entries with word-9 owned-buffer flag, compressed
  state base, single-slot pooled buffers, unchecked state accessors
  (`vec.get_u32_unchecked`/`set_u32_unchecked` via `st_*` wrappers, with
  `st_get64` for handle/field pairs), and unchecked Huffman encode/decode
  loads/stores. Eviction reads only pins (skipping buffer handles when the flag
  is clear), and the decoder-stream output path avoids per-call strings.
- **Connection events (`data_stream`, `request_stream`, `frame_parse_stream`):**
  event records were compacted from 12 to 8 u32 words: `[type, sid_lo, sid_hi,
  flags, pin_lo, pin_hi, param1, param2]` with type-specific reuse of the last
  two words (HEADERS/PUSH_PROMISE span start/header count with push id stored
  after the spans block; DATA length; SETTINGS kv start/count; GOAWAY/MAX_PUSH/
  CANCEL_PUSH 64-bit id). DATA events are appended via one reserve + two
  unchecked 4-word appends (or stored in a 16-byte connection scratch bytes
  handle with unchecked 64-bit stores when the event queue is empty, letting
  `h3_events_drain`/accessors read pin/sid directly; single-event DATA length is
  derived from the pinned string). Event accessors use stride shifts instead of
  division by 12, `h3_recv_stream_fast` uses unchecked stream/state reads and
  `str.slice_unchecked`, and complete frame payloads bypass stream staging.
- **Harness:** `drain_conn` is marked inline and `h3_events_drain` is inlined;
  `qpack_dec_resume_into` uses one reusable bytes buffer; the DATA frame is
  built with `bytes.set_len` + `bytes.xor_pattern`.

## Interpretation and remaining gaps

- **Round 10 status:** every referenced workload clears 2x median (and min):
  the previously failing `submit_request_writev` 3.05x,
  `submit_response_writev` 2.62x and `full_request_roundtrip` 2.46x now pass
  after hash-indexed stream/outbound lookups, a writable worklist, and
  lazy/reused QPACK and connection buffers. Original 10 medians are 2.31x-5.63x
  (`data_stream` 2.31x, min 2.60x; 9 of 10 meet the earlier 2.33x median bar,
  and the identical `data_stream` workload measured 2.43x in the preceding run
  under load 7.87 - shared-host variance on ~5 us/run). Peak RSS is 17.8 MiB
  vs nghttp3 native 17.8 MiB (18180 vs 18180 KiB median; baseline 18164 KiB),
  so RSS <= nghttp3 is met at the median. Raw logs and JSON/CSV samples are in
  `docs/evidence/` and `results/`; no original payload, iteration count or
  measured workload shape was changed to hide a gap.
- **Round 6 status:** every standard benchmark now clears the 2.00x hard target
  and the 2.20x preferred margin in both median and min ratios (3 x 15,
  `taskset -c 0`, host load ~7.2-7.4): weakest medians are
  `qpack_decode_browser` 2.34x, `huffman_decode` 2.39x, `qpack_decode_100`
  2.44x; weakest min ratio is 2.33x. Peak RSS remains 17.7 MiB vs nghttp3
  17.8 MiB. The benchmark payloads, iteration counts, measured workloads and
  four-column protocol are unchanged; no compiler/stdlib/reference sources were
  modified.
- **RSS:** round 10 matches nghttp3 native in median peak RSS (17.8 vs 17.8
  MiB; 18180 vs 18180 KiB median, baseline 18164 KiB) with the same 16 MiB
  frame. Peak live heap at the `data_stream` stage is 16,824,263 B vs
  16,820,364 B for nghttp3; the remaining anhttp3-specific live allocations are
  ~13 KiB of dynamic-table pin nodes plus small decoder/encoder state. The
  benchmark frame is freed after the timed loop instead of becoming a
  process-lifetime string, which removed the post-`data_stream` retention that
  caused the round 7 +0.4 MiB gap.
- **qpack_decode_100:** repacking the 14-bit table for single-shift `k`
  extraction, 8-byte refills, overlapping direct stores, and the all-ones tail
  validation fast path cut Ir by 24.3% and raised the ratio to 2.21x. Remaining
  cost is the per-symbol table loop (two 6-bit-class symbols per peek), the
  per-string call/set_len overhead in `huffman_decode_append`, and the decoder
  field-accounting/span append loop; a wider 16-bit peek table would cut only
  ~5% of lookups but adds 192 KiB of read-only data and would exceed the RSS
  budget (currently 0.1 MiB margin over nghttp3).
- **qpack_encoder_stream:** the ratio is 2.35x. The remaining cost is
  dominated by the per-value Huffman decode call (~190 Ir for a 6-byte value,
  including `bytes.set_len` zero-fill and tail validation), one pooled-buffer
  clone per duplicate (`clone_buf_pool`), pinned raw names, and the remaining
  per-entry eviction/store bookkeeping. A combined evict+insert helper and
  reusing a persistent output buffer without zero-fill would need a
  non-zeroing length-set primitive (`bytes.set_len` always zeroes growth).
- **data_stream:** 2.31x median / 2.60x min in round 10 (2.43x median in the
  preceding run) for ~5 us per 16 MiB run (about 74 Ir per 64 KiB chunk). The
  remaining per-chunk chain is the inline DATA event's `str.pin`/`str.unpin`
  freelist traffic plus stream-state checks; a direct string-from-(ptr,len)
  primitive or an event scratch slot refreshed without unpin/pin would remove
  roughly a quarter of those instructions.
- **huffman_decode / qpack_decode_browser:** round 10 ratios are 2.40x and
  2.41x; both remain bounded by the per-peek dependency chain (table load ->
  bit count -> bit-window shift) and, for browser decode, the per-field
  span/accounting path. Round 10 removed duplicate dynamic-table name/value
  lookups, added single-byte prefixed-integer fast paths for indexed/name-ref/
  base instructions, and reused the decoder-stream queue vector (4k decode
  loops no longer allocate/free an 8-word vector per block).
- **frame_parse_stream:** the same-buffer complete-frame fast path applies to
  valid DATA, unknown and (round 6) one-byte HEADERS frames carried in one
  byte-varint header pair; split frames, PUSH_PROMISE and control frames still
  take the full state machine path. The HEADERS fast-path check costs about 6%
  extra Ir per frame in the frame_parse_stream shape, still 3.40x wall.
- **Ir vs nghttp3:** wall ratios are all >=2.34x, but anhttp3 Ir/op is only
  >=2x nghttp3 for `qpack_encode_browser` (2.02x), `frame_parse_stream`
  (2.09x), `qpack_encode_100` (2.45x) and `data_stream` (3.52x); the remaining
  workloads are 1.23x-1.99x. `huffman_decode` (47k Ir/op) is bounded by the
  dependency chain through the 64 KiB 14-bit root table and the `bytes.set_len`
  zero fill (~4-5k Ir/op); `qpack_blocked_stream` and `request_stream` are
  bounded by per-event pin/unpin and per-connection setup rather than bytes
  copied. Documented as remaining gaps, not hidden by changing workload shape.
- **Huffman output store / interpreter limitation:** `huff_store64` uses an
  unaligned 8-byte raw `ptr.store` into the bytes buffer (native x86_64 emits a
  single store). The AnLang interpreter's alignment check rejects misaligned
  u64 raw stores, so Huffman decode is validated/benchmarked on the native
  backend only; a documented aligned/unchecked store primitive would remove
  this limitation without losing the speedup.
- **valk:** the source-only snapshot in `~/projects/http3-refs/valk` contains
  only `lib/` and `tests/` (no build files or toolchain), so it cannot build a
  benchmark. A full checkout was attempted with
  `git clone --depth 1 git@github.com:valk-lang/valk.git ~/projects/http3-refs/valk-full`
  (120 s timeout) and with HTTPS (45 s timeout), plus an SSH attempt with a
  short `ConnectTimeout`; all timed out without checking out a tree (network
  unavailable/hung in this environment). No `bench_valk` binary or valk numbers
  are claimed; the partial clone directories were removed and the reference
  snapshot was left untouched.

## C ABI microbenchmark (not an HttpArena result)

`make bench-capi` builds `tests/bench/bench_capi.c` against
`build/libanhttp3.so` (`--cpu native`) and runs
`tests/bench/run_capi_bench.py` over the same `tests/bench/bench_data.bin`
payloads as the four-column benchmark. It measures C → libanhttp3 C ABI calls,
including input copies into AnLang buffers, owned result handle allocation/free
and caller-buffer copies; `qpack_decode_100_copy` also copies all 100 header
names/values through accessors. 9 pinned rounds (`taskset -c 0`), one shared
host run (median/min ns per op) and Callgrind Ir per op inside each workload
helper:

Round 10 (shared host load ~7.1; values from `docs/evidence/bench_capi.txt`;
Ir/op is load-independent):

| workload | median ns/op | min ns/op | Ir/op |
| --- | ---: | ---: | ---: |
| qpack_decode_browser | 1194.6 | 1147.0 | 10016 |
| qpack_decode_100 | 11421.8 | 10934.2 | 93322 |
| qpack_decode_100_copy | 14025.9 | 13446.6 | 119829 |
| qpack_encode_100 | 8626.4 | 8399.9 | 52904 |
| qpack_encoder_stream | 4515.6 | 4417.9 | 51554 |
| huffman_decode | 9727.5 | 9652.7 | 46517 |
| frame_parse_headers | 37.6 | 36.1 | 473 |
| frame_parse_data | 36.6 | 36.0 | 454 |
| conn_frame_stream | 4373.9 | 4274.2 | 52163 |
| conn_submit_writev | 2035.8 | 2010.2 | 24222 |

Compared with the direct AnLang path (round 10 native `submit_request_writev`
1197 ns/request including one conn for 200 requests), `conn_submit_writev`
creates a fresh connection per call and goes through C copies/handles
(2036 ns/op median, 24222 Ir/op). The C ABI still has no borrowed event-data
pointer API; only `writev_stream` returns a borrowed data pointer.

These are C ABI microbenchmarks, not HttpArena end-to-end results; no
libuvcpp/HttpArena benchmark was run. See `docs/C_API.md` for details.

## Reproducing

```sh
make check
make build
make oracle
./tests/run_tests.sh
make build-bench
ROUNDS=15 REPEATS=3 ./tests/bench/run_bench.sh
# Override the core for local experiments: BENCH_CPU=5 ...
make lib
make capi-test
make bench-capi
```
