# rtqc 性能与兼容性测试记录（M4–M6，最终版）

> 测量环境：AMD Ryzen 9 6900HX（16 逻辑核），54GiB RAM，Linux x86_64；
> rtqc（`bazel build //:rtqc`，`o3 = True`）、Java FastQC v0.13.0、FastQC-Rust v1.1.1、
> Sequali 1.0.2。
>
> Sequali 通过 `/tmp/opencode/venv-sequali/bin/sequali` 安装使用（本机基础镜像未预装）；
> 安装记录见 `benchmarks/README.md`。

## 1. 工作负载与复现

- **98 GB 十文件套件**（本轮实测）：`sample0..7` 为短读模板（250k × 100bp，每 500 条注入
  `AGATCGGAAGAG`，53.1MB 模板重复 185 次，每文件 **9.831 GB**）；`sample8..9` 为长读模板
  （2,000 × 25kb，96MB 模板重复 98 次，每文件 **9.803 GB**）；合计 **98.251 GB**。
  生成命令：
  ```sh
  python3 benchmarks/generate_suite.py --out /home/aibox/rtqc_bench98 \
    --files 10 --long-files 2 --target-gb-per-file 9.8
  ```
  每次基准前用 `posix_fadvise(POSIX_FADV_DONTNEED)` 清掉 10 个文件的页缓存（冷盘口径）。
- **1 GB 单文件稳定吞吐**：短读 `bench1g.fastq`（1,009.6 MB）与长读 `long1g.fastq`
  （1,000.3 MB）。
- **531 MB 十文件套件**：`benchmarks/generate_suite.py` 默认输出（10 × 53.1 MB）。
- **gzip / zlib 专项**：`bench50.fastq.gz`（28.4 MB）、`bench50.zlib`（28.4 MB → 53.1 MB）。
- 复现脚本：`benchmarks/generate_suite.py`、`benchmarks/run_benchmarks.py`、
  `benchmarks/zlibrs_decompress/`。

## 2. 98.251 GB 十文件套件（冷盘，含 2 个长读文件）

| 工具 | 线程 | wall-clock | wall 吞吐 | 每核吞吐 |
|---|---:|---:|---:|---:|
| **rtqc** | 1 | **253.4s** | **387.8 MB/s** | **387.8 MB/s** |
| **rtqc** | 4 | **221.1s** | **444.5 MB/s** | **111.1 MB/s** |
| FastQC-Rust v1.1.1 | 1 | 269.62s | 364.4 MB/s | 364.4 MB/s |
| FastQC-Rust v1.1.1 | 4 | 223.93s | 438.8 MB/s | 109.7 MB/s |
| Sequali 1.0.2 | 1（逐文件串行） | 349.8s | 280.9 MB/s | 280.9 MB/s |
| Sequali 1.0.2 | 10 进程并行 | 244.36s | 402.0 MB/s | 40.2 MB/s |

结论：

- **单线程**：rtqc wall 387.8 MB/s > FastQC-Rust 364.4 > Sequali 280.9 MB/s；
  每核吞吐同样领先。
- **多线程**：rtqc wall 444.5 MB/s > FastQC-Rust 438.8 > Sequali 402.0 MB/s；
  rtqc 每核 111.1 MB/s > FastQC-Rust 109.7 > Sequali 40.2 MB/s。
- Sequali 一次只接受一个输入文件；其多线程口径按 10 个单线程进程并行跑完整个十文件套件测得。
- 实测基线文件保留在 `/home/aibox/rtqc_bench98/`（可通过上面的生成命令复现）。

## 3. 1 GB 稳定单线程吞吐（短读 / 长读）

| 工具 | 短读 `bench1g` | 长读 `long1g` |
|---|---:|---:|
| **rtqc** | **555.5 MB/s** | **520.7 MB/s** |
| Sequali 1.0.2 | 353.2 MB/s | 291.6 MB/s |
| FastQC-Rust v1.1.1 | 331.7 MB/s | 400.9 MB/s |
| Java FastQC v0.13.0 | 25.0 MB/s（53MB 文件测） | 7.5 MB/s |

长读场景 rtqc 同样超过 Sequali（520.7 vs 291.6 MB/s）和 FastQC-Rust（520.7 vs 400.9 MB/s）。

## 4. 531 MB 十文件套件（热缓存）

