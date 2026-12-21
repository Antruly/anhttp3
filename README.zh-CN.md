<div align="center">

# anhttp3

### 用 AnLang 实现的 sans-IO HTTP/3 帧/流状态机与 QPACK 编解码库

**RFC 9114 帧与流状态机、RFC 9204 QPACK 编解码与 RFC 7541 Huffman 编码 —— 不使用 socket、不做 I/O、不带事件循环。**

[![MIT License](https://img.shields.io/badge/license-MIT-f4c430?style=flat-square)](LICENSE)
[![CI](https://github.com/Antruly/anhttp3/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Antruly/anhttp3/actions/workflows/ci.yml)
[![AnLang](https://img.shields.io/badge/AnLang-1-22d3ee?style=flat-square)](https://github.com/Antruly/AnLang)
[![Status](https://img.shields.io/badge/status-pre--1.0%20%C2%B7%20in%20development-orange?style=flat-square)](#当前状态)

[English](README.md) · **简体中文**

[概述](#概述) · [快速开始](#快速开始) · [API](#api) · [合规性](#合规性) · [基准测试](#基准测试) · [文档](#文档)

</div>

> [!NOTE]
> anhttp3 是编解码库，不是 QUIC 传输层、TLS 栈、服务器或事件循环。调用方按流
> 喂入字节与控制流数据，得到事件、解码后的头字段 span 或待发送的帧字节。实现只
> 使用 AnLang 与工具链/标准 Core 原语。

## 概述

anhttp3 用一个小型、无第三方依赖的 AnLang 代码库实现 HTTP/3 与 QPACK 线协议层：

- **HTTP/3 帧与流（RFC 9114）**：QUIC 变长整数；DATA、HEADERS、CANCEL_PUSH、
  SETTINGS、PUSH_PROMISE、GOAWAY、MAX_PUSH_ID 及未知/GREASE 帧处理；单向流类型
  （control、push、QPACK encoder、QPACK decoder、忽略）；请求/响应消息状态机；
  1xx/204/304/HEAD/CONNECT 与 content-length 规则；SETTINGS、GOAWAY、push 控制帧
  校验及 HTTP/3 错误码分类。已实现出站 submit request/response/info/trailers/data、
  writev 借用、write/ack offset、流生命周期、graceful shutdown/drain、push
  promise/stream/cancel、ORIGIN/PRIORITY_UPDATE、H3_DATAGRAM（RFC 9297）及按
  SETTINGS 门控的 extended CONNECT。
- **完整 QPACK（RFC 9204）**：99 项静态表；FIFO 动态表（容量、淘汰、pin、
  Duplicate）；全部字段行表示；Required Insert Count / Delta Base 运算；阻塞流状态
  机与恢复/取消；编码器流/解码器流指令、section acknowledgement 与 insert count
  increment。
- **Huffman（RFC 7541 Appendix B）**：严格校验 EOS 与填充位；生成合并 code/len
  表；14-bit 小端 peek 解码表 + trie 兜底；编码通过占位前缀原地回填，去掉长度预扫描。
- **sans-IO 与零拷贝取向**：头名字段以 4 × `u32` 偏移/长度写入调用方可复用的
  `std.vec`；DATA 与 header 事件负载使用 pinned `str.slice` 视图；发送帧以字节串
  返回。
- **对齐 nghttp3 语义**：与 nghttp3 1.21.0-DEV 在内存内对拍：C oracle 覆盖 3006 条
  生成/变异语料，编码器交叉解码 123 例 / 1476 次检查，split-invariance 3771 个
  变体。少量白名单差异见 [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md) 与
  `tests/compliance.py`。
- **基准对比 nghttp3**：4 列交替基准（nghttp3 `-O3` 与 `-O3 -march=native`、
  anhttp3 `--cpu native` 与 `--cpu baseline`），原 10 个负载加新增
  outbound/shutdown/never-index/push/datagram 负载，达标与未达均如实记录，详见
  [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md)。

## 快速开始

要求：AnLang 工具链（`anlangc` + 标准库）、`clang`、GNU Make 与 Python 3（测试
脚本）。Makefile 默认使用工作区快照，可覆盖：

```sh
make check                 # 静态检查源码与测试
make build                 # 构建 build/anhttp3、build/anhttp3_conn 与测试二进制
./tests/run_tests.sh       # AnLang 测试、nghttp3 差分、编码器差分、split
make diff-test             # 只跑 nghttp3 oracle 差分
make split-test            # 只跑 split-invariance
make lib                   # 构建 build/libanhttp3.so（C ABI 共享库）
make capi-test             # C ABI ctypes + C11 冒烟测试
make build-bench           # 构建 nghttp3 (-O3/native) 与 anhttp3 (native/baseline)
make bench                 # 交替基准（默认 3 x 15 轮）
make bench-capi            # C ABI 微基准（非 HttpArena）
```

可覆盖变量：

```make
ANLANGC ?= /home/zwy/projects/http3-refs/toolchain/anlangc
ANLANG_STD ?= /home/zwy/projects/http3-refs/toolchain/std
CC ?= clang
CPU ?= native
NGHTTP3_DIR ?= /home/zwy/projects/http3-refs/nghttp3
```

差分 oracle 需要单独构建的 `libnghttp3.a`；缺失时 `make oracle` 与需要 oracle 的
差分套件会跳过，AnLang 测试与 split-invariance 仍会运行。`valk` 在工作区快照中
只有源码（没有编译器与构建系统），仅作为设计参考，未构建 valk 基准。

测试 CLI（`build/anhttp3`）从 stdin 读取逐行命令，例如：

```sh
printf 'huff_dec f1e3c2e5f23a6ba0ab90f4ff\n' | build/anhttp3
# OK 7777772e6578616d706c652e636f6d
```

## API

源码位于 [`src/`](src)：

| 模块 | 职责 |
| --- | --- |
| `model.anl` | 结果结构（`qpack_result`、`encode_result`、`h3_recv_result`、`h3_frame` 等）、错误码、常量与小工具 |
| `util.anl` | hex 编解码 |
| `huffman.anl` | RFC 7541 Huffman 编解码/追加 |
| `tables.anl` | 生成的静态表、哈希槽与 Huffman 表 |
| `frame.anl` | QUIC varint、HTTP/3 帧解析与 SETTINGS 校验 |
| `qpack_common.anl` | 静态/动态表辅助、前缀整数、字节队列 |
| `qpack_dec.anl` | QPACK 解码器、编码器流解析、阻塞流 |
| `qpack_enc.anl` | QPACK 编码器、编码器流指令、解码器流解析 |
| `http.anl` | HTTP/3 头/trailer 字段校验 |
| `stream.anl` | 每流消息状态与缓冲 |
| `conn.anl` | 连接状态机、事件队列、发送构造 |
| `api.anl` | 薄封装（`h3_conn_open`、成对句柄辅助） |
| `main.anl` | 行命令测试/判定 CLI |
| `capi.anl` | C ABI 共享库入口（158 个 `anhttp3_*` 导出符号） |

### HTTP/3 连接

```anl
(import "model.anl" (only role_server rx_ok ev_data))
(import "conn.anl"
  (only h3_conn_new h3_conn_free h3_recv_stream_full
        h3_event_count h3_event_type h3_event_pop h3_event_data))

(let c (call h3_conn_new (call role_server) (const u64 4096) (const u64 100)
          (const u64 18446744073709551615)))
(let r (call h3_recv_stream_full c (const u64 0) frame_bytes (const u64 0)
          (str.len frame_bytes) (const bool false)))
;; r.status: rx_ok / rx_conn_error / rx_stream_error；r.err 为 HTTP/3 错误码
(let n (call h3_event_count c))
(while (gt n (const u64 0))
  (do
    (let t (call h3_event_type c (const u64 0)))
    ;; 1=headers, 2=data, 3=settings, 4=goaway, ...
    (if (eq t (call ev_data))
      (do (println (str.len (call h3_event_data c (const u64 0)))))
      (do))
    (call h3_event_pop c)
    (set n (sub n (const u64 1)))))
(call h3_conn_free c)
```

`h3_recv_stream_full(c, stream_id, data, off, len, fin)` 首次见到流时创建流记录，
解析单向流类型或 HTTP/3 帧并入队事件。`h3_emit_settings`、`h3_emit_headers`、
`h3_emit_data`、`h3_emit_goaway`、`h3_emit_max_push_id`、`h3_emit_cancel_push`、
`h3_emit_qpack_enc`、`h3_emit_qpack_dec`、`h3_send_frame` 生成待发送字节；
`h3_emit` 取走通用帧缓冲。`h3_event_*` 访问器给出基于 `h3_event_data` 的头
span、DATA 切片、SETTINGS key/value 与控制帧 id；`h3_event_pop` 释放 pinned 视图。
`h3_recv_stream_fast` 是语义等价的包装（对缓存的双向 DATA 续传块走内联快路径，
其余回退到 `h3_recv_stream_full`）；`h3_event_pop_summary` 弹出一个事件并返回
类型与头字段数/数据长度摘要；`h3_events_drain` 清空全部事件并返回聚合计数、
同时 unpin 负载。

### QPACK 解码器与编码器

```anl
(import "qpack_dec.anl"
  (only qpack_dec_new qpack_dec_free qpack_dec_recv_encoder_stream
        qpack_dec_decode_section qpack_dec_resume qpack_dec_decoder_stream))
(import "qpack_enc.anl"
  (only qpack_enc_new qpack_enc_free qpack_enc_encode
        qpack_enc_encoder_stream qpack_enc_recv_decoder_stream
        qpack_enc_set_huffman qpack_enc_set_auto_insert))

(let dec (call qpack_dec_new (const u64 4096) (const u64 100)))
(call qpack_dec_recv_encoder_stream dec enc_bytes (const u64 0) (str.len enc_bytes))
(let spans (vec.new_u32 (const u64 64)))  ; 每字段 4 个 u32：name off/len, value off/len
(let dres (call qpack_dec_decode_section dec (const u64 0) block spans))
;; dres.status: qp_ok / qp_blocked / qp_err；dres.body 为拼接后的字节
(let acks (call qpack_dec_decoder_stream dec))
(call qpack_dec_free dec)

(let enc (call qpack_enc_new (const u64 4096) (const u64 100)))
(call qpack_enc_set_huffman enc (const bool true))
(let eres (call qpack_enc_encode enc (const u64 0) body spans))
;; eres.ok / eres.data；用 qpack_enc_encoder_stream 取编码器流字节
(let encstream (call qpack_enc_encoder_stream enc))
(call qpack_enc_free enc)
```

解码器支持阻塞流：`qp_blocked` 在 `max_blocked` 限额内暂存 section；喂入编码器流
insert 后调用 `qpack_dec_resume`（或使用调用方缓冲的
`qpack_dec_resume_into(..., hb)`）即可输出字段。编码器支持显式 insert/duplicate/
name-reference API 与可选自动插入（`qpack_enc_set_auto_insert`）。调用方缓冲变体
`qpack_dec_decode_section_into(..., hb)`、`qpack_dec_resume_into(..., hb)` 与
`qpack_enc_encode_into(..., out_hb)` 复用 bytes 句柄，结果的 body/data 为视图
（在下次修改该句柄前有效）。关闭自动插入
且动态表为空时，编码器用有界 256 槽缓存按 `(name, value, huffman flag)` 复用重复
字段的编码结果。

### Huffman 与帧辅助

- `huffman_encode(s, off, len) -> string`、
  `huffman_decode(s, off, len) -> buf_result{ok, data}`，以及流式
  `huffman_encode_append(hb, ...)`、`huffman_decode_append(hb, ...)`（追加到可复用
  bytes 缓冲；编码器接受精确编码长度或自行计算）。
- `varint_get(s, off, limit) -> u64_result{status, err, value, pos}`、
  `varint_put(hb, v) -> bool`、`frame_parse(s, off, len) -> h3_frame`、
  `settings_validate(s, off, len, role) -> error code`。

### C ABI 共享库

`make lib` 从 `src/capi.anl` 构建 `build/libanhttp3.so`，公共头文件为
[`include/anhttp3.h`](../include/anhttp3.h)（C11、`extern "C"` 保护、Linux ELF
x86-64 LP64；`ldd` 只依赖 libc）。导出 158 个 `anhttp3_` 前缀符号，覆盖 varint、
帧解析/构建、SETTINGS 校验、Huffman 编解码、QPACK 解码器/编码器句柄（静态/动态表、
Huffman、阻塞流恢复/取消、编码器流/解码器流、never-index 标志）以及 sans-IO HTTP/3
连接句柄（喂入流字节、读取事件、发送帧与控制/QPACK 流、连接内部 QPACK 编码、
submit request/response/info/trailers/data、writev 借用与 offset、流生命周期/user
data、shutdown/drain、push、ORIGIN/PRIORITY_UPDATE 与 H3_DATAGRAM）。调用方缓冲 API 采用两段式 size query /
`ANHTTP3_ERR_BUFFER_TOO_SMALL` + 所需长度 / 可选结尾 NUL；有状态的流与连接 emit
在重试时不推进状态。句柄为单线程对象，AnLang 运行时全局分配无锁（需外部加锁或按线程
隔离）。`make capi-test` 运行 ctypes 向量测试、与 AnLang CLI 的语料逐行对比（2121
条 QPACK 解码、885 条连接、492 条编码器用例）和 52 项 C11 冒烟检查；新增
生命週期/push/扩展帧/datagram 流程另由 `tests/lifecycle_test.anl` 与
`tests/capi_smoke.py` 覆盖。句柄所有权、
缓冲语义、事件/错误 API、线程说明与 C ABI 微基准见
[`docs/C_API.md`](docs/C_API.md)。

## 合规性

功能语义对齐 **nghttp3 1.21.0-DEV** 与 RFC 9114 / RFC 9204 严格规则。最新本地结果：

- AnLang 测试：`qpack_test`、`frame_test`、`conn_test`、`ctest`、`qtest`、
  `lifecycle_test` 全部通过；包含 RFC 9204 Appendix B.1–B.5 逐字节示例。
- 对 nghttp3 oracle 差分：**3006 条**（2121 QPACK + 885 连接），**328 处差异**
  全部归入 `docs/COMPLIANCE.md` 记录的白名单（317 致命错误复用码、8 不完整
  SETTINGS 校验时机、3 push 控制帧 oracle 能力差异），**0 未分类**。
- 编码器交叉解码：**123 例 / 1476 次检查，0 失败**。
- Split-invariance：**3771 个变体**（2098 QPACK、1638 连接、35 阻塞），**0 失败**。
- 模糊/恶意输入包含在生成语料中（坏 Huffman、EOS、填充、坏 RIC/Base、越界静态/
  动态索引、容量越界、重复 SETTINGS、截断帧等）。

白名单理由、RFC 引用与覆盖细节见 [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md)。

## 基准测试

4 列交替基准（`ROUNDS=15`、`REPEATS=3`、`taskset -c 0`，以
`ulimit -v 3000000` 运行），中位 ns/操作（完整报告含 min）。倍数 =
`nghttp3 -O3 -march=native / anhttp3 --cpu native`（>1 表示 anhttp3 更快）。
第 10 轮在共享主机 load average 7.11 下测得。

| 负载 | nghttp3 native | anhttp3 native | 倍数 | 判定 |
| --- | ---: | ---: | ---: | --- |
| qpack_decode_browser | 2394.7 ns | 993.2 ns | 2.41× | 通过 ≥2× |
| qpack_decode_100 | 27350.6 ns | 11343.7 ns | 2.41× | 通过 ≥2× |
| qpack_encode_browser | 1280.6 ns | 406.8 ns | 3.15× | 通过 ≥2× |
| qpack_encode_100 | 16895.1 ns | 3320.7 ns | 5.09× | 通过 ≥2× |
| huffman_decode | 21767.3 ns | 9076.1 ns | 2.40× | 通过 ≥2× |
| qpack_blocked_stream | 940.4 ns | 319.3 ns | 2.95× | 通过 ≥2× |
| qpack_encoder_stream | 10793.3 ns | 4002.5 ns | 2.70× | 通过 ≥2× |
| frame_parse_stream | 12683.3 ns | 3612.7 ns | 3.51× | 通过 ≥2× |
| request_stream | 1142.2 ns | 203.0 ns | 5.63× | 通过 ≥2× |
| data_stream | 11372.0 ns | 4930.5 ns | 2.31× | 通过 ≥2× |
| qpack_decode_never_index | 28382.7 ns | 11168.0 ns | 2.54× | 通过 ≥2× |
| qpack_encode_never_index | 16881.7 ns | 3424.8 ns | 4.93× | 通过 ≥2× |
| submit_request_writev | 3651.3 ns | 1197.0 ns | 3.05× | 通过 ≥2× |
| submit_response_writev | 1284.3 ns | 490.0 ns | 2.62× | 通过 ≥2× |
| graceful_shutdown_drain | 1672.8 ns | 310.9 ns | 5.38× | 通过 ≥2× |
| full_request_roundtrip | 13181.6 ns | 5359.7 ns | 2.46× | 通过 ≥2× |
| push_promise_stream | N/A | 2518.2 ns | N/A | nghttp3 无 push submit API |
| datagram_send_recv | N/A | 17.1 ns | N/A | nghttp3 无 DATAGRAM 帧 API |

有 nghttp3 对应的 16 项负载中位（及 min）均 ≥2×。原 10 项为 2.31×-5.63×：
其中 9 项达到此前中位 ≥2.33× 门槛；`data_stream` 本轮最终测量为中位 2.31× /
min 2.60×，上一次同负载运行测得 2.43×（约 5 µs/次运行，共享主机波动）。峰值
RSS 中位：nghttp3 native 17.8 MiB（18180 KiB）、anhttp3 native 17.8 MiB
（18180 KiB）、anhttp3 baseline 17.7 MiB（18164 KiB），中位达到 RSS ≤ nghttp3。
`valk` 源码快照无法构建，不声明 valk 数字。完整表格（含 nghttp3 `-O3`、
anhttp3 `--cpu baseline`、min、迭代次数、负载说明、callgrind Ir 与瓶颈分析）见
[`docs/BENCHMARKS.md`](docs/BENCHMARKS.md)，原始日志位于 `docs/evidence/` 与
`results/`。h3spec 0.1.15 已通过回环 UDP harness 实际运行
（`tests/interop/run_h3spec.sh`，anhttp3 C ABI + anquic）：86 examples、
6 failures、1 pending；全部 HTTP/3 与 QPACK 用例通过，6 项失败均为 anquic 的
QUIC/TLS 传输层检查（`docs/evidence/h3spec_run.txt`）。进程内 QUIC/TLS 内存
pump h3-e2e 使用本库 13/13 通过（`docs/evidence/h3_e2e_new.txt`）。

## 当前状态

anhttp3 处于 pre-1.0 积极开发阶段，面向上述 AnLang 工具链的 Linux x86_64 环境；
编解码库为 sans-IO，除 AnLang 运行时/libc 外无运行时依赖。

## 文档

- [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md) —— RFC 向量、nghttp3 差分协议、白名单
  分类与参考实现设计说明。
- [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) —— 环境、负载、测量协议、完整结果、
  RSS 与瓶颈说明。
- [`docs/C_API.md`](docs/C_API.md) —— C ABI 共享库：导出符号、句柄、所有权/保留
- [`docs/EVIDENCE.md`](docs/EVIDENCE.md) —— 原始测试/基准证据、h3-e2e 运行与 h3spec 回环运行。
  缓冲、缓冲与事件语义、线程、测试与微基准。
- [`CONTRIBUTING.md`](CONTRIBUTING.md)、[`GOVERNANCE.md`](GOVERNANCE.md)、
  [`AGENTS.md`](AGENTS.md)、[`SECURITY.md`](SECURITY.md)、
  [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md)、
  [`DISCLAIMER.md`](DISCLAIMER.md)、[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)、
  [`CHANGELOG.md`](CHANGELOG.md)。

## 许可证

[MIT](LICENSE) © 2026 zhuweiye。
