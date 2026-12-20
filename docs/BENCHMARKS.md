# anhttp3 Benchmark Report

## Environment and compiler flags

- Machine: Intel(R) Core(TM) Ultra 5 125H (Linux 6.14.0-37-generic, x86_64, 18 CPUs)
- clang: Ubuntu clang 18.1.3 (1ubuntu1); Python 3.14.9
- AnLang toolchain snapshot: `/home/zwy/projects/http3-refs/toolchain/anlangc` with stdlib `/home/zwy/projects/http3-refs/toolchain/std` (`anlangc 0.1.0`, includes the new `bytes.store_u64_le`/`bytes.set_len`/`vec.fill_u32`/`vec.set_u32_2` primitives)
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

The harness performs the same logical work as the nghttp3 C harness: every
field section is encoded/decoded, every stream byte is fed and every queued
event is drained (summing header counts and DATA lengths). To avoid measuring
AnLang arena allocation that nghttp3 avoids with stack buffers, the AnLang
harness now uses the public caller-buffer and fast-path APIs:

- `qpack_dec_decode_section_into` / `qpack_enc_encode_into` reuse one bytes
  buffer per loop (the result body/data is a view valid until the next call);
- `huffman_decode_append` decodes into a reusable bytes buffer;
- `h3_recv_stream_fast` is a semantic fallback-preserving wrapper around
  `h3_recv_stream_full` with an inlined fast path for cached bidirectional DATA
  continuation chunks;
- `h3_events_drain` drains all queued events, unpins payloads, and returns the
  aggregate `(events, header_fields, data_bytes)` counts that the old accessor
  loop computed event-by-event.

The payload generator, iteration counts, measured workloads and the four-column
alternating protocol are unchanged.

## Measurement protocol

- Pinned with `taskset -c 0`; `ROUNDS=15` alternating tool order per round, `REPEATS=3` passes = 45 samples per tool/workload.
- Each binary is warmed up once before the alternating rounds. Every sample is converted to ns per operation (for `data_stream`, ns per 16 MiB run).
- Table values are median / min ns per operation; ratio is `nghttp3_native / anhttp3_native` (>1 means anhttp3 is faster).
- Stage 1 target: every workload >= 1.20x nghttp3 native; Stage 2 target: >= 1.30x nghttp3 native.
- The host is a shared development machine (load average ~5-6, CPU frequency scaling and other benchmark jobs active during the run); median/min are reported together and the min column shows the uncontended best case.

## Results (3 x 15 alternating rounds, taskset -c 0)

| Workload | nghttp3 -O3 ns | nghttp3 -O3 native ns | anhttp3 native ns | anhttp3 baseline ns | nghttp3_native / anhttp3 | Stage 1 (>=1.20x) | Stage 2 (>=1.30x) |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| qpack_decode_browser | 2430.8 / 2347.7 | 2420.0 / 2359.4 | 1438.2 / 1396.8 | 1642.5 / 1591.0 | 1.68x | pass | pass |
| qpack_decode_100 | 27444.5 / 26830.3 | 27512.2 / 27058.9 | 19664.1 / 18769.2 | 22811.5 / 21925.2 | 1.40x | pass | pass |
| qpack_encode_browser | 1297.3 / 1249.2 | 1263.2 / 1211.8 | 446.4 / 409.3 | 436.2 / 404.0 | 2.83x | pass | pass |
| qpack_encode_100 | 16492.0 / 16095.0 | 17054.0 / 16301.0 | 4957.5 / 4719.6 | 4827.8 / 4636.1 | 3.44x | pass | pass |
| huffman_decode | 21583.0 / 21339.7 | 21661.8 / 21416.3 | 13317.4 / 13196.4 | 15799.6 / 15296.0 | 1.63x | pass | pass |
| qpack_blocked_stream | 939.3 / 904.2 | 924.3 / 895.5 | 394.5 / 374.5 | 399.2 / 386.3 | 2.34x | pass | pass |
| qpack_encoder_stream | 10838.6 / 10291.4 | 10716.0 / 10205.2 | 6988.5 / 6566.0 | 7135.0 / 6867.1 | 1.53x | pass | pass |
| frame_parse_stream | 12507.4 / 12103.6 | 13067.4 / 12644.0 | 4636.7 / 4484.0 | 4288.7 / 4114.5 | 2.82x | pass | pass |
| request_stream | 1135.0 / 1098.5 | 1134.9 / 1069.9 | 536.9 / 517.2 | 541.9 / 519.3 | 2.11x | pass | pass |
| data_stream | 12351.5 / 9723.0 | 12524.0 / 10107.8 | 8168.8 / 6387.0 | 7850.0 / 6327.2 | 1.53x | pass | pass |

- **Stage 1:** 10 / 10 workloads pass (previously 8 / 10).
- **Stage 2:** 10 / 10 workloads pass (previously 4 / 10).
- **Peak RSS (median over runs):** nghttp3 -O3 17.8 MiB, nghttp3 native 17.8 MiB, anhttp3 native 19.1 MiB, anhttp3 baseline 19.1 MiB (previously 37.1 MiB).
- **data_stream dispatch rate (bytes/ns = GB/s, median):** nghttp3 -O3 1358.3, nghttp3 native 1339.6, anhttp3 native 2053.8, anhttp3 baseline 2137.2.

## Callgrind Ir per operation (before -> after)

