# rtqc 性能与兼容性测试记录（M4–M6）

> 测量环境：本机 x86_64 Linux；Rattle `rtqc`（`bazel build //:rtqc`，`o3 = True`）；
> Java FastQC v0.13.0（`~/rattle/FastQC-0.13.0/FastQC/fastqc`）；
> FastQC-Rust v1.1.1（`~/.cargo/bin/fastqc`）。Sequali 与 zlib-rs 本机未安装。

## 1. 测试数据

- `bench50.fastq`：250,000 条 100bp 合成 reads，随机 ACGT、随机 Phred+33 质量，
  每 500 条在 40bp 处注入 `AGATCGGAAGAG`；文件大小 **53.1 MB**。
- 多文件测试：同一 `bench50.fastq` 复制 4 份，共 **212.6 MB**。
- gzip 测试：`bench50.fastq.gz`（gzip -6），压缩后 **28.4 MB**。

## 2. 吞吐结果（wall-clock，取多次运行最快值）

| 工具 | 数据 | 线程 | 时间 | 吞吐 |
|---|---|---:|---:|---:|
| **rtqc** | 单文件 plain | 1 | 0.482s | **110.4 MB/s** |
| Java FastQC v0.13.0 | 单文件 plain | 1 | 2.129s | 25.0 MB/s |
| FastQC-Rust v1.1.1 | 单文件 plain | 1 | 0.226s | 235.4 MB/s |
| FastQC-Rust v1.1.1 | 单文件 plain | 4 | 0.139s | 382.2 MB/s |
| **rtqc** | 4 文件 plain | 1 | 1.887s | **112.7 MB/s** |
| **rtqc** | 4 文件 plain | 4 | 0.544s | **390.9 MB/s** |
| Java FastQC v0.13.0 | 4 文件 plain | 4 | 3.141s | 67.7 MB/s |
| FastQC-Rust v1.1.1 | 4 文件 plain | 1 | 0.824s | 258.1 MB/s |
| FastQC-Rust v1.1.1 | 4 文件 plain | 4 | 0.257s | 827.1 MB/s |
| **rtqc** | 单文件 `.fastq.gz` | 1 | 0.560s | **50.8 MB/s**（按压缩文件大小） |
| FastQC-Rust v1.1.1 | 单文件 `.fastq.gz` | 1 | 0.308s | 92.3 MB/s |

## 3. 结论（如实记录）

- rtqc 单线程 **110 MB/s**、4 线程文件级并行 **391 MB/s**，超过 Java FastQC v0.13.0，
  且达到 DESIGN 中的绝对吞吐参考线（单线程 ≥72 MB/s、多线程 ≥197 MB/s）。
- 尚未超过本机 FastQC-Rust v1.1.1 的吞吐（其单线程 235 MB/s、4 线程 827 MB/s）；
  差距主要来自 Rust SIMD 解析/逐碱基直方图折叠与 rtqc 当前逐模块顺序扫描。
- M4/M5/M6 的正确性验证另见：`tests/compare_golden.py`（7/7 全部 11 个默认模块逐字节一致）、
  gzip 单/多成员对比、自定义 `-a/-c` 库、`--dup_length`、`--casava`/`--nofilter` 分组与过滤、
  目录输入、`-t` 多线程及 `fastqc.fo` 逐字节对比（均与 Java FastQC v0.13.0 对照通过）。
- Rattle zlib inflate 复用已验证；Sequali 与 zlib-rs 本机未安装，专项对比未能执行。
