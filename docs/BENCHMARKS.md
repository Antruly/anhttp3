# anhttp3 Benchmark Report

## Environment and compiler flags

- Machine: Intel(R) Core(TM) Ultra 5 125H (Linux 6.14.0-37-generic, x86_64, 18 CPUs)
- clang: Ubuntu clang 18.1.3 (1ubuntu1); Python 3.14.9
- AnLang toolchain snapshot: `/home/zwy/projects/http3-refs/toolchain/anlangc` with stdlib `/home/zwy/projects/http3-refs/toolchain/std` (`anlangc 0.1.0`)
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

## Measurement protocol

- Pinned with `taskset -c 0`; `ROUNDS=15` alternating tool order per round, `REPEATS=3` passes = 45 samples per tool/workload.
- Each binary is warmed up once before the alternating rounds. Every sample is converted to ns per operation (for `data_stream`, ns per 16 MiB run).
- Table values are median / min ns per operation; ratio is `nghttp3_native / anhttp3_native` (>1 means anhttp3 is faster).
- Stage 1 target: every workload >= 1.20x nghttp3 native; Stage 2 target: >= 1.30x nghttp3 native.
- The host is a shared development machine (load average ~4-6, CPU frequency scaling active during the run); median/min are reported together and the min column shows the uncontended best case.

## Results (3 x 15 alternating rounds, taskset -c 0)

| Workload | nghttp3 -O3 ns | nghttp3 -O3 native ns | anhttp3 native ns | anhttp3 baseline ns | nghttp3_native / anhttp3 | Stage 1 (>=1.20x) | Stage 2 (>=1.30x) |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| qpack_decode_browser | 2483.3 / 2148.2 | 2474.9 / 2193.2 | 1886.0 / 1705.0 | 1776.3 / 1591.7 | 1.31x | pass | pass |
| qpack_decode_100 | 28017.5 / 23936.1 | 28355.5 / 25064.6 | 21894.4 / 19256.2 | 21129.6 / 18639.6 | 1.30x | pass | fail |
| qpack_encode_browser | 1318.6 / 1131.4 | 1290.5 / 1100.5 | 1161.7 / 1052.4 | 1291.2 / 1167.1 | 1.11x | fail | fail |
| qpack_encode_100 | 16738.5 / 14487.2 | 17294.2 / 15110.7 | 11830.4 / 10741.3 | 13129.8 / 11657.9 | 1.46x | pass | pass |
| huffman_decode | 22085.4 / 19325.6 | 22130.5 / 18980.5 | 18145.1 / 16110.2 | 16439.5 / 14574.8 | 1.22x | pass | fail |
| qpack_blocked_stream | 943.7 / 830.1 | 939.5 / 807.1 | 397.0 / 348.5 | 386.4 / 347.6 | 2.37x | pass | pass |
| qpack_encoder_stream | 11027.0 / 9085.5 | 10772.8 / 9519.7 | 8452.4 / 7432.1 | 8405.9 / 7515.1 | 1.27x | pass | fail |
| frame_parse_stream | 12723.0 / 10821.3 | 13357.7 / 11538.2 | 10823.0 / 9662.2 | 10869.8 / 9613.5 | 1.23x | pass | fail |
| request_stream | 1159.6 / 992.2 | 1161.8 / 998.1 | 702.8 / 633.5 | 703.6 / 630.2 | 1.65x | pass | pass |
| data_stream | 12139.2 / 9758.2 | 12361.5 / 10232.8 | 11289.0 / 9086.0 | 10888.0 / 9184.0 | 1.10x | fail | fail |

- **Stage 1:** 8 / 10 workloads pass; `qpack_encode_browser` (1.11x) and `data_stream` (1.10x) remain below 1.20x.
- **Stage 2:** 4 / 10 workloads pass (`qpack_decode_browser` 1.31x, `qpack_encode_100` 1.46x, `qpack_blocked_stream` 2.37x, `request_stream` 1.65x); the others are below 1.30x.
- **Peak RSS (median over runs):** nghttp3 -O3 17.8 MiB, nghttp3 native 17.7 MiB, anhttp3 native 37.1 MiB, anhttp3 baseline 37.1 MiB.
- **data_stream dispatch rate (bytes/ns = GB/s, median):** nghttp3 -O3 1382.1, nghttp3 native 1357.2, anhttp3 native 1486.2, anhttp3 baseline 1540.9.

## Interpretation and remaining gaps

- **RSS gap (37.1 vs 17.7 MiB):** the AnLang runtime currently has a process-lifetime string arena: strings returned by `huffman_decode`/`qpack_dec_decode_section`/`qpack_enc_encode` and retained by the benchmark loop accumulate until process exit. In addition `data_stream` allocates a 16 MiB frame string in both harnesses. nghttp3 frees per-iteration buffers via `nghttp3_rcbuf_decref`/static stack buffers. Stage 2's memory target is therefore not met; an explicit buffer-reuse API and/or runtime string reclamation would be needed.
- **qpack_encode_browser (1.11x):** the Huffman bit-pack loop is the largest cost (~half of encoder instructions in callgrind on a mixed browser/100 microbenchmark: ~76M instructions over 75k encoded fields, ~1,018 instr/field). Each 4-byte output flush costs ~28 instructions because AnLang's `bytes` API exposes only capacity-checked `append_u8/append2_u8` (no unchecked 4/8-byte store), and the encoder must also perform static-name lookup and dynamic-table checks. Prefix-length pre-passes were removed by encoding through a placeholder and writing the prefix in place. Closing the remaining ~8% gap needs tighter byte-output primitives or a cache of per-name static lookups.
- **data_stream (1.10x):** measures event production plus a minimal event consumer (`h3_event_count/type/data/pop`) because anhttp3's public output is an event queue with pinned slice views, while the nghttp3 benchmark consumes data through direct callbacks. Callgrind on a 256-chunk `data_stream` microbenchmark attributes ~149 instructions/chunk to `h3_recv_stream_full` (including inlined DATA fast path and inline event append) and ~102 instructions/chunk to the drain loop. Event records are stored directly in the connection vector, spans/kv clearing is deferred, and remaining lengths use 32-bit fast paths; further gains require cheaper header/handle access primitives or a caller-visible callback path.
- **frame_parse_stream (1.23x):** passes Stage 1; the same event path as `data_stream` applies, with 200 DATA events plus 200 ignored unknown frames per connection. Stage 2 would require cheaper per-frame state updates and event consumption.
- **huffman_decode (1.22x):** passes Stage 1; Stage 2 is limited by the 12-bit table load and output append bounds checks (~20-30 instructions per symbol pair).
- **qpack_decode_100 (1.30x) / qpack_encoder_stream (1.27x):** near the Stage 2 boundary under host noise; direct-to-body decoding and fused field parsing are the main contributors.
- **valk:** no valk compiler/build system is present in the workspace snapshot (`http3-refs/valk` contains only `lib/` and `tests/` sources), so `bench_valk` could not be built; no valk numbers are claimed. Its framing and QPACK sources were used as a design reference (see `docs/COMPLIANCE.md`).

## Reproducing

```sh
make build-bench
ROUNDS=15 REPEATS=3 ./tests/bench/run_bench.sh
# Override the core for local experiments: BENCH_CPU=5 ...
```
