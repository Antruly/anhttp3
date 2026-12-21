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
NGHTTP3_GEN_INC ?= $(NGHTTP3_DIR)/build-ng/lib/includes
VSI ?= $(CURDIR)/scripts/clang_o3.sh
export ANLANG_CLANG ?= $(VSI)

CPU ?= native
BUILD := build
LIBSRC := src/capi.anl $(wildcard src/*.anl) include/anhttp3.h

.PHONY: all prepare check build build-baseline test diff-test split-test oracle bench lib capi-smoke capi-test bench-capi clean

all: build

prepare:
	@mkdir -p $(BUILD)

check:
	$(ANLANGC) check src/main.anl
	$(ANLANGC) check src/capi.anl
	$(ANLANGC) check tests/qpack_test.anl
	$(ANLANGC) check tests/frame_test.anl
	$(ANLANGC) check tests/conn_test.anl
	$(ANLANGC) check tests/ctest.anl
	$(ANLANGC) check tests/qtest.anl
	$(ANLANGC) check tests/lifecycle_test.anl
	$(ANLANGC) check tests/bench/bench_anhttp3.anl

build: prepare
	$(ANLANGC) build --cpu $(CPU) src/main.anl -o $(BUILD)/anhttp3
	$(ANLANGC) build --cpu $(CPU) tests/cli_conn.anl -o $(BUILD)/anhttp3_conn
	$(ANLANGC) build --cpu $(CPU) tests/qpack_test.anl -o $(BUILD)/qpack_test
	$(ANLANGC) build --cpu $(CPU) tests/frame_test.anl -o $(BUILD)/frame_test
	$(ANLANGC) build --cpu $(CPU) tests/conn_test.anl -o $(BUILD)/conn_test
	$(ANLANGC) build --cpu $(CPU) tests/ctest.anl -o $(BUILD)/ctest
	$(ANLANGC) build --cpu $(CPU) tests/qtest.anl -o $(BUILD)/qtest
	$(ANLANGC) build --cpu $(CPU) tests/lifecycle_test.anl -o $(BUILD)/lifecycle_test

lib: $(BUILD)/libanhttp3.so

$(BUILD)/libanhttp3.so: $(LIBSRC) | prepare
	$(ANLANGC) build --shared --cpu $(CPU) src/capi.anl -o $@

capi-smoke: lib
	python3 tests/capi_smoke.py

capi-test: capi-smoke
	@if command -v $(CC) >/dev/null 2>&1; then \
		$(CC) -std=c11 -O2 -Wall -Wextra -Werror -Iinclude tests/capi_c_smoke.c \
			-L$(BUILD) -lanhttp3 -Wl,-rpath,'$$ORIGIN' -o $(BUILD)/capi_c_smoke && \
		./$(BUILD)/capi_c_smoke; \
	else \
		echo "capi-test: C compiler '$(CC)' not found; skipped C smoke"; \
	fi

bench-capi: lib prepare
	@[ -s tests/bench/bench_data.bin ] || python3 tests/bench/gen_data.py
	$(CC) $(BENCH_CFLAGS) -g -Iinclude tests/bench/bench_capi.c \
		-L$(BUILD) -lanhttp3 -Wl,-rpath,'$$ORIGIN' -o $(BUILD)/bench_capi
	python3 tests/bench/run_capi_bench.py

build-baseline: prepare
	$(ANLANGC) build --cpu baseline src/main.anl -o $(BUILD)/anhttp3_baseline

oracle: prepare
	@if [ -f "$(NGHTTP3_LIB)" ]; then \
	  $(CC) -O2 -I$(NGHTTP3_INC) -I$(NGHTTP3_GEN_INC) tests/diff/h3_oracle.c $(NGHTTP3_LIB) -o $(BUILD)/h3_oracle; \
	else echo "oracle: skipped (libnghttp3.a not found at $(NGHTTP3_LIB))"; fi

test: build oracle
	./tests/run_tests.sh

diff-test: build oracle
	./tests/diff_test.sh

split-test: build
	./tests/split_test.sh

build-bench: prepare
	@if [ -f "$(NGHTTP3_LIB)" ]; then \
	  $(CC) $(BENCH_CFLAGS) -I$(NGHTTP3_INC) -I$(NGHTTP3_GEN_INC) tests/bench/bench_nghttp3.c $(NGHTTP3_LIB) -o $(BUILD)/bench_nghttp3 -lm; \
	  $(CC) $(BENCH_NATIVE) -I$(NGHTTP3_INC) -I$(NGHTTP3_GEN_INC) tests/bench/bench_nghttp3.c $(NGHTTP3_LIB) -o $(BUILD)/bench_nghttp3_native -lm; \
	else echo "build-bench: skipped nghttp3 (lib not found)"; fi
	$(ANLANGC) build --cpu native tests/bench/bench_anhttp3.anl -o $(BUILD)/bench_anhttp3
	$(ANLANGC) build --cpu baseline tests/bench/bench_anhttp3.anl -o $(BUILD)/bench_anhttp3_baseline

bench: build build-bench
	./tests/bench/run_bench.sh

clean:
	rm -rf $(BUILD) tests/diff/target tests/bench/target
