#!/usr/bin/env python3
import argparse
import csv
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
import time


ROOT = Path(__file__).resolve().parents[1]
BINARY = Path(os.environ.get("BUILD_DIR", ROOT / ".work" / "build")) / (
    "lonestar/analytics/cpu/triangle-counting/triangle-counting-cpu"
)
ALGORITHMS = ("orderedCount", "nodeiterator", "edgeiterator")
TRIANGLES = re.compile(r"^Num ?Triangles:\s*(\d+)\s*$", re.MULTILINE)


def run(binary, graph, algo, threads, timeout, log):
    command = [str(binary), str(graph), "-symmetricGraph", f"-algo={algo}", f"-t={threads}"]
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout
        )
    except subprocess.TimeoutExpired as error:
        log.write_bytes(error.output or b"")
        raise RuntimeError(f"timeout after {timeout:g}s") from error
    wall_s = time.perf_counter() - started
    log.write_bytes(completed.stdout)
    if completed.returncode:
        raise RuntimeError(f"Galois exited with status {completed.returncode}")
    output = completed.stdout.decode("utf-8", errors="replace")
    match = TRIANGLES.search(output)
    if match is None:
        raise RuntimeError("triangle count missing from Galois output")
    stats = {}
    for line in csv.reader(output.splitlines(), skipinitialspace=True):
        if len(line) >= 5 and line[1] == "(NULL)" and line[2] in {"Threads", "Timer_0"}:
            stats[line[2]] = int(line[4])
    if stats.get("Threads") != threads:
        raise RuntimeError(f"requested {threads} threads, Galois reported {stats.get('Threads')}")
    return int(match[1]), wall_s, stats.get("Timer_0")


def write_csv(path, rows):
    if rows:
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)


def benchmark(args, graphs, binary, output):
    samples = []
    summary = []
    for index, graph in enumerate(graphs, 1):
        meta = json.loads(graph.with_suffix(".json").read_text(encoding="utf-8"))
        for algo in args.algorithms:
            baseline_wall = baseline_kernel = None
            for threads in args.threads:
                context = dict(
                    graph=str(graph), vertices=meta["vertices"], edges=meta["edges"],
                    algorithm=algo, threads=threads, expected=meta["triangles"],
                )
                wall_times = []
                kernel_times = []
                log_prefix = f"{index:02d}-{graph.stem}-{algo}-t{threads}"
                for repeat in range(1 - args.warmups, args.runs + 1):
                    label = f"warmup{1 - repeat}" if repeat <= 0 else f"run{repeat}"
                    log = output / "logs" / f"{log_prefix}-{label}.log"
                    try:
                        triangles, wall_s, kernel_ms = run(binary, graph, algo, threads, args.timeout, log)
                        if triangles != meta["triangles"]:
                            raise RuntimeError(f"expected {meta['triangles']} triangles, got {triangles}")
                    except (OSError, ValueError, RuntimeError) as error:
                        raise RuntimeError(f"{graph.name}, {algo}, {threads} threads: {error}. Log {log}") from error
                    if repeat > 0:
                        wall_times.append(wall_s)
                        if kernel_ms is not None:
                            kernel_times.append(kernel_ms)
                        samples.append(dict(
                            **context, run=repeat, triangles=triangles, wall_s=wall_s,
                            kernel_ms=kernel_ms, log=str(log),
                        ))
                median_wall = statistics.median(wall_times)
                median_kernel = statistics.median(kernel_times) if len(kernel_times) == args.runs else None
                if threads == 1:
                    baseline_wall, baseline_kernel = median_wall, median_kernel
                speedup_wall = baseline_wall / median_wall if baseline_wall else None
                speedup_kernel = baseline_kernel / median_kernel if baseline_kernel and median_kernel else None
                summary.append(dict(
                    **context, runs=args.runs, median_wall_s=median_wall,
                    median_kernel_ms=median_kernel, kernel_samples=len(kernel_times),
                    speedup_wall=speedup_wall, speedup_kernel=speedup_kernel,
                    efficiency_kernel=speedup_kernel / threads if speedup_kernel else None,
                ))
                print(f"{graph.stem} {algo} t={threads}: {triangles} triangles, {median_wall:.6f} s", flush=True)
    return samples, summary


def main():
    parser = argparse.ArgumentParser(description="Check triangle counts and benchmark Galois")
    parser.add_argument("--binary", type=Path, default=BINARY)
    parser.add_argument("--graphs", type=Path, nargs="+", required=True, help=".gr files or directories")
    parser.add_argument("--algorithms", choices=ALGORITHMS, nargs="+", default=["orderedCount"])
    parser.add_argument("--threads", type=int, nargs="+", default=[1])
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--output", type=Path, required=True, help="new directory for CSVs and logs")
    args = parser.parse_args()
    if args.runs < 1 or args.warmups < 0 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("runs and timeout must be positive, warmups must be nonnegative")
    args.threads = sorted(set(args.threads))
    args.algorithms = list(dict.fromkeys(args.algorithms))
    available = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    if args.threads[0] < 1 or (available is not None and args.threads[-1] > available):
        parser.error(f"thread counts must be positive and fit the CPU allocation ({available})")

    binary = args.binary.resolve()
    if not binary.is_file() or not os.access(binary, os.X_OK):
        parser.error(f"executable not found: {binary}")
    graphs = []
    for item in args.graphs:
        entries = sorted(item.glob("*.gr")) if item.is_dir() else [item]
        if not entries:
            parser.error(f"no .gr graphs in {item}")
        for graph in entries:
            if not graph.is_file() or graph.suffix != ".gr" or not graph.with_suffix(".json").is_file():
                parser.error(f"expected {graph} and its reference .json from prepare_graphs.py")
            graphs.append(graph.resolve())
    graphs = list(dict.fromkeys(graphs))

    output = args.output.resolve()
    try:
        output.mkdir(parents=True, exist_ok=False)
        (output / "logs").mkdir()
        samples, summary = benchmark(args, graphs, binary, output)
        write_csv(output / "runs.csv", samples)
        write_csv(output / "summary.csv", summary)
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
