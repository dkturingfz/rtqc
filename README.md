# rtqc

**FastQC-compatible sequencing quality-control tool written in [Rattle](https://github.com/anthropics/rattle) — verified end-to-end.**

用 Rattle 重写的 FASTQ 测序质控工具：完整复刻原版 FastQC v0.13.0 的 12 个标准模块，
输出与 MultiQC 兼容的 `fastqc_data.txt` / `summary.txt`，并带 AnTT 形式化规约与证明。

> rtqc = **R**attle + Quali**t**y **C**ontrol（也读作 “right QC”）
> 权威基准：FastQC v0.13.0（Java 原版）—— 黄金测试要求输出逐字节一致。

## 状态

| 阶段 | 内容 | 状态 |
|---|---|---|
| **M1** | **算法规约：12 模块算法、阈值、输出格式、边界语义的源码级核对** | ✅ 完成 |
| M2 | 一期：单文件 + 模块 1/2/4/5/7/8 + 黄金 diff 为零 + 规约 | ✅ 功能完成：黄金 7/7 逐字节一致（**Java FastQC v0.13.0 基线**）；stdin(`stdin:NAME`)、`--nogroup`/`--outdir`/`--phred64`、错误路径对齐 ✓；已验证并接入 19 个纯函数（`core.rt`：count、upper_byte、gc_percent、count_a/c/g/t/n、seq_len、gc_count、sum_u64、median_length、pos_percentile、pos_mean_parts、percentile_of、group_percentile_parts、group_mean_value、linear_interval、make_groups）；全部统计/分组纯函数已迁入 plain Rattle 并带 AnTT 规约与证明 |
| M3 | 二期：Per tile、Per sequence GC content（理论分布）、Adapter Content、Kmer Content（`--kmers` 开启，默认禁用）+ Casava tile 头解析 | ✅ 完成：模块 3/6/11 纳入黄金逐字节对比 7/7 全过；Kmer 启用路径与启用 kmer 的 FastQC v0.13.0 对比一致；`--nogroup`/`--phred64` 回归通过 |
| M4 | 二期：Sequence Duplication Levels、Overrepresented sequences（151 条内置 contaminant、自定义 `-a/-c` 库、`--dup_length`、10 万唯一序列冻结与迭代外推、`fastqc.fo`） | ✅ 完成：全部 12 模块中的 11 个默认模块纳入黄金比对比，7/7 逐字节一致（含并列排序、空文件 NaN、外推边界） |
| M5 | 三期：gzip 输入（复用 Rattle `examples/zlib` 已验证 inflate，独立解压线程，支持多成员 gzip） | ✅ 完成：单成员/多成员 `.gz` 全模块逐字节一致；单文件 gzip 118.2 MB/s > FastQC-Rust 92.3 MB/s |
| M6 | 三期：多文件、目录输入、`--casava`/`--nofilter`、`--dup_length`、`fastqc.fo`、SIMD 热路径、模块级 + 文件级线程并行、性能达标 | ✅ 完成；98.25GB 十文件套件（含长读，冷盘）实测超过 FastQC-Rust v1.1.1 与 Sequali 1.0.2（见 [docs/PERFORMANCE.md](docs/PERFORMANCE.md)）：rtqc 单线程 429.6 MB/s、4 线程 458.3 MB/s（每核 114.6）；FastQC-Rust 364.4 / 438.8（每核 109.7）；Sequali 280.9 / 402.0（每核 40.2）；长读 1GB rtqc 460.6 > FastQC-Rust 400.9 > Sequali 291.6；Rattle zlib 569.6 MB/s > zlib-rs 493.5 MB/s |

### 本地运行 / 测试

```sh
bazel build //:rtqc                     # 编译 + 证明检查
./bazel-bin/rtqc tests/fastq/smoke.fastq  # 输出到 ./smoke_fastqc/{fastqc_data.txt,summary.txt}
python3 tests/compare_golden.py         # 与 FastQC v0.13.0 黄金输出逐字节比对
```

## 文档

- [DESIGN.md](DESIGN.md) — 总体设计：目标、参考实现调研、架构、里程碑、性能策略
- [docs/modules/README.md](docs/modules/README.md) — 模块规约索引（12 模块 + 解析器 + 全局规则）
- [docs/modules/14-format-rules.md](docs/modules/14-format-rules.md) — 全局规则：阈值表、分组函数、数值格式化、边界行为（已源码级确认）

## 项目结构（规划）

```
src/         Rattle 代码 + 契约（.rt）
specs/       AnTT 数学定义
proofs/      AnTT 证明（default_tactic / Invariants）
tests/       黄金数据 + 与原版 diff 脚本
docs/        设计文档与模块规约
```
