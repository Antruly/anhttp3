# Contributing to anhttp3

anhttp3 welcomes focused bug fixes, RFC 9114 / RFC 9204 correctness tests,
compliance vector additions, documentation improvements, and performance work
that keeps the sans-IO HTTP/3 and QPACK semantics unchanged. For changes to the
public API, error classification, or benchmark methodology, open an issue or
design discussion first so the direction is agreed before the code.

anhttp3 follows the same AI-first, human-gate model as the AnLang repositories:
agents are first-class tools, but a human owner is responsible for every change
and its validation evidence.

## Development setup

Requirements:

- the AnLang toolchain (`anlangc` plus the standard library), typically from
  the workspace snapshot under `http3-refs/toolchain/` or a checkout of
  [Antruly/AnLangCode](https://github.com/Antruly/AnLangCode) with its `anlang`
  submodule;
- `clang` and GNU Make;
- Python 3 for the test harnesses;
- optional: nghttp3 1.21.0-DEV sources and a built `libnghttp3.a` for the
  differential oracle and the nghttp3 benchmark columns.

The Makefile accepts overrides:

```sh
make ANLANGC=/path/to/anlangc ANLANG_STD=/path/to/std check
make ANLANGC=/path/to/anlangc ANLANG_STD=/path/to/std build
./tests/run_tests.sh
make oracle diff-test
make bench NGHTTP3_DIR=/path/to/nghttp3
```

Common checks:

```sh
make check                 # anlangc check on src/main.anl, tests, bench
make build                 # build/anhttp3, build/anhttp3_conn and tests
./tests/run_tests.sh       # AnLang tests, nghttp3 diff, split-invariance
make diff-test             # nghttp3 oracle differential only
make split-test            # split-invariance tests only
make bench                 # four-column alternating benchmark
```

The differential oracle is a small C program,
[`tests/diff/h3_oracle.c`](tests/diff/h3_oracle.c), linked against a locally
built nghttp3 static library. If `libnghttp3.a` is unavailable, `make oracle`
prints a skip and `tests/run_tests.sh` skips the oracle-backed diff suites while
still running the AnLang tests and split-invariance suite. Record skips honestly.

## Reporting issues

Include the actual result, the shortest reproduction (the HTTP/3 stream bytes or
QPACK field section / encoder-stream / decoder-stream bytes, plus the relevant
call sequence), the AnLang compiler version (`anlangc --version`),
OS/architecture, clang version, and any relevant `qpack_result`, `encode_result`
or `h3_recv_result` fields. For compliance differences, state which baseline
(RFC 9114 / RFC 9204 / nghttp3 1.21.0-DEV semantics) you compared against and
include the exact input bytes.

Never claim that a test or benchmark ran if it did not; paste commands and
observed output, and explicitly mark skipped checks.

## Pull request rules

- One topic per PR. Keep commit subjects imperative and under about 72
  characters.
- Commit subjects and PR titles use Conventional Commits:
  `type(scope): imperative outcome`, for example
  `fix(qpack): reject capacity updates above the peer limit`.
  Allowed types: `feat`, `fix`, `docs`, `refactor`, `perf`, `test`, `build`,
  `ci`, `chore`, `revert`.
- Do not add assistant or tool names as co-authors in commits, PR bodies or
  documentation. Sign commits with your own identity.
- Do not weaken or delete a test to make a change pass. New behavior needs a
  regression test; changed expected vectors must be justified against RFC 9114,
  RFC 9204, or a documented compliance category.
- Update `docs/COMPLIANCE.md` and `tests/compliance.py` together when adding a
  new nghttp3 whitelist category; every difference must remain classified.
- Update `docs/BENCHMARKS.md` and the benchmark tables in `README.md` /
  `README.zh-CN.md` when performance numbers or the benchmark protocol change.
  Lists and counts in the READMEs and docs must stay in sync with the tests.
- Do not commit build outputs, caches, reference checkouts, or local absolute
  paths outside the documented Makefile defaults.

## Validation expectations

Before requesting review, run the checks that cover your change and record the
observed results. In particular:

- codec/state-machine changes: `make check build` and `./tests/run_tests.sh`;
- compliance tests: `make diff-test` when `libnghttp3.a` is available;
- performance changes: `make bench` with the 3×15-round setting documented in
  `docs/BENCHMARKS.md`, plus repeatable instruction-count evidence (callgrind or
  equivalent) if claiming a speedup.

The reference directories (`http3-refs/`, `AnLangCode/`, `anlang-fm/`) are
read-only inputs. Do not modify the compiler or the reference implementations to
make a test pass; report missing compiler primitives in the performance notes
instead.

## AI contribution policy

- AI tools are allowed for code, tests, docs and review passes.
- A human owner must review the final diff, understand the change and edge
  cases, and be able to explain the validation evidence and remaining gaps.
- Agents act within the operator's authorization and never attest to human
  review or hide skipped checks. Disclose substantial AI assistance in the PR
  body so reviewers know how to read the evidence.
- The human owner remains accountable for the complete change.

## Licensing

By contributing, you agree that your contribution is licensed under the
project's [MIT License](LICENSE) and that you have the right to submit it,
including AI-assisted content you are responsible for. Development-only
references (nghttp3, valk, AnLangCode) remain under their upstream licences and
are not redistributed here; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
