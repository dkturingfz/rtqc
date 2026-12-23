#!/usr/bin/env python3
"""Golden test for rtqc against FastQC v0.13.0 (Java) reference outputs.

For every tests/fastq/*.fastq:
  - run `rtqc <file>` in a scratch directory
  - compare the sections of fastqc_data.txt for all default modules
    (M2 + M3 + M4: Basic, per-base quality, per-tile quality, per-seq
    quality, per-base content, per-seq GC, N content, length distribution,
    duplication levels, overrepresented sequences, adapter; byte-for-byte),
    and the matching summary.txt lines
  - kmer is default-disabled, so it is not in the golden files.

Usage: tests/compare_golden.py [--bin PATH] [--verbose]
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

# Modules implemented so far (M2), in FastQC data-file order.
M2_MODULES = [
    "Basic Statistics",
    "Per base sequence quality",
    "Per tile sequence quality",
    "Per sequence quality scores",
    "Per base sequence content",
    "Per sequence GC content",
    "Per base N content",
    "Sequence Length Distribution",
    "Sequence Duplication Levels",
    "Overrepresented sequences",
    "Adapter Content",
]

HERE = os.path.dirname(os.path.abspath(__file__))


def split_sections(text):
    head, secs, cur = [], {}, None
    for ln in text.split("\n"):
        if ln.startswith(">>END_MODULE"):
            if cur is not None:
                cur["lines"].append(ln)
                secs[cur["name"]] = cur["lines"]
                cur = None
        elif ln.startswith(">>"):
            name = ln[2:].split("\t")[0]
            cur = {"name": name, "lines": [ln]}
        elif cur is not None:
            cur["lines"].append(ln)
        else:
            head.append(ln)
    return head, secs


def run_case(binpath, fastq, golden_dir, verbose):
    base = os.path.basename(fastq)
    stem = base[:-3] if base.endswith(".gz") else base
    stem = stem.rsplit(".", 1)[0]
    work = tempfile.mkdtemp(prefix="rtqc-golden-")
    try:
        shutil.copy(fastq, os.path.join(work, base))
        proc = subprocess.run([binpath, base], cwd=work, capture_output=True)
        if proc.returncode != 0:
            print(f"  rtqc exited {proc.returncode}: {proc.stderr.decode()[:200]}")
            return False
        outdir = os.path.join(work, stem + "_fastqc")
        ours_data = open(os.path.join(outdir, "fastqc_data.txt")).read()
        ours_sum = open(os.path.join(outdir, "summary.txt")).read()
        gold_data = open(os.path.join(golden_dir, "fastqc_data.txt")).read()
        gold_sum = open(os.path.join(golden_dir, "summary.txt")).read()

        oh, osecs = split_sections(ours_data)
        gh, gsecs = split_sections(gold_data)
        ok = True
        if oh[:2] != gh[:2]:
            print(f"  header differs: ours={oh[:2]} gold={gh[:2]}")
            ok = False
        for m in M2_MODULES:
            if m not in osecs and m not in gsecs:
                continue  # both omit (e.g. quality modules on an empty file)
            if m not in osecs:
                print(f"  missing module in ours: {m}")
                ok = False
                continue
            if m not in gsecs:
                print(f"  unexpected module in ours: {m}")
                ok = False
                continue
            if osecs[m] != gsecs[m]:
                ok = False
                print(f"  diff in module {m}")
                a, b = osecs[m], gsecs[m]
                for i in range(max(len(a), len(b))):
                    x = a[i] if i < len(a) else "<none>"
                    y = b[i] if i < len(b) else "<none>"
                    if x != y:
                        print(f"    line {i}: ours={x!r}\n            gold={y!r}")
                        break

        gsum = {}
        for ln in gold_sum.split("\n"):
            if "\t" in ln:
                parts = ln.split("\t")
                gsum[parts[1]] = ln
        exp = "\n".join(gsum[m] for m in M2_MODULES if m in gsum) + "\n"
        if ours_sum != exp:
            ok = False
            print("  summary differs")
            if verbose:
                print("   ours:", repr(ours_sum))
                print("   gold:", repr(exp))
        return ok
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", default=os.path.join(HERE, "..", "bazel-bin", "rtqc"))
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    binpath = os.path.abspath(args.bin)
    if not os.path.exists(binpath):
        print(f"binary not found: {binpath} (run: bazel build //:rtqc)")
        return 2
    ok_all = True
    fq_dir = os.path.join(HERE, "fastq")
    for name in sorted(os.listdir(fq_dir)):
        if name.endswith(".fastq"):
            stem = name[:-len(".fastq")]
        elif name.endswith(".fastq.gz"):
            stem = name[:-len(".fastq.gz")]
        else:
            continue
        golden = os.path.join(HERE, "golden", stem + "_fastqc")
        ok = run_case(binpath, os.path.join(fq_dir, name), golden, args.verbose)
        print(("PASS " if ok else "FAIL ") + name)
        ok_all = ok_all and ok
    print("ALL OK" if ok_all else "SOME FAIL")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
