#!/usr/bin/env python3
"""Generate the deterministic 10-file FASTQ benchmark suite used in docs/PERFORMANCE.md."""
import argparse, os, random, shutil

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/rtqc-bench10")
    ap.add_argument("--files", type=int, default=10)
    ap.add_argument("--reads", type=int, default=250000)
    ap.add_argument("--length", type=int, default=100)
    ap.add_argument("--seed", type=int, default=12345)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rng = random.Random(a.seed)
    tmpl = os.path.join(a.out, "template.fastq")
    with open(tmpl, "w") as f:
        for i in range(a.reads):
            s = "".join(rng.choice("ACGT") for _ in range(a.length))
            if i % 500 == 0 and a.length >= 52:
                s = s[:40] + "AGATCGGAAGAG" + s[52:]
            q = "".join(chr(33 + rng.randint(2, 40)) for _ in range(a.length))
            f.write(f"@r{i}\n{s}\n+\n{q}\n")
    for k in range(a.files):
        dst = os.path.join(a.out, f"sample{k}.fastq")
        if os.path.exists(dst):
            os.remove(dst)
        try:
            os.link(tmpl, dst)
        except OSError:
            shutil.copyfile(tmpl, dst)
    print(f"wrote {a.files} files under {a.out}")

if __name__ == "__main__":
    main()
