#!/usr/bin/env python3
"""Generate the deterministic 10-file FASTQ benchmark suite used in docs/PERFORMANCE.md.

Default: 10 short-read files (53.1 MB each).  With --long-files N the last N files
are 25kb long-read data.  --target-gb-per-file builds the 9.8 GB/file (~98 GB total) suite.
"""
import argparse, os, random, shutil

SHORT_DEFAULTS = dict(reads=250000, length=100, seed=12345)
LONG_DEFAULTS = dict(reads=2000, length=25000, seed=88)

def write_short(path, reads, length, seed):
    rng = random.Random(seed)
    with open(path, "w") as f:
        for i in range(reads):
            s = "".join(rng.choice("ACGT") for _ in range(length))
            if i % 500 == 0 and length >= 52:
                s = s[:40] + "AGATCGGAAGAG" + s[52:]
            q = "".join(chr(33 + rng.randint(2, 40)) for _ in range(length))
            f.write(f"@r{i}\n{s}\n+\n{q}\n")

def write_long(path, reads, length, seed):
    rng = random.Random(seed)
    base_seq = ["".join(rng.choice("ACGT") for _ in range(length)) for _ in range(4)]
    base_q = ["".join(chr(33 + rng.randint(2, 40)) for _ in range(length)) for _ in range(4)]
    with open(path, "w") as f:
        for i in range(reads):
            s = list(base_seq[i % 4])
            x = i
            for j in range(min(20, length)):
                s[j] = "ACGT"[x & 3]
                x >>= 2
            f.write(f"@long{i}\n{''.join(s)}\n+\n{base_q[i % 4]}\n")

def repeat_to_size(src, dst, target_bytes):
    data = open(src, "rb").read()
    reps = (target_bytes + len(data) - 1) // len(data)
    with open(dst, "wb") as f:
        for _ in range(reps):
            f.write(data)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/rtqc-bench10")
    ap.add_argument("--files", type=int, default=10)
    ap.add_argument("--long-files", type=int, default=0)
    ap.add_argument("--reads", type=int, default=SHORT_DEFAULTS["reads"])
    ap.add_argument("--length", type=int, default=SHORT_DEFAULTS["length"])
    ap.add_argument("--seed", type=int, default=SHORT_DEFAULTS["seed"])
    ap.add_argument("--long-reads", type=int, default=LONG_DEFAULTS["reads"])
    ap.add_argument("--long-length", type=int, default=LONG_DEFAULTS["length"])
    ap.add_argument("--long-seed", type=int, default=LONG_DEFAULTS["seed"])
    ap.add_argument("--target-gb-per-file", type=float, default=0.0,
                    help="if >0, repeat each template to at least this many decimal GB")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    short_tmpl = os.path.join(a.out, "template.fastq")
    write_short(short_tmpl, a.reads, a.length, a.seed)
    long_tmpl = None
    if a.long_files > 0:
        long_tmpl = os.path.join(a.out, "template_long.fastq")
        write_long(long_tmpl, a.long_reads, a.long_length, a.long_seed)
    target = int(a.target_gb_per_file * 1e9)
    for k in range(a.files):
        is_long = k >= a.files - a.long_files
        src = long_tmpl if is_long else short_tmpl
        dst = os.path.join(a.out, f"sample{k}.fastq")
        if os.path.exists(dst):
            os.remove(dst)
        if target > 0:
            repeat_to_size(src, dst, target)
        else:
            shutil.copyfile(src, dst)
    print(f"wrote {a.files} files under {a.out}")

if __name__ == "__main__":
    main()
