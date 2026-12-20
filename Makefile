ANLANGC ?= /home/zwy/projects/http3-refs/toolchain/anlangc
ANLANG_STD ?= /home/zwy/projects/http3-refs/toolchain/std
ANLANG_INCLUDE_PATH := $(ANLANG_STD)
export ANLANG_INCLUDE_PATH

CC ?= clang
CFLAGS ?= -O2
BENCH_CFLAGS ?= -O3
BENCH_NATIVE ?= -O3 -march=native
NGHTTP3_DIR ?= /home/zwy/projects/http3-refs/nghttp3
NGHTTP3_INC ?= $(NGHTTP3_DIR)/lib/includes
NGHTTP3_LIB ?= $(NGHTTP3_DIR)/build-ng/lib/libnghttp3.a
VSI ?= $(CURDIR)/scripts/clang_o3.sh
export ANLANG_CLANG ?= $(VSI)

CPU ?= native
BUILD := build

.PHONY: all prepare check build build-baseline test diff-test split-test oracle bench clean

all: build

prepare:
	@mkdir -p $(BUILD)

check:
	$(ANLANGC) check src/main.anl
	$(ANLANGC) check tests/logic_test.anl
	@if [ -f tests/bench/bench_anhttp3.anl ]; then $(ANLANGC) check tests/bench/bench_anhttp3.anl; fi

build: prepare
	$(ANLANGC) build --cpu $(CPU) src/main.anl -o $(BUILD)/anhttp3
	@if [ -f tests/logic_test.anl ]; then $(ANLANGC) build --cpu $(CPU) tests/logic_test.anl -o $(BUILD)/logic_test; fi

build-baseline: prepare
	$(ANLANGC) build --cpu baseline src/main.anl -o $(BUILD)/anhttp3_baseline

oracle: prepare
	@if [ -f "$(NGHTTP3_LIB)" ]; then \
	  $(CC) -O2 -I$(NGHTTP3_INC) tests/diff/h3_oracle.c $(NGHTTP3_LIB) -o $(BUILD)/h3_oracle; \
	else echo "oracle: skipped (libnghttp3.a not found at $(NGHTTP3_LIB))"; fi

test: build
	./tests/run_tests.sh

diff-test: build oracle
	./tests/diff_test.sh

split-test: build
	./tests/split_test.sh

build-bench: prepare
	@if [ -f "$(NGHTTP3_LIB)" ]; then \
	  $(CC) $(BENCH_CFLAGS) -I$(NGHTTP3_INC) tests/bench/bench_nghttp3.c $(NGHTTP3_LIB) -o $(BUILD)/bench_nghttp3 -lm; \
	  $(CC) $(BENCH_NATIVE) -I$(NGHTTP3_INC) tests/bench/bench_nghttp3.c $(NGHTTP3_LIB) -o $(BUILD)/bench_nghttp3_native -lm; \
	else echo "build-bench: skipped nghttp3 (lib not found)"; fi
	$(ANLANGC) build --cpu native tests/bench/bench_anhttp3.anl -o $(BUILD)/bench_anhttp3
	$(ANLANGC) build --cpu baseline tests/bench/bench_anhttp3.anl -o $(BUILD)/bench_anhttp3_baseline

bench: build build-bench
	./tests/bench/run_bench.sh

clean:
	rm -rf $(BUILD) tests/diff/target tests/bench/target
