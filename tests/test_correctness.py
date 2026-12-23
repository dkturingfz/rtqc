#!/usr/bin/env python3
"""Regression tests for reported correctness edge cases (no Java required)."""
import gzip
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.abspath(os.path.join(HERE, "..", "bazel-bin", "rtqc"))


def run(args, cwd=None, timeout=20):
    return subprocess.run([BIN] + args, cwd=cwd, capture_output=True, timeout=timeout)


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ((" (" + detail + ")") if detail else ""))
    return cond


def main():
    ok = True
    root = tempfile.mkdtemp(prefix="rtqc-corr-")
    try:
        smoke = os.path.join(root, "smoke.fastq")
        shutil.copy(os.path.join(HERE, "fastq", "smoke.fastq"), smoke)
        raw = open(smoke, "rb").read()

        # 1. gzip CRC / ISIZE validation
        good = gzip.compress(raw)
        for field, name in [(-8, "crc"), (-4, "isize")]:
            bad = bytearray(good)
            bad[field] ^= 0xff
            p = os.path.join(root, "bad_" + name + ".fastq.gz")
            open(p, "wb").write(bad)
            r = run([p], cwd=root)
            ok &= check("gzip corrupt " + name + " rejected", r.returncode != 0, "rc=%d" % r.returncode)

        # 2. large malformed file must not deadlock the streaming reader
        bigbad = os.path.join(root, "bigbad.fastq")
        with open(bigbad, "wb") as f:
            f.write(b"X" + b"A" * 50_000_000 + b"\n")
        t0 = time.perf_counter()
        r = run(["--outdir", root, bigbad], timeout=10)
        dt = time.perf_counter() - t0
        ok &= check("50MB malformed fastq exits quickly", r.returncode != 0 and dt < 5.0,
                    "rc=%d %.2fs" % (r.returncode, dt))

        # 3. unknown option / missing values / missing limits file are errors
        r = run(["--definitely-unknown", smoke], cwd=root)
        ok &= check("unknown option rejected", r.returncode != 0, "rc=%d" % r.returncode)
        r = run(["--outdir"], cwd=root)
        ok &= check("missing option value rejected", r.returncode != 0, "rc=%d" % r.returncode)
        r = run(["--limits", os.path.join(root, "nope.txt"), smoke], cwd=root)
        ok &= check("missing limits file rejected", r.returncode != 0, "rc=%d" % r.returncode)

        # 4. --limits: module ignore and custom thresholds take effect
        lim = os.path.join(root, "limits.txt")
        open(lim, "w").write(
            "adapter ignore 1\n"
            "n_content warn 1\n"
            "n_content error 50\n"
        )
        # 100 reads, 2% N at one position -> default pass (2 <= 5), custom warn 1 -> warn
        nfq = os.path.join(root, "nlim.fastq")
        seqs = []
        for i in range(100):
            s = ("N" if i < 2 else "A") + "ACGT"
            seqs.append("@r%d\n%s\n+\nIIII\n" % (i, s))
        open(nfq, "w").write("".join(seqs))
        od = os.path.join(root, "limout")
        os.mkdir(od)
        r = run(["--limits", lim, "--outdir", od, nfq])
        ok &= check("limits run succeeds", r.returncode == 0, "rc=%d" % r.returncode)
        txt = open(os.path.join(od, "nlim_fastqc", "fastqc_data.txt")).read()
        ok &= check("limits adapter ignore omits module", ">>Adapter Content" not in txt)
        ok &= check("limits n_content custom warn threshold",
                    ">>Per base N content\twarn" in txt)

        # 5. CASAVA filtered reads: adapter percentage denominator uses non-filtered reads
        cfq = os.path.join(root, "casava_mix.fastq")
        seq = "AGATCGGAAGAG" + "ACGT" * 10
        qual = "I" * len(seq)
        with open(cfq, "w") as f:
            for i in range(100):
                flag = "Y" if i % 4 == 0 else "N"
                f.write("@SIM:1:FCX:1:1101:%d 1:%s:0:ATCGGA\n%s\n+\n%s\n" % (i, flag, seq, qual))
        od2 = os.path.join(root, "casavaout")
        os.mkdir(od2)
        r = run(["--casava", "--outdir", od2, cfq])
        ok &= check("casava run succeeds", r.returncode == 0, "rc=%d" % r.returncode)
        ctxt = open(os.path.join(od2, "casava_mix_fastqc", "fastqc_data.txt")).read()
        section = ctxt.split(">>Adapter Content\t")[1].split(">>END_MODULE")[0]
        first_row = [ln for ln in section.split("\n") if ln.startswith("1\t")][0]
        pct = first_row.split("\t")[1]
        ok &= check("casava adapter denominator 100.0 (75 filtered reads)", pct == "100.0", "pct=" + pct)


        # 6b. single-file -t 4 stats-parallel output equals -t 1 byte-for-byte
        d1 = os.path.join(root, "sp1"); os.mkdir(d1)
        d4 = os.path.join(root, "sp4"); os.mkdir(d4)
        f1 = os.path.join(d1, "t.fastq"); f4 = os.path.join(d4, "t.fastq")
        shutil.copy(smoke, f1); shutil.copy(smoke, f4)
        run(["-t", "1", "--outdir", d1, f1])
        run(["-t", "4", "--outdir", d4, f4])
        same_t = (open(os.path.join(d1, "t_fastqc", "fastqc_data.txt"), "rb").read() ==
                  open(os.path.join(d4, "t_fastqc", "fastqc_data.txt"), "rb").read())
        ok &= check("single-file -t4 stats parallel equals -t1", same_t)

        # 6c. streaming gzip (>1 MiB decompressed, multiple chunks) equals plain output
        big_lines = raw.decode() * 40
        gd = os.path.join(root, "gz_stream"); os.mkdir(gd)
        plain_dir = os.path.join(gd, "plain"); os.mkdir(plain_dir)
        gz_dir = os.path.join(gd, "gz"); os.mkdir(gz_dir)
        pf = os.path.join(plain_dir, "t.fastq")
        gf = os.path.join(gz_dir, "t.fastq.gz")
        open(pf, "w").write(big_lines)
        with gzip.open(gf, "wb") as gzf:
            gzf.write(big_lines.encode())
        op = os.path.join(gd, "op"); os.mkdir(op)
        og = os.path.join(gd, "og"); os.mkdir(og)
        rp = run(["--outdir", op, pf])
        rg = run(["--outdir", og, gf])
        def modules_only(path):
            txt = open(path).read()
            parts = txt.split("\n>>")
            return "\n>>".join(parts[2:])  # skip header and Basic Statistics (Filename differs)
        same_gz = (rp.returncode == 0 and rg.returncode == 0 and
                   modules_only(os.path.join(op, "t_fastqc", "fastqc_data.txt")) ==
                   modules_only(os.path.join(og, "t_fastqc", "fastqc_data.txt")))
        ok &= check("streaming gzip output equals plain (multi-chunk)", same_gz)
        # same >1MB plain file also exercises record-chunk parallel path
        o4 = os.path.join(gd, "o4"); os.mkdir(o4)
        r4 = run(["-t", "4", "--outdir", o4, pf])
        same_chunk = (rp.returncode == 0 and r4.returncode == 0 and
                      open(os.path.join(op, "t_fastqc", "fastqc_data.txt"), "rb").read() ==
                      open(os.path.join(o4, "t_fastqc", "fastqc_data.txt"), "rb").read())
        ok &= check("record-chunk -t4 equals -t1 (>1MB plain)", same_chunk)

        # 6. lowercase input produces identical output to uppercase
        du = os.path.join(root, "iu"); os.mkdir(du)
        dl = os.path.join(root, "il"); os.mkdir(dl)
        up = os.path.join(du, "t.fastq")
        lo = os.path.join(dl, "t.fastq")
        open(up, "w").write(raw.decode())
        lines = raw.decode().split("\n")
        low = "\n".join("".join(c.lower() if i % 4 == 1 else c for c in ln) for i, ln in enumerate(lines))
        open(lo, "w").write(low)
        ou = os.path.join(root, "ou"); os.mkdir(ou)
        ol = os.path.join(root, "ol"); os.mkdir(ol)
        run(["--outdir", ou, up])
        run(["--outdir", ol, lo])
        same = (open(os.path.join(ou, "t_fastqc", "fastqc_data.txt"), "rb").read() ==
                open(os.path.join(ol, "t_fastqc", "fastqc_data.txt"), "rb").read())
        ok &= check("lowercase equals uppercase", same)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ALL OK" if ok else "SOME FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