| 工具 | 线程 | wall-clock | wall 吞吐 | 每核吞吐 |
|---|---:|---:|---:|---:|
| **rtqc** | 1 | **1.070s** | **496.6 MB/s** | **496.6 MB/s** |
| **rtqc** | 4 | **0.427s** | **1245.5 MB/s** | **311.4 MB/s** |
| FastQC-Rust v1.1.1 | 1 | 2.033s | 261.4 MB/s | 261.4 MB/s |
| FastQC-Rust v1.1.1 | 4 | 0.707s | 751.2 MB/s | 187.8 MB/s |
| Sequali 1.0.2 | 1（10 文件串行） | 11.474s | 46.3 MB/s | 46.3 MB/s |
| Sequali 1.0.2 | 10 文件并行 | 1.359s | 390.9 MB/s | 39.1 MB/s |

## 5. gzip 与 zlib 解压专项

| 工具 | 输入 | 线程 | 时间 | 吞吐 |
|---|---|---:|---:|---:|
| **rtqc**（流式解码） | `bench50.fastq.gz` 28.4 MB | 1 | **0.184s** | **154.5 MB/s**（压缩字节） |
| FastQC-Rust v1.1.1 | 同上 | 1 | 0.161s | 176.6 MB/s |
| Java FastQC v0.13.0 | 同上 | 1 | 3.104s | 9.2 MB/s |

流式 gzip 路径解码线程与解析线程通过有界通道重叠执行；212.6 MB 解压输出（113.6 MB `.gz`）实测峰值 RSS 62.5 MB，
内存不随文件大小增长，并校验每个 member 的 CRC32 / ISIZE。

zlib 解压专项（28.4 MB zlib → 53.1 MB，输出吞吐）：

| 实现 | 时间 | 输出吞吐 |
|---|---:|---:|
| **Rattle `@rattle//examples/zlib/decompress`** | **0.093s** | **569.6 MB/s** |
| zlib-rs 0.6.6（`benchmarks/zlibrs_decompress`） | 0.108s | 493.5 MB/s |

Rattle zlib 比 zlib-rs 0.6.6 快约 **15%**（569.6 vs 493.5 MB/s）。

## 6. 关键优化（本轮）

- 单文件流式 FASTQ 解析：独立 reader 线程 + 有界缓冲池通道（IO 与解析重叠，消除大文件整读内存）
- 流式 gzip 解码器（`src/gzip.rt`）：64 KiB 输入缓冲 + 32 KiB 滑窗，边解压边向解析线程发送 1 MiB 块，
  支持多成员 gzip、stored/fixed/dynamic DEFLATE，slice-by-8 CRC32 与 ISIZE 校验
- 单文件 `-t 4` 统计阶段按模块组并行（质量直方图 / 位置碱基+GC / 接头+去重 / tile+kmer），合并后输出逐字节不变；
  1 GB 单文件 4 线程：短读 555.5 → 767.2 MB/s，长读 520.7 → 690.6 MB/s
- `--limits` 阈值/ignore 解析、`--casava` 过滤分母修正、未知选项报错、流式解析错误时关闭通道避免死锁
- 接头 enrichment 改差分数组（命中只 +1，渲染前前缀和），长读多 polyA 时由 O(read_len) 降为 O(1)
- 去重桶哈希混入高位（修复 ×31 低位只依赖部分碱基的问题）
- 质量直方图热路径：长读用 128×u16 每位置紧凑桶（约 6.4 MB@25kb），每 32768 reads 汇总；短读走直接扁平表
- GC 前缀统计在 seq 热循环顺带完成，消除 >100 非整百长度读段的重复扫描
- `BASE_CODE[256]` 无分支查表计数；6 条默认 12bp 接头位并行 Shift-And 扫描
- SIMD（`u8x32`）换行查找与 lowercase 检测；16/8 字节 SWAR tail
- gzip 解码独立线程、`-t` 文件级线程并行；支持 `--casava` 分组/过滤、目录输入、`fastqc.fo`、自定义 `-a/-c`、`--dup_length`

## 7. 正确性回归（同轮最终验证）

- `bazel build //:rtqc` → exit 0
- `python3 tests/compare_golden.py` → ALL OK（含新增 200,001 reads 科学计数法黄金用例 `bigsci.fastq.gz`）
- `python3 tests/test_correctness.py` → ALL OK（CRC/ISIZE 损坏拒绝、50MB 坏文件 0.03s 退出无死锁、
  `--limits` ignore/阈值、未知选项/缺值报错、Casava 过滤分母、`-t4` 统计并行与 `-t1` 逐字节一致、
  多块流式 gzip 与 plain 一致、lowercase 等价）
- 单/多成员 gzip、`--casava`/`--nofilter`、`--dup_length`、自定义 `-a/-c`、目录/多文件、
  `-t` 线程、`fastqc.fo`、Kmer 启用路径、长读数据与 Java FastQC v0.13.0 对照通过
