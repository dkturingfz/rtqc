#!/usr/bin/env python3
"""Run rtqc / FastQC-Rust / Java FastQC on a FASTQ suite and print throughput."""
import argparse, os, shutil, subprocess, time

def run(cmd, reps):
    best = 1e9
    for _ in range(reps):
        t = time.perf_counter()
        p = subprocess.run(cmd, capture_output=True)
        dt = time.perf_counter() - t
        if p.returncode != 0:
            raise SystemExit(f"failed ({p.returncode}): {' '.join(cmd)}\n{p.stderr.decode()[:300]}")
        best = min(best, dt)
    return best

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", required=True, help="directory from generate_suite.py")
    ap.add_argument("--files", type=int, default=10)
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--rtqc", default=os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "bazel-bin", "rtqc")))
    ap.add_argument("--fastqc-rust", default=os.path.expanduser("~/.cargo/bin/fastqc"))
    ap.add_argument("--fatqc-java", dest="java", default=os.path.expanduser("~/rattle/FastQC-0.13.0/FastQC/fastqc"))
    a = ap.parse_args()
    files = [os.path.join(a.suite, f"sample{i}.fastq") for i in range(a.files)]
    size = sum(os.path.getsize(f) for f in files) / 1e6
    work = os.path.join(a.suite, "_bench_out")
    os.makedirs(work, exist_ok=True)
    cases = [
        ("rtqc", a.rtqc, lambda d, t: [a.rtqc, "-t", str(t), "--outdir", d] + files),
        ("fastqc-rust", a.fastqc_rust, lambda d, t: [a.fastqc_rust, "-t", str(t), "-o", d] + files),
        ("java-fastqc", a.java, lambda d, t: [a.java, "-t", str(t), "--outdir", d, "--extract"] + files),
    ]
    for name, exe, mk in cases:
        if not os.path.exists(exe):
            print(f"skip {name}: not found ({exe})")
            continue
        for t in (1, 4):
            d = os.path.join(work, f"{name}-t{t}")
            shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
            dt = run(mk(d, t), a.reps if name != "java-fastqc" else 1)
            print(f"{name:12s} t={t}  {dt:.3f}s  wall={size/dt:.1f} MB/s  per-core={size/dt/t:.1f} MB/s")

if __name__ == "__main__":
    main()
