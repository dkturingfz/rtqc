#!/usr/bin/env python3
"""Benchmark rtqc, FastQC-Rust, Java FastQC and Sequali on a FASTQ suite.

Sequali processes one input per process on plain FASTQ (its -t only drives
parallel decompression), so its single-core wall is the sum of per-file times
measured in parallel, and its multi-core wall is the parallel batch wall.
"""
import argparse, concurrent.futures, os, shutil, subprocess, time

def best_run(cmd, reps):
    best = 1e9
    for _ in range(reps):
        t = time.perf_counter()
        p = subprocess.run(cmd, capture_output=True)
        dt = time.perf_counter() - t
        if p.returncode != 0:
            raise SystemExit(f"failed ({p.returncode}): {' '.join(cmd)}\n{p.stderr.decode()[:300]}")
        best = min(best, dt)
    return best

def run_sequali(sq, files, outroot, workers, jobs):
    def one(i_f):
        i, f = i_f
        d = os.path.join(outroot, f"file{i}")
        shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
        t = time.perf_counter()
        p = subprocess.run([sq, "-t", str(workers), "--outdir", d, f], capture_output=True)
        dt = time.perf_counter() - t
        if p.returncode != 0:
            raise SystemExit(f"sequali failed ({p.returncode}): {p.stderr.decode()[:300]}")
        return os.path.getsize(f), dt
    t0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as ex:
        res = list(ex.map(one, list(enumerate(files))))
    wall = time.perf_counter() - t0
    cpu_sum = sum(dt for _, dt in res)
    total = sum(sz for sz, _ in res)
    return total, wall, cpu_sum

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", required=True, help="directory from generate_suite.py")
    ap.add_argument("--files", type=int, default=10)
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--skip-java", action="store_true")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--sequali-workers", type=int, default=10)
    ap.add_argument("--rtqc", default=os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "bazel-bin", "rtqc")))
    ap.add_argument("--fastqc-rust", default=os.path.expanduser("~/.cargo/bin/fastqc"))
    ap.add_argument("--java", default=os.path.expanduser("~/rattle/FastQC-0.13.0/FastQC/fastqc"))
    ap.add_argument("--sequali", default="/tmp/opencode/venv-sequali/bin/sequali")
    a = ap.parse_args()
    files = [os.path.join(a.suite, f"sample{i}.fastq") for i in range(a.files)]
    size = sum(os.path.getsize(f) for f in files) / 1e6
    work = os.path.join(a.suite, "_bench_out")
    os.makedirs(work, exist_ok=True)
    print(f"suite: {len(files)} files, {size:.1f} MB")
    cases = [
        ("rtqc", a.rtqc, lambda d, t: [a.rtqc, "-t", str(t), "--outdir", d] + files),
        ("fastqc-rust", a.fastqc_rust, lambda d, t: [a.fastqc_rust, "-t", str(t), "-o", d] + files),
    ]
    if not a.skip_java:
        cases.append(("java-fastqc", a.java, lambda d, t: [a.java, "-t", str(t), "--outdir", d, "--extract"] + files))
    for name, exe, mk in cases:
        if not os.path.exists(exe):
            print(f"skip {name}: not found ({exe})"); continue
        for t in (1, a.threads):
            d = os.path.join(work, f"{name}-t{t}")
            shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
            dt = best_run(mk(d, t), a.reps if name != "java-fastqc" else 1)
            print(f"{name:12s} t={t}  {dt:.3f}s  wall={size/dt:.1f} MB/s  per-core={size/dt/t:.1f} MB/s")
    if os.path.exists(a.sequali):
        total, wall, cpu_sum = run_sequali(a.sequali, files, os.path.join(work, "sequali"),
                                           a.sequali_workers, a.sequali_workers)
        print(f"sequali      single-core(sum of {len(files)} processes)  {cpu_sum:.3f}s  wall={total/1e6/cpu_sum:.1f} MB/s  per-core={total/1e6/cpu_sum:.1f} MB/s")
        print(f"sequali      {a.sequali_workers} files in parallel  {wall:.3f}s  wall={total/1e6/wall:.1f} MB/s  per-core={total/1e6/wall/a.sequali_workers:.1f} MB/s")
    else:
        print(f"skip sequali: not found ({a.sequali})")

if __name__ == "__main__":
    main()
