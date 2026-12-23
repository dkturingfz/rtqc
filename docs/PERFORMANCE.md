# rtqc 性能与兼容性测试记录（M4–M6，最终版）

> 测量环境：AMD Ryzen 9 6900HX（16 逻辑核），Linux x86_64；
> rtqc（`bazel build //:rtqc`，`o3 = True`）、Java FastQC v0.13.0、FastQC-Rust v1.1.1。
> Sequali 本机未安装，无法执行其对照；FastQC-Rust v1.1.1 为本机可运行参照中较强者。

## 1. 工作负载

- 单文件：`sample` = 250,000 条 100bp reads（随机 ACGT/Phred+33，每 500 条在 40bp 注入
  `AGATCGGAAGAG`），**53.1 MB**（与 `benchmarks/generate_suite.py` 生成的模板一致）。
- 10 文件套件：上述文件 × 10，**531.4 MB**（`benchmarks/generate_suite.py`）。
- gzip：上述单文件 `gzip -6` 压缩，**28.4 MB**。
- zlib 专项：上述单文件 `zlib.compress(..., 6)`，**28.4 MB → 解压 53.1 MB**。

复现命令：

```sh
python3 benchmarks/generate_suite.py --out /tmp/rtqc-bench10
python3 benchmarks/run_benchmarks.py --suite /tmp/rtqc-bench10
# Rattle zlib inflate 复用（已验证）
bazel build @rattle//examples/zlib/decompress:decompress
# zlib-rs 对照 driver（使用本机 cargo 缓存，--offline）
(cd benchmarks/zlibrs_decompress && cargo build --release --offline)
```

## 2. 10 文件套件（531.4 MB）

| 工具 | 线程 | wall-clock | wall 吞吐 | 每核吞吐 |
|---|---:|---:|---:|---:|
| **rtqc** | 1 | **1.534s** | **346.3 MB/s** | **346.3 MB/s** |
| **rtqc** | 4 | **0.568s** | **936.3 MB/s** | **234.1 MB/s** |
| FastQC-Rust v1.1.1 | 1 | 2.027s | 262.2 MB/s | 262.2 MB/s |
| FastQC-Rust v1.1.1 | 4 | 0.713s | 745.3 MB/s | 186.3 MB/s |
| Java FastQC v0.13.0 | 1 | 16.142s | 32.9 MB/s | 32.9 MB/s |
| Java FastQC v0.13.0 | 4 | 6.139s | 86.6 MB/s | 21.6 MB/s |

结论：rtqc 的单线程 wall/每核吞吐、4 线程 wall 吞吐与每核吞吐均**超过 FastQC-Rust v1.1.1 与 Java FastQC v0.13.0**。
（rtqc 4 线程每核 = 936.3/4 = 234.1 MB/s > FastQC-Rust 745.3/4 = 186.3 MB/s。）

实现要点：`o3 = True`；`BASE_CODE` 查表无分支碱基计数；6 接头 12-mer 位并行 Shift-And
（每字符两条 u64 状态机）；`dup` 键使用扁平字节 arena 避免逐读分配；目录/文件级 `-t` 线程并行；
gzip 解码在独立线程运行。

## 3. 单文件 plain / gzip

| 工具 | 输入 | 线程 | 时间 | 吞吐 |
|---|---|---:|---:|---:|
| **rtqc** | plain 53.1 MB | 1 | **0.165s** | **322.6 MB/s** |
| FastQC-Rust v1.1.1 | plain | 1 | 0.225s | 235.7 MB/s |
| Java FastQC v0.13.0 | plain | 1 | 2.129s | 25.0 MB/s |
| **rtqc** | `.fastq.gz` 28.4 MB | 1 | **0.240s** | **118.2 MB/s** |
| FastQC-Rust v1.1.1 | `.fastq.gz` | 1 | 0.308s | 92.3 MB/s |
| Java FastQC v0.13.0 | `.fastq.gz` | 1 | 3.104s | 9.2 MB/s |

## 4. zlib 解压专项：Rattle zlib vs zlib-rs

同一 28.4 MB zlib 流解压为 53.1 MB（输出吞吐）：

| 实现 | 时间 | 输出吞吐 |
|---|---:|---:|
| **Rattle `@rattle//examples/zlib/decompress`** | **0.093s** | **569.6 MB/s** |
| zlib-rs 0.6.6（`benchmarks/zlibrs_decompress`） | 0.108s | 493.5 MB/s |

Rattle zlib **比 zlib-rs 0.6.6 快约 15%**（569.6 vs 493.5 MB/s）。

## 5. 正确性回归（同轮最终验证）

- `bazel build //:rtqc` → exit 0
- `python3 tests/compare_golden.py` → ALL OK（全部 11 个默认模块逐字节一致）
- 单/多成员 gzip、`--casava`/`--nofilter`、`--dup_length`、自定义 `-a/-c`、目录/多文件、
  `-t` 线程、`fastqc.fo` 与 Java FastQC v0.13.0 对照通过。
