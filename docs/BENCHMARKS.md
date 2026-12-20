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
- Stage 1 target: every workload >= 1.20x nghttp3 native; Stage 2 target: >= 1.30x nghttp3 native; fourth-round stretch targets: `qpack_decode_100` >= 1.60x, `qpack_encoder_stream` >= 1.80x, `data_stream` >= 1.80x.
- The host is a shared development machine (load average varies; CPU frequency scaling and other benchmark jobs run concurrently); median/min are reported together and the min column shows the uncontended best case.

## Results (3 x 15 alternating rounds, taskset -c 0)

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
- **qpack_decode_100:** the short-field prelude is now amortised by the 14-bit
  table and unchecked bit-buffer loads; remaining cost is the per-symbol table
  loop + final padding validation. A dedicated <=8-byte-output decoder was
  prototyped inside `huffman_decode_append` and rejected: it fell back to the
  general path on all-ones padding, did not reduce Ir, and risked the
  per-function 128-basic-block compiler limit unless split into a new function
  (function-count budget is at the 512-function limit).
- **qpack_encoder_stream:** eviction (`dt_evict_to_fit`) and insert
  (`dt_add_entry`) remain the largest functions after unchecked access; the
  single-slot buffer pool removed append/pop vector work, and compact entries
  reduce copy/set lengths. Remaining cost is pin/unpin freelist traffic and
  per-entry state writes; the ratio is 1.88x (target >=1.80x).
- **data_stream:** the main event loop is ~72 Ir per 64 KiB chunk (from ~112);
  the remaining dependency chain is `str.pin`/`str.unpin` freelist traffic and
  the per-event scratch/queue state. The ratio is 2.02x (target >=1.80x).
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

## Reproducing

```sh
make check
make build
make oracle
./tests/run_tests.sh
make build-bench
ROUNDS=15 REPEATS=3 ./tests/bench/run_bench.sh
# Override the core for local experiments: BENCH_CPU=5 ...
```
