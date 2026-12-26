#!/usr/bin/env python3
"""Regression tests for reported correctness edge cases (no Java required)."""
import gzip
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.abspath(os.path.join(HERE, "..", "bazel-bin", "rtqc"))


def run(args, cwd=None, timeout=20, input=None):
    return subprocess.run([BIN] + args, cwd=cwd, capture_output=True, timeout=timeout, input=input)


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

        # 1b. the gzip data is blamed, not the text that it cuts off, and stdin rejects the same files
        long_text = raw * (3_000_000 // len(raw) + 1)
        long_gz = gzip.compress(long_text, 1)
        half = len(long_gz) // 2
        for name, bad, message in [
            ("cut", long_gz[:half], b"truncated gzip data"),
            ("cut in the trailer", long_gz[:-3], b"truncated gzip data"),
            ("wrong crc", long_gz[:-8] + bytes([long_gz[-8] ^ 1]) + long_gz[-7:], b"invalid gzip data"),
            ("junk after it", long_gz + b"junk", b"invalid gzip data"),
        ]:
            p = os.path.join(root, "bad.fastq.gz")
            open(p, "wb").write(bad)
            r = run([p], cwd=root)
            piped = run(["--outdir", root, "stdin:bad.fastq.gz"], input=bad)
            ok &= check("gzip " + name + ": says so", r.returncode != 0 and message in r.stderr, repr(r.stderr[-200:]))
            ok &= check("gzip " + name + ": rejected on stdin", piped.returncode != 0, "rc=%d" % piped.returncode)
        p = os.path.join(root, "badtext.fastq.gz")
        open(p, "wb").write(gzip.compress(raw + b"no header\n" + long_text))
        r = run([p], cwd=root)
        ok &= check("gzip with bad text: the text is blamed", b"ID line didn't start" in r.stderr, repr(r.stderr[-200:]))

        # 1c. a .gz of more than 1 MB is cut into chunks of 16 MB of text: -t must change nothing, errors included
        rnd = random.Random(1)
        bases, quals = bytes(b"ACGT"[i % 4] for i in range(256)), bytes(33 + i % 41 for i in range(256))
        text = b"".join(b"@r%d\n%s\n+\n%s\n" % (i, rnd.randbytes(150).translate(bases), rnd.randbytes(150).translate(quals))
                        for i in range(80_000))
        packed = gzip.compress(text, 1)
        cut = text.index(b"\n@r70000\n") + 1
        wdir = os.path.join(root, "gz_chunks"); os.mkdir(wdir)
        report = os.path.join(wdir, "t_fastqc", "fastqc_data.txt")
        for name, data, message in [
            ("whole", packed, b""),
            ("bad record", gzip.compress(text[:cut] + b"X" + text[cut + 1:], 1), b"at line 280001"),
            ("ends in a record", gzip.compress(text[:-152], 1) + gzip.compress(b""), b"Ran out of data"),
            ("cut gzip data", packed[:len(packed) * 9 // 10], b"truncated gzip data"),
            ("wrong crc", packed[:-8] + bytes([packed[-8] ^ 1]) + packed[-7:], b"invalid gzip data"),
        ]:
            p = os.path.join(wdir, "t.fastq.gz")
            open(p, "wb").write(data)
            got = []
            for t in ["1", "2", "3", "4"]:
                shutil.rmtree(os.path.dirname(report), ignore_errors=True)
                r = run(["-t", t, "--outdir", wdir, p], timeout=60)
                got.append((r.returncode, [l for l in r.stderr.splitlines() if message and message in l],
                            open(report, "rb").read() if os.path.exists(report) else None))
            good = got[0][2] is not None if name == "whole" else got[0][0] != 0 and got[0][1] != []
            ok &= check("chunks of .gz, " + name + ": -t 1/2/3/4 agree", good and all(g == got[0] for g in got))

        # 2. large malformed file must not deadlock the streaming reader
        bigbad = os.path.join(root, "bigbad.fastq")
        with open(bigbad, "wb") as f:
            f.write(b"X" + b"A" * 50_000_000 + b"\n")
        t0 = time.perf_counter()
        r = run(["--outdir", root, bigbad], timeout=10)
        dt = time.perf_counter() - t0
        ok &= check("50MB malformed fastq exits quickly", r.returncode != 0 and dt < 5.0,
                    "rc=%d %.2fs" % (r.returncode, dt))

        # 2b. --version reports current release version
        rv = run(["--version"])
        ok &= check("--version reports 0.1.10",
                    rv.returncode == 0 and rv.stdout.decode().strip() == "rtqc 0.1.10 (FastQC v0.13.0 compatible)",
                    rv.stdout.decode().strip())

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
        # same >1MB plain file also exercises record-chunk parallel paths
        o4 = os.path.join(gd, "o4"); os.mkdir(o4)
        r4 = run(["-t", "4", "--outdir", o4, pf])
        o2 = os.path.join(gd, "o2"); os.mkdir(o2)
        r2 = run(["-t", "2", "--outdir", o2, pf])
        base_out = open(os.path.join(op, "t_fastqc", "fastqc_data.txt"), "rb").read()
        same_chunk = (rp.returncode == 0 and r4.returncode == 0 and
                      base_out == open(os.path.join(o4, "t_fastqc", "fastqc_data.txt"), "rb").read())
        ok &= check("record-chunk -t4 equals -t1 (>1MB plain)", same_chunk)
        same_chunk2 = (rp.returncode == 0 and r2.returncode == 0 and
                       base_out == open(os.path.join(o2, "t_fastqc", "fastqc_data.txt"), "rb").read())
        ok &= check("record-chunk -t2 equals -t1 (>1MB plain)", same_chunk2)

        # 6d. --min_length / --max_length across -t1, -t4 and stdin paths
        lens_dir = os.path.join(root, "lenfilter"); os.mkdir(lens_dir)
        l1 = os.path.join(lens_dir, "t1"); os.mkdir(l1)
        l4 = os.path.join(lens_dir, "t4"); os.mkdir(l4)
        ls = os.path.join(lens_dir, "ls"); os.mkdir(ls)
        extra_len = ["--min_length", "100", "--max_length", "110"]
        rl1 = run(extra_len + ["-t", "1", "--outdir", l1, pf], timeout=60)
        rl4 = run(extra_len + ["-t", "4", "--outdir", l4, pf], timeout=60)
        rls = subprocess.run([BIN] + extra_len + ["-t", "4", "--outdir", ls, "stdin:t.fastq"],
                             input=open(pf, "rb").read(), capture_output=True, timeout=60)
        d1 = open(os.path.join(l1, "t_fastqc", "fastqc_data.txt"), "rb").read()
        d4 = open(os.path.join(l4, "t_fastqc", "fastqc_data.txt"), "rb").read()
        ds = open(os.path.join(ls, "t_fastqc", "fastqc_data.txt"), "rb").read()
        seq_line = [ln for ln in d1.decode().split("\n") if ln.startswith("Total Sequences\t")][0]
        kept = int(seq_line.split("\t")[1])
        len_ok = (rl1.returncode == 0 and rl4.returncode == 0 and rls.returncode == 0 and
                  d1 == d4 == ds and 0 < kept < 40000)
        ok &= check("--min_length/--max_length -t1/-t4/stdin match (kept=%d)" % kept, len_ok)

        # 6d. >50MB variable-length reads: multiple chunks + exact merge + error line numbers
        big = os.path.join(root, "huge.fastq")
        lens = [50, 100, 150, 250, 1000, 77, 333]
        size = 0
        idx = 0
        with open(big, "w") as bf:
            while size < 52_000_000:
                L = lens[idx % len(lens)]
                seq = ("ACGT" * (L // 4 + 1))[:L]
                if idx % 100 == 0 and L >= 12:
                    seq = "AGATCGGAAGAG" + seq[12:]
                if idx % 37 == 0 and L >= 8:
                    seq = seq[:5] + "NNN" + seq[8:]
                q = chr(33 + 20 + (idx % 20)) * L
                rec = "@SIM:1:FCX:1:%d:%d 1:N:0:AT\n%s\n+\n%s\n" % (1101 + idx % 3, idx, seq, q)
                bf.write(rec)
                size += len(rec)
                idx += 1
                if idx % 100 == 0:
                    bf.write("\n")  # blank line between records
                    size += 1
            bf.write("\n\n")  # trailing blank lines
            size += 2
        hd = os.path.join(root, "huge_out"); os.mkdir(hd)
        ho1 = os.path.join(hd, "h1"); os.mkdir(ho1)
        ho4 = os.path.join(hd, "h4"); os.mkdir(ho4)
        rh1 = run(["-t", "1", "--outdir", ho1, big], timeout=60)
        rh4 = run(["-t", "4", "--outdir", ho4, big], timeout=60)
        same_huge = (rh1.returncode == 0 and rh4.returncode == 0 and
                     open(os.path.join(ho1, "huge_fastqc", "fastqc_data.txt"), "rb").read() ==
                     open(os.path.join(ho4, "huge_fastqc", "fastqc_data.txt"), "rb").read())
        ok &= check(">50MB variable-length + blank lines -t4 equals -t1", same_huge)
        # corrupt a midline in the second 16MB chunk; line number must match serial
        with open(big, "r+b") as bf:
            bf.seek(20_000_000)
            window = bf.read(2_000_000)
            rel = window.find(b"\n+\n")
            bad_pos = 20_000_000 + rel + 1
            bf.seek(bad_pos)
            bf.write(b"X")
            # also corrupt a midline in a later chunk; earliest chunk error must win deterministically
            bf.seek(40_000_000)
            window2 = bf.read(2_000_000)
            rel2 = window2.find(b"\n+\n")
            bf.seek(40_000_000 + rel2 + 1)
            bf.write(b"Y")
        with open(big, "rb") as bf:
            bf.seek(bad_pos - 2_000_000)
            before = bf.read(2_000_000)
        has_blank_before = b"\n\n" in before
        bad = os.path.join(hd, "bad.fastq")
        shutil.copy(big, bad)
        be1 = os.path.join(hd, "be1"); os.mkdir(be1)
        be4 = os.path.join(hd, "be4"); os.mkdir(be4)
        re1 = run(["-t", "1", "--outdir", be1, bad], timeout=60)
        re4 = run(["-t", "4", "--outdir", be4, bad], timeout=60)
        def last_line(proc):
            lines = proc.stderr.decode().strip().split("\n")
            for ln in reversed(lines):
                if "Midline" in ln:
                    return ln
            return ""
        same_err_line = (re1.returncode != 0 and re4.returncode != 0 and
                         last_line(re1) == last_line(re4))
        ok &= check("multi-chunk error line number after blank lines matches -t1",
                    same_err_line and has_blank_before, last_line(re4)[-40:])

        # 6e. process substitution / pipe input with -t4 must not reopen and lose magic bytes
        pp = os.path.join(root, "pipe_out"); os.mkdir(pp)
        cmd = "cd %s && %s -t 4 --outdir %s <(cat %s)" % (
            tempfile.gettempdir(), BIN, pp, smoke)
        rp = subprocess.run(["bash", "-c", cmd], capture_output=True, timeout=20)
        pipe_ok = rp.returncode == 0
        if pipe_ok:
            found = []
            for root2, dirs, fs in os.walk(pp):
                if "fastqc_data.txt" in fs:
                    found.append(os.path.join(root2, "fastqc_data.txt"))
            pipe_ok = len(found) == 1 and "Total Sequences\t1000" in open(found[0]).read()
        ok &= check("process substitution -t4 input works", pipe_ok,
                    "rc=%d" % rp.returncode)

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

        # 7. zip report: same files as the directory, reproducible, --noextract / --delete
        zd = os.path.join(root, "zip"); os.mkdir(zd)
        made = {}
        for name, extra in [("both", []), ("again", ["-t", "4"]), ("zip", ["--noextract"]),
                            ("dir", ["--delete"]), ("zip2", ["--noextract", "--delete"])]:
            o = os.path.join(zd, name); os.mkdir(o)
            r = run(extra + ["--outdir", o, smoke])
            made[name] = (r.returncode, sorted(os.listdir(o)))
        layout = made == {
            "both": (0, ["smoke_fastqc", "smoke_fastqc.zip"]),
            "again": (0, ["smoke_fastqc", "smoke_fastqc.zip"]),
            "zip": (0, ["smoke_fastqc.zip"]),
            "dir": (0, ["smoke_fastqc"]),
            "zip2": (0, ["smoke_fastqc.zip"]),
        }
        ok &= check("--noextract/--delete choose zip and directory", layout, "" if layout else repr(made))
        with zipfile.ZipFile(os.path.join(zd, "both", "smoke_fastqc.zip")) as z:
            files = ["smoke_fastqc/" + f for f in ("summary.txt", "fastqc_data.txt", "fastqc.fo")]
            same_zip = (z.testzip() is None and z.namelist() == ["smoke_fastqc/"] + files and
                        all(z.read(f) == open(os.path.join(zd, "both", f), "rb").read() for f in files))
        ok &= check("zip holds the same files as the directory", same_zip)
        zips = [open(os.path.join(zd, d, "smoke_fastqc.zip"), "rb").read() for d in ("both", "again", "zip")]
        ok &= check("zip is reproducible", zips[0] == zips[1] == zips[2])

        # 8. small odd files: a file, stdin and a pipe fed a few bytes at a time must agree
        td = os.path.join(root, "tiny"); os.mkdir(td)
        rnd = random.Random(8)
        odd = []
        for case in range(60):
            text = ""
            for _ in range(rnd.randrange(6)):
                n = rnd.randrange(8)
                rec = ["@r", "".join(rnd.choices("ACGTNacgtn", k=n)), "+", "".join(rnd.choices("!5@+I", k=n))]
                if rnd.random() < 0.1:
                    rec[rnd.randrange(4)] = rnd.choice(["", "X", "+", "@"])
                for ln in rec + [""] * rnd.choice([0, 0, 1, 2]):
                    text += ln + rnd.choice(["\n", "\r\n"])
            tiny = text[:len(text) - rnd.choice([0, 0, 1, 2, 3])].encode()
            got = []
            for way in ("file", "stdin", "pipe"):
                o = os.path.join(td, "%d%s" % (case, way)); os.mkdir(o)
                path = os.path.join(o, "t.fastq")
                name = "stdin:t.fastq" if way == "stdin" else path
                if way == "file":
                    open(path, "wb").write(tiny)
                elif way == "pipe":
                    os.mkfifo(path)
                proc = subprocess.Popen([BIN, "--outdir", o, name], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
                if way == "pipe":
                    try:
                        with open(path, "wb", buffering=0) as f:
                            for i in range(0, len(tiny), 3):
                                f.write(tiny[i:i + 3])
                                time.sleep(0.0003)
                    except BrokenPipeError:
                        pass  # rejected before the end
                err = proc.communicate(tiny if way == "stdin" else None, timeout=20)[1]
                rep = os.path.join(o, "t_fastqc", "fastqc_data.txt")
                got.append((proc.returncode, err, open(rep, "rb").read() if os.path.exists(rep) else None))
            if not got[0] == got[1] == got[2]:
                odd.append(tiny)
        ok &= check("small odd files: file, stdin and slow pipe agree", not odd, repr(odd[:1]) if odd else "")

        # 9. a quality byte that is not ASCII is an error in every path, also where it would not leave the table
        qd = os.path.join(root, "qual"); os.mkdir(qd)
        p = os.path.join(qd, "q.fastq")
        for name, n, count, t in [("short", 100, 50, "1"), ("long", 600, 50, "1"),
                                  ("short, chunks", 100, 9_000, "4"), ("long, chunks", 600, 2_000, "4")]:
            rec = b"@r\n" + b"A" * n + b"\n+\n" + b"I" * n + b"\n"
            for where, qual in [("first", b"\x85" + b"I" * (n - 1)), ("last", b"I" * (n - 1) + b"\xff"),
                                ("all", b"\xc8" * n)]:
                open(p, "wb").write(rec * count + rec.replace(b"I" * n, qual) + rec)
                r = run(["-t", t, "--outdir", qd, p])
                ok &= check("bad quality byte, %s, %s: rejected" % (name, where),
                            r.returncode == 1 and b"not ASCII" in r.stderr and os.listdir(qd) == ["q.fastq"],
                            "rc=%d %r" % (r.returncode, r.stderr[-100:]))
        open(p, "wb").write(b"@r\nACGT\n+\nII\x7fI\n")
        ok &= check("the highest ASCII quality still passes", run(["--outdir", qd, p]).returncode == 0)

        # 10. a file named .gz has to be gzip; other names, and stdin under any name, go by what they hold
        nd = os.path.join(root, "names"); os.mkdir(nd)
        packed = gzip.compress(raw)
        for name, data, want in [("a.fastq.gz", packed, 0), ("b.fastq.GZ", packed, 0), ("c.fastq", packed, 0),
                                 ("d.fastq.gz", b"", 1), ("e.fastq.GZ", raw, 1), ("f.fastq.gz", b"\0\0" + packed[2:], 1),
                                 ("sample_g.z", raw, 0)]:
            p = os.path.join(nd, name)
            open(p, "wb").write(data)
            r = run(["--outdir", nd, p])
            ok &= check("%s of %d bytes: exit %d" % (name, len(data), want),
                        r.returncode == want and (want == 0 or b"gzip data" in r.stderr), "rc=%d" % r.returncode)
        got = []
        for data in (raw, packed):
            r = run(["--outdir", nd, "stdin:s.fastq.gz"], input=data)
            got.append((r.returncode, open(os.path.join(nd, "s_fastqc", "fastqc_data.txt"), "rb").read()))
        ok &= check("stdin:NAME.gz takes text and gzip", got[0] == got[1] and got[0][0] == 0)

        # 11. stdin is streamed. A small parent, since a child's peak starts at its parent's.
        big = os.path.join(root, "big.gz")
        open(big, "wb").write(gzip.compress(raw * (200_000_000 // len(raw)), 1))
        peak = subprocess.run([sys.executable, "-I", "-c", """if 1:
            import os, subprocess, sys
            p = subprocess.Popen(sys.argv[2:], stdin=open(sys.argv[1], "rb"))
            _, status, usage = os.wait4(p.pid, 0)
            print(status, usage.ru_maxrss // 1024)""", big, BIN, "--outdir", nd, "stdin:big.fastq"],
            capture_output=True, timeout=60).stdout.split()
        ok &= check("200 MB of text on stdin takes under 100 MB", peak[0] == b"0" and int(peak[1]) < 100, repr(peak))

        # 12. bad option values are errors
        missing = os.path.join(root, "missing.txt")
        for opts, want in [(["-a", missing], 1), (["-c", missing], 1), (["-a", root], 1), (["-c", root], 1),
                           (["-t", "abc"], 2), (["-t", "2x"], 2), (["-t", "-1"], 2), (["-t", ""], 2),
                           (["-t", "99999999999999999999"], 2), (["--dup_length", "10abc"], 2),
                           (["--min_length", "99999999999999999999"], 1),
                           (["-t", "2"], 0), (["--dup_length", "30"], 0)]:
            r = run(["--outdir", nd] + opts + [smoke])
            ok &= check("%s: exit %d" % (" ".join(opts).replace(root, "DIR"), want), r.returncode == want,
                        "rc=%d %r" % (r.returncode, r.stderr[-100:]))
        for opt in ["-a", "-c", "-t", "--dup_length"]:
            r = run(["--outdir", nd, smoke, opt])
            ok &= check(opt + " without a value: exit 2", r.returncode == 2, "rc=%d" % r.returncode)

        # 13. -a and -c are used, and as in FastQC lowercase matches as a contaminant but not as an adapter
        lists = os.path.join(root, "list.txt")
        p = os.path.join(nd, "ad.fastq")
        open(p, "w").write("@r\nACGTACGTACAGATCGGAAGAGACGTACGTACGTACGTACGT\n+\n%s\n" % ("I" * 42) * 100)
        rep = os.path.join(nd, "ad_fastqc", "fastqc_data.txt")
        for seq, want in [("AGATCGGAAGAG", "100.0"), ("AGATCGGAAG", "100.0"), ("agatcggaagag", "0.0"), ("agatcggaag", "0.0")]:
            open(lists, "w").write("# a comment\nMine\t%s\n" % seq)
            r = run(["--outdir", nd, "-a", lists, p])
            part = open(rep).read().split(">>Adapter Content")[1].split("\n>>END")[0].split("\n")
            ok &= check("-a with %s: %s%%" % (seq, want), r.returncode == 0 and part[1] == "#Position\tMine"
                        and part[-1].split("\t")[1] == want, repr(part[-1]))
        for seq in ["ACGTACGTACAGATCGGAAGAGACGTACGT", "acgtacgtacagatcggaagagacgtacgt"]:
            open(lists, "w").write("Mine\t%s\n" % seq)
            r = run(["--outdir", nd, "-c", lists, p])
            ok &= check("-c with " + seq[:4] + " finds it", r.returncode == 0 and "Mine (100% over 30bp)" in open(rep).read())

        # 14. a report file that can't be written is an error
        for name in ["fastqc_data.txt", "summary.txt", "fastqc.fo"]:
            od = os.path.join(root, "blocked_" + name)
            os.makedirs(os.path.join(od, "smoke_fastqc", name))
            r = run(["--outdir", od, smoke])
            ok &= check(name + " can't be written: exit 1", r.returncode == 1 and name.encode() in r.stderr, "rc=%d" % r.returncode)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ALL OK" if ok else "SOME FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
