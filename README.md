# rtqc

**FastQC-compatible sequencing quality-control tool written in [Rattle](https://github.com/anthropics/rattle) — with formally verified core statistics functions.**

用 Rattle 重写的 FASTQ 测序质控工具：完整复刻原版 FastQC v0.13.0 的 12 个标准模块，
输出与 MultiQC 兼容的 `fastqc_data.txt` / `summary.txt`；核心统计函数和 FASTQ 切分规则带 AnTT 形式化规约与证明。

> rtqc = **R**attle + Quali**t**y **C**ontrol（也读作 “right QC”）
> 权威基准：FastQC v0.13.0（Java 原版）—— 黄金测试要求输出逐字节一致。

## 状态

| 阶段 | 内容 | 状态 |
|---|---|---|
| **M1** | **算法规约：12 模块算法、阈值、输出格式、边界语义的源码级核对** | ✅ 完成 |
| M2 | 一期：单文件 + 模块 1/2/4/5/7/8 + 黄金 diff 为零 + 规约 | ✅ 功能完成：黄金 7/7 逐字节一致（**Java FastQC v0.13.0 基线**）；stdin(`stdin:NAME`)、`--nogroup`/`--outdir`/`--phred64`、错误路径对齐 ✓；已验证并接入 19 个纯函数（`core.rt`：count、upper_byte、gc_percent、count_a/c/g/t/n、seq_len、gc_count、sum_u64、median_length、pos_percentile、pos_mean_parts、percentile_of、group_percentile_parts、group_mean_value、linear_interval、make_groups）；全部统计/分组纯函数已迁入 plain Rattle 并带 AnTT 规约与证明 |
| M3 | 二期：Per tile、Per sequence GC content（理论分布）、Adapter Content、Kmer Content（`--kmers` 开启，默认禁用）+ Casava tile 头解析 | ✅ 完成：模块 3/6/11 纳入黄金逐字节对比 7/7 全过；Kmer 启用路径与启用 kmer 的 FastQC v0.13.0 对比一致；`--nogroup`/`--phred64` 回归通过 |
| M4 | 二期：Sequence Duplication Levels、Overrepresented sequences（151 条内置 contaminant、自定义 `-a/-c` 库、`--dup_length`、10 万唯一序列冻结与迭代外推、`fastqc.fo`） | ✅ 完成：全部 12 模块中的 11 个默认模块纳入黄金比对比，7/7 逐字节一致（含并列排序、空文件 NaN、外推边界） |
| M5 | 三期：gzip 输入（流式 inflate、独立解码线程+解析流水线、CRC/ISIZE 校验、多成员 gzip） | ✅ 完成：单成员/多成员 `.gz` 全模块逐字节一致；解码用带证明的 [zstream-rt](https://github.com/dkturingfz/zstream-rt)，内存不随文件增长 |
| M6 | 三期：多文件、目录输入、`--casava`/`--nofilter`、`--dup_length`、`fastqc.fo`、SIMD 热路径、单遍读取记录切块数据并行 + 文件级线程并行、性能达标 | ✅ 完成；98.25GB 十文件套件（含长读，冷盘）rtqc 单线程 **422.3 MB/s** / 4 线程 **447.6 MB/s**（每核 111.9），超过 FastQC-Rust v1.1.1（364.4 / 438.8，每核 109.7）与 Sequali 1.0.2（280.9 / 402.0，每核 40.2）；1GB 单文件单线程短读 **615.2 MB/s**、长读 **950.4 MB/s**，`-t4` 短读 **1617.3 MB/s**、长读 **2274.9 MB/s**；Rattle zlib 569.6 MB/s > zlib-rs 493.5 MB/s |

### 预编译 Release 运行要求

- 平台：**x86_64 Linux**（静态链接，无动态库依赖；无需安装 Java / Rattle / Bazel）。
- CPU：需要支持 **x86-64-v3**（AVX2 / FMA / BMI / LZCNT / POPCNT 等；约 Intel Haswell 2013+ / AMD Zen+）。
  更老的 x86_64 CPU 可能无法运行（非法指令 `SIGILL`）。
- ARM64 Linux / macOS / Windows 需要从源码重新构建。

### 本地运行 / 测试

```sh
bazel build //:rtqc                     # 编译 + 证明检查
./bazel-bin/rtqc tests/fastq/smoke.fastq  # 输出到 tests/fastq/ 下的 smoke_fastqc/ 与 smoke_fastqc.zip
python3 tests/compare_golden.py         # 与 FastQC v0.13.0 黄金输出逐字节比对
python3 tests/test_correctness.py       # 边界/错误路径回归（CRC、.gz 切块、死锁、limits、casava、zip 等）
python3 tests/fuzz_diff.py --cases 30   # 随机差分：-t1/2/3/4、stdin、.gz、双文件结果必须一致
```

输出：默认同时写 `<name>_fastqc/` 目录和 `<name>_fastqc.zip`（内容相同）；`--noextract` 只写 zip，
`--delete` 只写目录。不生成 HTML。

`-t N` / `--threads N`（默认 1）是并行计算线程预算：单文件时对大文件（含 `.gz`）做分块并行统计，并按预算并发
渲染报告模块；多个文件一起处理时，`N` 平均分给同一批同时处理的文件（如两文件 `-t 4` 各 2 线程，
每个文件至少分到 1 线程），报告渲染并发数也不超过所分预算；`-t 1` 下逐文件串行。该计数不含读取
线程，也不含每个 `.gz` 文件另有的一个解码线程（它占用 CPU，在集群上申请核数时请预留）。

`fuzz_diff.py --java /path/to/fastqc` 会同时与 FastQC v0.13.0 原版对比；失败用例会打印 seed，用
`--seed N --cases 1` 复现。发布 Release 后，GitHub Actions 会自动对发布的二进制跑以上三个脚本。

### 构建环境

- `MODULE.bazel` 默认把 Rattle 当作同级目录 `../rattle-main/rattle`（即 `your-work/rattle-main/rattle` 与 `your-work/rtqc`）。
- 若 Rattle 在其他路径，不需要改仓库文件，直接覆盖仓库：
  ```sh
  bazel build //:rtqc --override_module=rattle=/path/to/rattle
  ```
- gzip 解码库 zstream-rt 由 Bazel 按 `MODULE.bazel` 中固定的提交从 GitHub 下载；要用本地检出，加
  `--override_module=zstream=/path/to/zstream-rt`。它的证明依赖 Rattle 提交 `3237c149`，换用其他版本可能无法通过。
- `.bazelrc` 中的本地 distdir / downloader 路径均使用 `%workspace%`，不依赖固定用户名路径。

## 文档

- [DESIGN.md](DESIGN.md) — 总体设计：目标、参考实现调研、架构、里程碑、性能策略
- [docs/modules/README.md](docs/modules/README.md) — 模块规约索引（12 模块 + 解析器 + 全局规则）
- [docs/modules/14-format-rules.md](docs/modules/14-format-rules.md) — 全局规则：阈值表、分组函数、数值格式化、边界行为（已源码级确认）

## 项目结构（规划）

```
src/         Rattle 代码 + 契约（.rt）
specs/       AnTT 数学定义
proofs/      AnTT 证明（default_tactic / Invariants / Fastq：`src/fastq.rt` 的规则）
tests/       黄金数据 + 与原版 diff 脚本
docs/        设计文档与模块规约
```

## License

rtqc is licensed under the [GNU General Public License v3.0](LICENSE).
