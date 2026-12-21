# anhttp3 Benchmark Report

## Environment and compiler flags

- Machine: Intel(R) Core(TM) Ultra 5 125H (Linux 6.14.0-37-generic, x86_64, 18 CPUs)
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
event is drained (summing header counts and DATA lengths). The payload
generator, iteration counts, measured workloads and the four-column alternating
protocol are unchanged. The AnLang harness uses the public caller-buffer and
fast-path APIs:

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
  retained 64 KiB chunk string).

## Measurement protocol

- Pinned with `taskset -c 0`; `ROUNDS=15` alternating tool order per round, `REPEATS=3` passes = 45 samples per tool/workload.
- Each binary is warmed up once before the alternating rounds. Every sample is converted to ns per operation (for `data_stream`, ns per 16 MiB run).
- Table values are median / min ns per operation; ratio is `nghttp3_native / anhttp3_native` (>1 means anhttp3 is faster).
- Stage 1 target: every workload >= 1.20x nghttp3 native; Stage 2 target: >= 1.30x nghttp3 native; fourth-round stretch targets were `qpack_decode_100` >= 1.60x, `qpack_encoder_stream` >= 1.80x, `data_stream` >= 1.80x; fifth-round targets are `qpack_decode_100` >= 2.00x and `qpack_encoder_stream` >= 2.00x while keeping Stage 1/2 10/10 and RSS <= nghttp3, with `huffman_decode` and `qpack_decode_browser` >= 2.10x as secondary margin.
- The host is a shared development machine (load average varies; CPU frequency scaling and other benchmark jobs run concurrently); median/min are reported together and the min column shows the uncontended best case.

## Results (3 x 15 alternating rounds, taskset -c 0)

### Fifth round (final)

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

- **RSS:** anhttp3 now matches/beats nghttp3 in median peak RSS (17.7 vs
  17.8 MiB in the 3x15 run; direct time samples 18,132 vs 18,212 KiB) with the
  same 16 MiB frame. The remaining live-heap overhead at the peak is ~57 KiB;
  the transient pre-`data_stream` peak is ~162 KiB for the 512 decoder pool.
  Further reductions would require avoiding one of the two 16 MiB frame copies
  in the measurement harness (not allowed: the workload shape differs between
  library APIs) or freeing decoder state earlier in the blocked-stream API,
  which would change `qpack_dec_free` ownership semantics.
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
- **data_stream:** unchanged at 2.02x (about 74 Ir per 64 KiB chunk); the
  remaining per-chunk chain is the scratch event's `str.pin`/`str.unpin`
  freelist traffic plus stream-state checks. A direct string-from-(ptr,len)
  primitive or an event scratch slot that can be refreshed without unpin/pin
  would remove roughly a quarter of the per-chunk instructions; caching state
  bases via raw pointers did not help (extra pointer arithmetic outweighed the
  saved handle loads) and was reverted.
- **huffman_decode / qpack_decode_browser:** 2.19x each; both remain bounded by
  the per-peek dependency chain (table load -> bit count -> bit-window shift)
  and, for browser decode, the per-field span/accounting path.
- **frame_parse_stream:** the same-buffer complete-frame fast path applies to
  valid DATA and unknown frames carried in one byte-varint header pair; split
  frames, HEADERS/PUSH_PROMISE and control frames still take the full state
  machine path.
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

| workload | median ns/op | min ns/op | Ir/op |
| --- | ---: | ---: | ---: |
| qpack_decode_browser | 1314.8 | 1306.9 | 11305 |
| qpack_decode_100 | 13401.5 | 13075.5 | 111661 |
| qpack_decode_100_copy | 15775.3 | 15231.2 | 138168 |
| qpack_encode_100 | 10458.2 | 10253.2 | 77815 |
| qpack_encoder_stream | 5185.7 | 5073.8 | 56093 |
| huffman_decode | 10589.9 | 10403.5 | 51971 |
| frame_parse_headers | 39.8 | 38.8 | 473 |
| frame_parse_data | 38.5 | 37.8 | 454 |
| conn_frame_stream | 4411.5 | 4307.3 | 49728 |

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
