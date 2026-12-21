#!/usr/bin/env python3
"""Alternating benchmark driver for nghttp3 and anhttp3.

Runs every binary REATS x ROUNDS times, pinned with `taskset -c 0`, and
reports median/min ns per operation plus peak RSS (from /usr/bin/time).
"""
import csv
import json
import os
import platform
import statistics
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "tests", "bench", "bench_data.bin")

# name -> (env override, relative path, argv after binary)
TOOLS = [
    ("nghttp3_o3", "BENCH_NGHTTP3", ["build", "bench_nghttp3"],
     ["tests/bench/bench_data.bin"]),
    ("nghttp3_native", "BENCH_NGHTTP3_NATIVE", ["build", "bench_nghttp3_native"],
     ["tests/bench/bench_data.bin"]),
    ("anhttp3_native", "BENCH_ANHTTP3", ["build", "bench_anhttp3"], []),
    ("anhttp3_baseline", "BENCH_ANHTTP3_BASELINE", ["build", "bench_anhttp3_baseline"], []),
]

# (workload, iterations, nghttp3 reference supported)
WORKLOADS = [
    ("qpack_decode_browser", 4000, True),
    ("qpack_decode_100", 400, True),
    ("qpack_encode_browser", 4000, True),
    ("qpack_encode_100", 400, True),
    ("huffman_decode", 1000, True),
    ("qpack_blocked_stream", 512, True),
    ("qpack_encoder_stream", 140, True),
    ("frame_parse_stream", 200, True),
    ("request_stream", 5000, True),
    ("data_stream", 4, True),
    ("qpack_decode_never_index", 400, True),
    ("qpack_encode_never_index", 400, True),
    ("submit_request_writev", 200, True),
    ("submit_response_writev", 200, True),
    ("graceful_shutdown_drain", 500, True),
    ("full_request_roundtrip", 100, True),
    ("push_promise_stream", 200, False),
    ("datagram_send_recv", 2000, False),
]

DATA_BYTES = 16 * 1024 * 1024


def run_one(binary, args, pin, is_nghttp3=False):
    cmd = []
    if pin:
        cmd += ["taskset", "-c", os.environ.get("BENCH_CPU", "0")]
    if os.path.exists("/usr/bin/time"):
        cmd += ["/usr/bin/time", "-f", "MAXRSS_KB %M"]
    cmd += [binary] + args
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if p.returncode != 0:
        raise SystemExit("bench failed %s: %s" % (binary, p.stderr[-600:]))
    res = {}
    for line in p.stdout.splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[0] == "BENCH":
            res[parts[1]] = (int(parts[2]), int(parts[3]))
    if not res:
        raise SystemExit("no BENCH lines from %s" % binary)
    rss_kb = None
    for line in p.stderr.splitlines():
        if line.startswith("MAXRSS_KB "):
            rss_kb = int(line.split()[1])
    for name, iters, ref_supported in WORKLOADS:
        if is_nghttp3 and not ref_supported:
            continue
        if name not in res:
            raise SystemExit("%s: missing workload %s" % (binary, name))
        got_iters, _ = res[name]
        if got_iters != iters:
            raise SystemExit("%s: %s iters %d != %d" % (binary, name, got_iters, iters))
    return res, rss_kb


def fmt(row, key):
    if key not in row or row[key]["median_ns"] is None:
        return "-"
    return "%.1f / %.1f" % (row[key]["median_ns"], row[key]["min_ns"])


