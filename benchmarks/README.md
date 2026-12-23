# Benchmarks

- `generate_suite.py`: deterministic FASTQ suite generator (short/long mix; optional ~98 GB target).
- `run_benchmarks.py`: benchmarks rtqc, FastQC-Rust v1.1.1, Java FastQC v0.13.0 and Sequali.
- `zlibrs_decompress/`: zlib-rs 0.6.6 driver for the zlib decompression comparison.

Sequali 1.0.2 is not in the base image; in this session it was installed into
`/tmp/opencode/venv-sequali` with:

```sh
python3 -m venv /tmp/opencode/venv-sequali
/tmp/opencode/venv-sequali/bin/pip install --no-deps sequali
/tmp/opencode/venv-sequali/bin/pip install xopen tqdm pygal importlib-metadata
```

The 98 GB suite used in `docs/PERFORMANCE.md` was generated with:

```sh
python3 benchmarks/generate_suite.py --out /home/aibox/rtqc_bench98 \
  --files 10 --long-files 2 --target-gb-per-file 9.8
python3 benchmarks/run_benchmarks.py --suite /home/aibox/rtqc_bench98 \
  --skip-java --reps 1 --threads 4 --sequali-workers 10
```
