#!/usr/bin/env python3
"""C ABI microbenchmark driver for libanhttp3 (not an HttpArena result).

Runs build/bench_capi over the shared tests/bench/bench_data.bin payloads,
reports median/min ns per operation and, when valgrind/callgrind is
available, Callgrind Ir per operation measured inside each workload helper.
"""
import csv
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BENCH = os.environ.get("BENCH_CAPI", os.path.join(ROOT, "build", "bench_capi"))
DATA = os.path.join(ROOT, "tests", "bench", "bench_data.bin")

# workload output name -> (callgrind toggle function, default iterations)
WORKLOADS = [
    ("qpack_decode_browser", "bench_qpack_decode_browser", 4000),
    ("qpack_decode_100", "bench_qpack_decode_100", 400),
    ("qpack_decode_100_copy", "bench_qpack_decode_100_copy", 400),
    ("qpack_encode_100", "bench_qpack_encode_100", 400),
    ("qpack_encoder_stream", "bench_qpack_encoder_stream", 140),
    ("huffman_decode", "bench_huffman_decode", 1000),
    ("frame_parse_headers", "bench_frame_parse_headers", 10000),
    ("frame_parse_data", "bench_frame_parse_data", 100000),
    ("conn_frame_stream", "bench_conn_frame_stream", 200),
    ("conn_submit_writev", "bench_conn_submit_writev", 200),
]


def parse_output(stdout):
    res = {}
    for line in stdout.splitlines():
        p = line.split()
        if len(p) == 4 and p[0] == "BENCH":
            res[p[1]] = (int(p[2]), int(p[3]))
    return res


def run_ns(pin):
    cmd = []
    if pin:
        cmd += ["taskset", "-c", "0"]
    cmd += [BENCH, DATA]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if p.returncode != 0:
        raise SystemExit("bench_capi failed: %s" % p.stderr[-500:])
    return parse_output(p.stdout)


def run_ir(name, func, iters):
    valgrind = shutil.which("valgrind")
    if not valgrind:
        return None
    with tempfile.TemporaryDirectory(prefix="anhttp3-capi-cg-") as td:
        out = os.path.join(td, "callgrind.out")
        cmd = [
            valgrind, "--tool=callgrind", "--collect-atstart=no",
            "--toggle-collect=" + func,
            "--callgrind-out-file=" + out,
            BENCH, DATA, "--only", name, "--iters", str(iters),
            "--warmup", "0",
        ]
        p = subprocess.run(cmd, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=300)
        if p.returncode != 0 or not os.path.exists(out):
            return None
        with open(out, "r", encoding="latin1") as f:
            for line in f:
                if line.startswith("summary:"):
                    return int(line.split()[1])
    return None


def main():
    rounds = int(os.environ.get("ROUNDS", "9"))
    pin = os.environ.get("NO_TASKSET", "") == "" and shutil.which("taskset")
    if not os.path.exists(BENCH):
        raise SystemExit("bench_capi binary missing; run make bench-capi")
    if not os.path.exists(DATA):
        subprocess.run([sys.executable,
                        os.path.join(ROOT, "tests", "bench", "gen_data.py")],
                       check=True)
    names = [w[0] for w in WORKLOADS]
    samples = {n: [] for n in names}
    # warmup process
    run_ns(bool(pin))
    for r in range(rounds):
        res = run_ns(bool(pin))
        for name in names:
            iters, ns = res[name]
            samples[name].append(ns / iters)
    irs = {}
    for name, func, iters in WORKLOADS:
        v = run_ir(name, func, iters)
        irs[name] = None if v is None else v / iters
    print("anhttp3 C ABI microbenchmark (not HttpArena): %d rounds, pinned_core=%s" %
          (rounds, 0 if pin else None))
    print("Includes C ABI input copies, result-handle allocation/free and "
          "caller-buffer copies where noted; lib built with --cpu native.")
    print()
    print("| workload | median ns/op | min ns/op | Ir/op |")
    print("| --- | ---: | ---: | ---: |")
    for name in names:
        vals = samples[name]
        ir = irs[name]
        print("| %s | %.1f | %.1f | %s |" % (
            name, statistics.median(vals), min(vals),
            "-" if ir is None else "%.0f" % ir))
    json_out = os.environ.get("CAPI_JSON_OUT", "")
    csv_out = os.environ.get("CAPI_CSV_OUT", "")
    if json_out:
        payload = {
            "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "host": {
                "loadavg": list(os.getloadavg()),
                "cpu_count": os.cpu_count(),
                "platform": platform.platform(),
            },
            "rounds": rounds,
            "pin": bool(pin),
            "taskset_cpu": os.environ.get("BENCH_CPU", "0") if pin else None,
            "results": {
                name: {
                    "median_ns": statistics.median(samples[name]),
                    "min_ns": min(samples[name]),
                    "samples_ns": samples[name],
                    "ir_per_op": irs[name],
                } for name in names
            },
        }
        with open(json_out, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, sort_keys=True)
    if csv_out:
        with open(csv_out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["round", "workload", "ns_per_op"])
            w.writeheader()
            for name in names:
                for r, v in enumerate(samples[name]):
                    w.writerow({"round": r, "workload": name, "ns_per_op": v})
    if any(v is None for v in irs.values()):
        print("\nIr: skipped some/all columns (valgrind/callgrind unavailable "
              "or failed)")
    else:
        print("\nIr: Callgrind Ir per operation measured only inside the named "
              "workload helper (one-time setup amortised over the workload's "
              "iteration count).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
