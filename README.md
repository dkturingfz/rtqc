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
| M4–M6 | 哈希模块（duplication/overrepresented + 自定义接头库）、gzip、多文件与性能（目标：超过 FastQC-Rust v1.1） | 规划中 |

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
