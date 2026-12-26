# rtqc

**FastQC-compatible sequencing quality-control tool written in [Rattle](https://github.com/anthropics/rattle), with proofs for FASTQ record parsing, gzip decoding and part of the statistics.**

用 Rattle 重写的 FASTQ 测序质控工具：完整复刻原版 FastQC v0.13.0 的 12 个标准模块，
输出与 MultiQC 兼容的 `fastqc_data.txt` / `summary.txt`。
FASTQ 切分、gzip 解码和一部分统计计算有形式化证明，范围见[下文](#哪些有形式化证明)。

> rtqc = **R**attle + Quali**t**y **C**ontrol（也读作 “right QC”）
> 权威基准：FastQC v0.13.0（Java 原版）—— 黄金测试要求输出逐字节一致。

## 功能

- FastQC v0.13.0 的全部 12 个模块；Kmer Content 与原版一样默认关闭，用 `--kmers` 开启。
- 输入：FASTQ、`.gz`（含多成员）、stdin、多文件、目录、`--casava`。
- 输出：`fastqc_data.txt`、`summary.txt` 和 zip，可直接交给 MultiQC；不生成 HTML 报告。
- 单文件也能多线程（`-t N`），任意线程数结果相同；内存不随文件大小增长。

## 速度对比

同一台机器、同一份文件，rtqc v0.1.9 用时及相对各工具**快多少倍**（其他工具用时 ÷ rtqc 用时）：

**单线程（`-t 1`）**

| 输入 | rtqc | 比 FastQC v0.13.0（Java） | 比 falco 2.0.4 | 比 FastQC-Rust 1.1.1 | 比 Sequali 1.0.2 |
|---|---:|---:|---:|---:|---:|
| 短读 FASTQ，319 MB | 1.02s | **11×** | 1.0× | 1.4× | 2.1× |
| 短读 `.gz`，170 MB | 1.08s | **12×** | 1.8× | 2.3× | 3.0× |
| 长读 FASTQ，100 MB | 0.37s | **11×** | 1.7× | 2.2× | 15× |
| 长读 `.gz`，53 MB | 0.46s | **13×** | 1.8× | 2.4× | 14× |

**4 线程（`-t 4`）**

| 输入 | rtqc | 比 FastQC v0.13.0（Java） | 比 falco 2.0.4 | 比 FastQC-Rust 1.1.1 | 比 Sequali 1.0.2 |
|---|---:|---:|---:|---:|---:|
| 短读 FASTQ，319 MB | 0.44s | **12×** | 1.1× | 2.5× | 4.9× |
| 短读 `.gz`，170 MB | 0.67s | **7.7×** | 1.7× | 1.7× | 3.7× |
| 长读 FASTQ，100 MB | 0.25s | **13×** | 1.3× | 2.3× | 22× |
| 长读 `.gz`，53 MB | 0.31s | **13×** | 2.0× | 2.1× | 20× |

- 环境：4 vCPU 云主机（Xeon 2.60GHz），热缓存，交错运行取中位数；该机器波动约 20%，1.1× 应视为持平。
- 数据是合成的，短读 100bp、长读 25kb。文件较小，FastQC 的启动和轮询等待（约 1 秒）占一部分，文件越大倍数会有变化。
- 各工具都用默认设置，工作量不完全相同：其他工具还会生成 HTML 报告，Sequali 的统计模块也不同；
  `.gz` 时 rtqc 的解码线程不计入 `-t`。
- 用时、CPU、内存和 98 GB 套件的结果见 [docs/PERFORMANCE.md](docs/PERFORMANCE.md)。

## 哪些有形式化证明

`bazel build` 会检查全部证明，任何一条不成立都无法构建；其前提见 [Rattle 的信任假设](https://github.com/anthropics/rattle/blob/main/rattle/docs/THREAT_MODEL.md)。

| 部分 | 证明了什么 |
|---|---|
| 整个程序 | 内存安全，没有未定义行为。这不排除报错退出，也不说明结果正确 |
| FASTQ 切分（`src/fastq.rt`，含 SIMD 换行查找） | 空行、四行记录、`@`/`+` 检查、`\r\n` 和截断都符合 `specs/Fastq.antt` 的规则 |
| gzip 解码（[zstream-rt](https://github.com/dkturingfz/zstream-rt)） | 输出等于其参考解码器对整个输入的结果，与输入如何分段无关；证明在该项目中 |
| 由计数算出结果（`src/core.rt`） | 位置分组、每组质量的均值和分位数、中位长度、%GC 符合 `specs/Lib.antt` 的定义 |

**没有功能证明的：** 逐条 read 的计数（碱基、质量、GC、接头、重复序列、k-mer 等，含其中的 SIMD 代码）、
多线程合并、其余模块的计算、报告输出和命令行。这些靠与 FastQC v0.13.0 逐字节对比的黄金测试、
回归测试和随机差分测试来检查，不是证明。规约本身是否与 FastQC 一致，也由这些测试检查，不在证明范围内。

## 使用

### 预编译 Release 运行要求

- 平台：**仅支持 x86_64 Linux**（静态链接，无动态库依赖；无需安装 Java / Rattle / Bazel）。
- CPU：需要支持 **x86-64-v3**（AVX2 / FMA / BMI / LZCNT / POPCNT 等；约 Intel Haswell 2013 起 / AMD Zen 2017 起）。
  更老的 x86_64 CPU 可能无法运行（非法指令 `SIGILL`）。
- 不支持 ARM64、macOS 和原生 Windows，从源码构建也不行：Rattle 编译器目前只能生成 x86-64 Linux 程序。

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

## 项目结构

```
src/         Rattle 代码 + 契约（.rt）
specs/       AnTT 数学定义
proofs/      AnTT 证明（Lib：`src/core.rt`；Fastq：`src/fastq.rt`；Invariants：循环不变式）
tests/       黄金数据 + 与原版 diff 脚本
docs/        设计文档与模块规约
```

## License

rtqc is licensed under the [GNU General Public License v3.0](LICENSE).
