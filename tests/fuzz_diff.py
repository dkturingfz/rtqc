#!/usr/bin/env python3
"""Differential fuzzing: every input path of rtqc must agree on random FASTQ files.

Each case draws a file (read lengths, blank lines, CRLF, lowercase, N, tiles,
damage) and options, then compares `-t 1` with -t 2/3/4, stdin, .gz (one and
several members), and a two-file run that shares threads. Valid files must give
identical reports; damaged files must fail everywhere with the same message.

  tests/fuzz_diff.py [--bin PATH] [--seed N] [--cases N] [--java CMD]

--java CMD also compares with the original, where CMD is the `fastqc` launcher of
v0.13.0. Cases with --kmers skip it, since FastQC enables k-mers in its limits file.
A failing case is kept on disk and its seed reruns it with --cases 1.
"""
import argparse
import gzip
import os
import random
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MB = 1 << 20
ADAPTERS = ["AGATCGGAAGAG", "CTGTCTCTTATA", "A" * 12]


def make_block(r, first, size, lens, eol, kind):
    """About `size` bytes of valid records, numbered from `first`."""
    out, total, n = [], 0, first
    pool = ["".join(r.choices("ACGT", k=60)) for _ in range(20)]
    while total < size:
        length = r.choice(lens)
        seq = "".join(r.choices("ACGT", k=length))
        roll = r.random()
        if roll < 0.2:
            seq = (r.choice(pool) + seq)[:length]
        elif roll < 0.3:
            at = r.randrange(length + 1)
            seq = (seq[:at] + r.choice(ADAPTERS) + seq[at:])[:length]
        elif roll < 0.35:
            seq = seq[:length // 2] + "N" * (length - length // 2)
        if kind["lower"] and r.random() < 0.3:
            seq = seq.lower()
        lo = r.randrange(33, 60)
        qual = "".join(map(chr, r.choices(range(lo, 74), k=length)))
        if kind["tiles"]:
            head = "@SIM:1:FC:1:%d:%d:7 1:N:0:AT" % (r.choice([1101, 1102, 2101]), n)
        else:
            head = "@read%d" % n
        rec = eol.join([head, seq, "+", qual]) + eol
        if kind["blank"] and r.random() < 0.02:
            rec += eol * r.randrange(1, 4)
        out.append(rec)
        total += len(rec)
        n += 1
    return "".join(out).encode()


def make_case(r):
    lens = r.choice([[100], [1, 30, 75, 151], [36, 50, 51, 100, 101, 250],
                     [500, 511, 512, 513, 1000, 1001], [2000, 9000, 40]])
    kind = {k: r.random() < 0.4 for k in ("lower", "tiles", "blank")}
    eol = "\r\n" if r.random() < 0.2 else "\n"
    # Below 1 MB runs serially, above 16 MB has several chunks. Large files repeat
    # one block, so that chunk borders still fall at arbitrary records.
    size = r.choice([20_000, 1_500_000, 1_500_000, 40 * MB])
    block = make_block(r, 1, min(size, 1_500_000), lens, eol, kind)
    data = block * max(1, size // len(block))
    damage = None
    if r.random() < 0.3:
        damage = r.choice(["cut", "midline", "header", "two midlines"])
        nl = eol.encode()
        if damage == "cut":
            data = data[:r.randrange(len(data) // 2, len(data))]
        elif damage == "header":
            # Quality lines may start with '@' too, so look for a whole header.
            mark = nl + (b"@SIM:" if kind["tiles"] else b"@read")
            at = data.find(mark, r.randrange(len(data) * 3 // 4))
            if at < 0:
                at = data.find(mark)
            if at < 0:
                data = b"X" + data[1:]
            else:
                pos = at + len(nl)
                data = data[:pos] + b"X" + data[pos + 1:]
        else:
            for _ in range(2 if damage == "two midlines" else 1):
                mark = nl + b"+" + nl
                at = data.find(mark, r.randrange(len(data) * 3 // 4))
                if at < 0:
                    at = data.find(mark)
                if at < 0:
                    data = b"X" + data[1:]
                else:
                    pos = at + len(nl)
                    data = data[:pos] + b"X" + data[pos + 1:]
    elif r.random() < 0.2:
        data = data.rstrip(b"\r\n")
    opts = []
    if r.random() < 0.3:
        opts += [r.choice(["--nogroup", "--expgroup"])] if max(lens) <= 1001 else ["--expgroup"]
    if r.random() < 0.3:
        opts += ["--min_length", str(r.choice([2, 51, 101, 600]))]
    if r.random() < 0.2:
        opts += ["--max_length", str(r.choice([601, 1000, 5000]))]
    if r.random() < 0.3:
        opts += ["--dup_length", str(r.choice([10, 50, 80]))]
    if r.random() < 0.2:
        opts += ["--kmers"]
    note = "%d bytes, lens=%s, %s, eol=%r, damage=%s, opts=%s" % (
        len(data), lens, [k for k in kind if kind[k]], eol, damage, " ".join(opts))
    return data, opts, damage, note


def error_text(stderr):
    """The parser's message, without the exception name that only some paths print."""
    lines = [ln for ln in stderr.decode(errors="replace").splitlines()
             if ln.strip() and not ln.startswith("Failed to process")]
    return lines[-1].split("SequenceFormatException: ")[-1] if lines else ""


def run(binpath, args, out, stdin=None):
    os.mkdir(out)
    p = subprocess.run([binpath, "-o", out] + args, input=stdin, capture_output=True, timeout=300)
    return p.returncode, error_text(p.stderr)


def report(out, stem="t"):
    path = os.path.join(out, stem + "_fastqc", "fastqc_data.txt")
    return open(path, "rb").read() if os.path.exists(path) else None


def body(rep):
    """A report without its file name line."""
    return rep and b"\n".join(ln for ln in rep.split(b"\n") if not ln.startswith(b"Filename\t"))


def check_case(binpath, java, data, opts, damage, r, work):
    path = os.path.join(work, "t.fastq")
    open(path, "wb").write(data)
    base = run(binpath, opts + ["-t", "1", path], os.path.join(work, "t1"))
    want = report(os.path.join(work, "t1"))
    if (base[0] == 0) != (want is not None):
        return ["-t 1: rc=%d but report %s" % (base[0], "missing" if want is None else "written")]
    if damage not in (None, "cut") and base[0] == 0:
        return ["-t 1 accepted a file with a damaged %s" % damage]
    if damage is None and base[0] != 0:
        return ["-t 1 rejected a valid file: %s" % base[1]]

    bad = []

    def same(name, args, stdin=None):
        out = os.path.join(work, name)
        got = run(binpath, opts + args, out, stdin)
        if got != base:
            bad.append("%s: %r, but -t 1: %r" % (name, got, base))
        elif body(report(out)) != body(want):
            bad.append("%s: report differs from -t 1" % name)

    for t in ("2", "3", "4"):
        same("t" + t, ["-t", t, path])
    same("stdin", ["-t", "4", "stdin:t.fastq"], data)
    os.mkdir(os.path.join(work, "one"))
    os.mkdir(os.path.join(work, "many"))
    one, many = (os.path.join(work, d, "t.fastq.gz") for d in ("one", "many"))
    open(one, "wb").write(gzip.compress(data, r.choice([0, 1, 6])))
    cuts = sorted(r.randrange(len(data) + 1) for _ in range(3))
    with open(many, "wb") as f:
        for a, b in zip([0] + cuts, cuts + [len(data)]):
            f.write(gzip.compress(data[a:b], 1))
    same("gz", ["-t", "4", one])
    same("gz_members", ["-t", "1", many])

    # Two files share the threads; each report must be the one from -t 1.
    mate = os.path.join(work, "mate.fastq")
    shutil.copy(path, mate)
    out = os.path.join(work, "pair")
    rc, _ = run(binpath, opts + ["-t", "5", path, mate], out)
    if rc != base[0]:
        bad.append("pair: rc=%d, but -t 1: rc=%d" % (rc, base[0]))
    for stem in ("t", "mate"):
        if body(report(out, stem)) != body(want):
            bad.append("pair: report of %s differs from -t 1" % stem)

    if java and want is not None and "--kmers" not in opts:
        out = os.path.join(work, "java")
        os.mkdir(out)
        subprocess.run(java + ["--extract", "-o", out] + opts + [path], capture_output=True, timeout=900)
        if report(out) != want:
            bad.append("java: report differs from -t 1")
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bin", default=os.path.join(HERE, "..", "bazel-bin", "rtqc"))
    ap.add_argument("--seed", type=int, default=random.randrange(1 << 30))
    ap.add_argument("--cases", type=int, default=30)
    ap.add_argument("--java", type=shlex.split, metavar="CMD")
    args = ap.parse_args()
    binpath = os.path.abspath(args.bin)
    if not os.path.exists(binpath):
        print("binary not found: %s" % binpath)
        return 2
    failed = 0
    for seed in range(args.seed, args.seed + args.cases):
        r = random.Random(seed)
        data, opts, damage, note = make_case(r)
        work = tempfile.mkdtemp(prefix="rtqc-fuzz-")
        bad = check_case(binpath, args.java, data, opts, damage, r, work)
        print("%s seed=%d %s" % ("FAIL" if bad else "PASS", seed, note), flush=True)
        for b in bad:
            print("     " + b)
        if bad:
            failed += 1
            print("     kept in " + work)
        else:
            shutil.rmtree(work)
    print("ALL OK" if not failed else "%d FAILED" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