def main():
    rounds = int(os.environ.get("ROUNDS", "15"))
    repeats = int(os.environ.get("REPEATS", "3"))
    pin = os.environ.get("NO_TASKSET", "") == ""
    tools = {}
    for name, env, rel, args in TOOLS:
        path = os.environ.get(env, os.path.join(ROOT, *rel))
        if not os.path.exists(path):
            sys.stderr.write("warning: %s missing at %s; skipping\n" % (name, path))
            continue
        tools[name] = (path, args)
    if "nghttp3_native" not in tools or "anhttp3_native" not in tools:
        raise SystemExit("required benchmark binary missing; run `make build-bench`")
    tool_names = [t[0] for t in TOOLS if t[0] in tools]
    names = [w[0] for w in WORKLOADS]
    samples = {k: {n: [] for n in names} for k in tool_names}
    rss = {k: [] for k in tool_names}
    raw_rows = []
    raw_rss = []
    # warmup: one run each
    for name in tool_names:
        path, args = tools[name]
        run_one(path, args, pin, name.startswith("nghttp3"))
    for rep in range(repeats):
        for r in range(rounds):
            seq = tool_names if (r + rep) % 2 == 0 else list(reversed(tool_names))
            for name in seq:
                path, args = tools[name]
                res, rss_kb = run_one(path, args, pin, name.startswith("nghttp3"))
                if rss_kb is not None:
                    rss[name].append(rss_kb / 1024.0)
                if rss_kb is not None:
                    raw_rss.append({"rep": rep, "round": r, "tool": name,
                                    "rss_mib": rss_kb / 1024.0})
                for wname in names:
                    if wname not in res:
                        continue
                    iters, ns = res[wname]
                    samples[name][wname].append(ns / iters)
                    raw_rows.append({"tool": name, "workload": wname,
                                     "rep": rep, "round": r,
                                     "iters": iters, "ns_total": ns,
                                     "ns_per_op": ns / iters})
    rows = []
    for wname in names:
        row = {"name": wname}
        for k in tool_names:
            vals = samples[k][wname]
            if vals:
                row[k] = {"median_ns": statistics.median(vals), "min_ns": min(vals)}
            else:
                row[k] = {"median_ns": None, "min_ns": None}
        rows.append(row)
    print("Runs: %d passes x %d alternating rounds = %d samples per tool/workload, "
          "taskset -c 0%s" % (repeats, rounds, repeats * rounds,
                              "" if pin else " (disabled)"))
    print("Median / min ns per operation. Ratio = nghttp3_native / anhttp3_native "
          "(>1 means anhttp3 is faster).")
    print()
    hdr = ["workload"]
    for k in tool_names:
        hdr.append(k + " ns")
    hdr += ["nghttp3_n/anhttp3", "nghttp3_n/nghttp3_o3"]
    print("| " + " | ".join(hdr) + " |")
    print("| " + " | ".join(["---"] + ["---:"] * (len(hdr) - 1)) + " |")
    for row in rows:
        a = row["anhttp3_native"]["median_ns"]
        nn = row["nghttp3_native"]["median_ns"]
        no = row["nghttp3_o3"]["median_ns"]
        cells = [row["name"]]
        for k in tool_names:
            cells.append(fmt(row, k))
        cells.append("N/A" if (a is None or nn is None) else "%.2fx" % (nn / a))
        cells.append("N/A" if (a is None or no is None) else "%.2fx" % (nn / no))
        print("| " + " | ".join(cells) + " |")
    print()
    print("Peak RSS (MiB, median over runs): " + ", ".join(
        "%s=%.1f" % (k, statistics.median(rss[k])) for k in tool_names if rss[k]))
    print()
    print("data_stream dispatch rate (GB/s = bytes/ns, median): " + ", ".join(
        "%s=%.3f" % (k, DATA_BYTES / row_median(samples, k, "data_stream"))
        for k in tool_names))
    print()
    # stage pass summary
    print("Stage 1 target >=1.20x nghttp3 native per workload, stage 2 >=1.30x:")
    for row in rows:
        a = row["anhttp3_native"]["median_ns"]
        nn = row["nghttp3_native"]["median_ns"]
        if a is None or nn is None:
            print("  %-24s ratio=N/A (no nghttp3 API)" % row["name"])
            continue
        ratio = nn / a
        s1 = "pass" if ratio >= 1.20 else "FAIL"
        s2 = "pass" if ratio >= 1.30 else "FAIL"
        t2 = "pass" if ratio >= 2.00 else "FAIL"
        print("  %-24s ratio=%.2fx stage1=%s stage2=%s >=2x=%s" % (
            row["name"], ratio, s1, s2, t2))

    json_out = os.environ.get("BENCH_JSON_OUT", "")
    csv_out = os.environ.get("BENCH_CSV_OUT", "")
    rss_csv_out = os.environ.get("BENCH_RSS_CSV_OUT", "")
    if json_out:
        payload = {
            "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "host": {
                "loadavg": list(os.getloadavg()),
                "cpu_count": os.cpu_count(),
                "platform": platform.platform(),
            },
            "protocol": {
                "repeats": repeats,
                "rounds": rounds,
                "samples_per_tool_workload": repeats * rounds,
                "pin": pin,
                "taskset_cpu": os.environ.get("BENCH_CPU", "0") if pin else None,
                "binary_args": {k: [v[0]] + v[1] for k, v in tools.items()},
            },
            "workloads": {n: it for n, it, _ in WORKLOADS},
            "data_bytes": DATA_BYTES,
            "results": {
                row["name"]: {
                    k: {
                        "median_ns": row[k]["median_ns"],
                        "min_ns": row[k]["min_ns"],
                        "samples_ns": samples[k][row["name"]],
                    } for k in tool_names
                } for row in rows
            },
            "rss_mib": {
                k: {
                    "median": statistics.median(rss[k]),
                    "min": min(rss[k]),
                    "max": max(rss[k]),
                    "samples": rss[k],
                } for k in tool_names if rss[k]
            },
            "raw_samples": raw_rows,
            "raw_rss": raw_rss,
        }
        with open(json_out, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, sort_keys=True)
    if csv_out:
        with open(csv_out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=[
                "tool", "workload", "rep", "round", "iters", "ns_total",
                "ns_per_op"])
            w.writeheader()
            for row in raw_rows:
                w.writerow(row)
    if rss_csv_out:
        with open(rss_csv_out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["rep", "round", "tool", "rss_mib"])
            w.writeheader()
            for row in raw_rss:
                w.writerow(row)
    return 0


def row_median(samples, tool, wname):
    return statistics.median(samples[tool][wname])


if __name__ == "__main__":
    sys.exit(main())