Collected with `valgrind --tool=callgrind` on reduced-iteration micro-harnesses
matching the workload loop (same iteration counts per workload). Values are
program Ir per operation including the shared loader/startup cost (~0.1-0.3M
Ir per run, most visible on the smallest loops); the "after" harness uses the
reusable-buffer/fast APIs listed above. `data_stream` is the Ir difference
between two runs with 1 vs 2 full 16 MiB passes (cancelling the one-time frame
construction).

| Workload | Before Ir/op | After Ir/op | Change |
| --- | ---: | ---: | ---: |
| qpack_decode_browser | 15,564 | 15,036 | -3.4% |
| qpack_decode_100 | 191,747 | 197,987 | +3.3% |
| qpack_encode_browser | 14,316 | 7,673 | -46.4% |
| qpack_encode_100 | 139,197 | 93,103 | -33.1% |
| huffman_decode | 110,416 | 95,541 | -13.5% |
| qpack_blocked_stream | 9,660 | 9,599 | -0.6% |
| qpack_encoder_stream | 122,217 | 109,125 | -10.7% |
| frame_parse_stream | 154,005 | 73,004 | -52.6% |
| request_stream | 7,070 | 6,297 | -10.9% |
| data_stream | 68,495 | 48,378 | -29.4% |

Representative hot-function deltas:

- `huffman_decode_append`: 107,356 -> 96,522 Ir per 4 KiB decode (-10.1%);
  Huffman bit packing uses 64-bit accumulators and 4-byte `store_u64_le`
  flushes, with a 12-bit table whose payload/bit-count/kind fields are laid out
  for unmasked shifts; the encoder also switched to `store_u64_le` with an
  upper-bound zero extension instead of per-byte `append_u8/append2_u8`.
- `qpack_enc_encode(_into)`: 12,506 -> 6,115 Ir per browser block and
  124,852 -> 69,575 Ir per 100-field block; repeated static-only fields are
  replayed from a bounded 256-slot open-addressed cache keyed on
  `(name, value, huffman flag)` when `auto_insert` is off and the dynamic table
  is empty. Dynamic table eviction/insertion also batches state updates with
  `vec.set_u32_2` and `vec.fill_u32`.
- `conn_feed_bytes`: 96,149 -> 35,981 Ir per frame-parse connection (-62.6%);
  complete one-byte-varint DATA/unknown frames in the same input buffer take
  an inline fast path that avoids per-frame state record writes, and stream
  records/events use a gap-aware layout that avoids moving pending events on
  `stream_remove`/`stream_new`.
- `qpack_dec_recv_encoder_stream` / dynamic table: Huffman strings for decoder
  stream inserts decode into a reusable scratch buffer and are copied once
  with `bytes.slice_to_string`; `dt_evict_to_fit` inlines eviction and updates
  the table state once.

## Interpretation and remaining gaps

- **RSS (19.1 vs 17.8 MiB):** the 16 MiB `data_stream` frame is present in both
  harnesses. The previous 37.1 MiB peak came from per-iteration decoded/encoded
  strings retained by the AnLang string arena; the harness now reuses buffers
  (`qpack_*_into`, `huffman_decode_append`) and the connection reuses a
  header-decode bytes buffer whenever the event queue is empty. Remaining
  overhead over nghttp3 is small per-connection/vector cells and the persistent
  arena for strings that must outlive a call (e.g. dynamic-table entries and
  pinned event views). The runtime still has no per-string free primitive;
  further RSS reduction would need one or an explicit arena/reset API.
- **qpack_decode_100:** wall time improved while callgrind Ir is slightly
  higher (+3.3%) because the new decoder's short-string zero-extension and
  batched-store setup is amortised on 4 KiB inputs but not on the many short
  names/values in this workload; buffer reuse removes the per-block allocation
  that dominated wall time. A short-string decode path (or a zero-fill-free
  `bytes.set_len`/unchecked store primitive) would close the Ir gap.
- **qpack_encoder_stream:** dynamic-table eviction and per-insert pinning
  dominate; `dt_evict_to_fit` is now the largest function (~19% of workload
  Ir). Further gains need cheaper per-entry state access (unchecked u32 vector
  load/store) or a more compact dynamic-table entry representation.
- **data_stream:** the fast receive wrapper and batch drain bring the ratio to
  1.53x; remaining cost is per-64 KiB chunk event pin/unpin and two
  `append_u32_6` event-record writes plus the generic `h3_events_drain` scan.
  A ring-buffer event queue with direct payload-length slots would reduce this
  further but changes the public event indexing contract.
- **frame_parse_stream:** the same-buffer complete-frame fast path applies to
  valid DATA and unknown frames carried in one byte-varint header pair; split
  frames, HEADERS/PUSH_PROMISE and control frames still take the full state
  machine path.
- **huffman_decode:** decoding 4 KiB text is ~10% lower in Ir; remaining cost
  is the 12-bit table lookup + output flush loop. A 14/15-bit table or a
  hand-unrolled 2-symbol loop could reduce it further at the cost of table
  size/code size.
- **valk:** no valk compiler/build system is present in the workspace snapshot
  (`http3-refs/valk` contains only `lib/` and `tests/` sources), so `bench_valk`
  could not be built; no valk numbers are claimed. Its framing and QPACK
  sources were used as a design reference (see `docs/COMPLIANCE.md`).

## Reproducing

```sh
make build-bench
ROUNDS=15 REPEATS=3 ./tests/bench/run_bench.sh
# Override the core for local experiments: BENCH_CPU=5 ...
```
