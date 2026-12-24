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
| **rtqc** | 1 | **232.6s** | **422.3 MB/s** | **422.3 MB/s** |
| **rtqc** | 4 | **219.5s** | **447.6 MB/s** | **111.9 MB/s** |
| FastQC-Rust v1.1.1 | 1 | 269.62s | 364.4 MB/s | 364.4 MB/s |
| FastQC-Rust v1.1.1 | 4 | 223.93s | 438.8 MB/s | 109.7 MB/s |
| Sequali 1.0.2 | 1（逐文件串行） | 349.8s | 280.9 MB/s | 280.9 MB/s |
| Sequali 1.0.2 | 10 进程并行 | 244.36s | 402.0 MB/s | 40.2 MB/s |

结论：

- **单线程**：rtqc wall 422.3 MB/s > FastQC-Rust 364.4 > Sequali 280.9 MB/s；
  每核吞吐同样领先。
- **多线程**：rtqc wall 447.6 MB/s > FastQC-Rust 438.8 > Sequali 402.0 MB/s；
  rtqc 每核 111.9 MB/s > FastQC-Rust 109.7 > Sequali 40.2 MB/s。
- Sequali 一次只接受一个输入文件；其多线程口径按 10 个单线程进程并行跑完整个十文件套件测得。
- 实测基线文件保留在 `/home/aibox/rtqc_bench98/`（可通过上面的生成命令复现）。

## 3. 1 GB 稳定单线程吞吐（短读 / 长读）

| 工具 | 短读 `bench1g` | 长读 `long1g` |
|---|---:|---:|
| **rtqc** | **615.2 MB/s** | **950.4 MB/s** |
| Sequali 1.0.2 | 353.2 MB/s | 291.6 MB/s |
| FastQC-Rust v1.1.1 | 331.7 MB/s | 400.9 MB/s |
| Java FastQC v0.13.0 | 25.0 MB/s（53MB 文件测） | 7.5 MB/s |

长读场景 rtqc 同样超过 Sequali（950.4 vs 291.6 MB/s）和 FastQC-Rust（950.4 vs 400.9 MB/s）。

单文件 `-t4` 记录切块数据并行（单遍读取）：短读 **1617.3 MB/s**（2.63×）、长读 **2274.9 MB/s**（2.39×）；`-t2` 短读 831.9 MB/s，长读走串行快路径 945.6 MB/s。

## 4. 531 MB 十文件套件（热缓存）

| 工具 | 线程 | wall-clock | wall 吞吐 | 每核吞吐 |
|---|---:|---:|---:|---:|
| **rtqc** | 1 | **1.006s** | **528.1 MB/s** | **528.1 MB/s** |
| **rtqc** | 4 | **0.413s** | **1287.8 MB/s** | **321.9 MB/s** |
| FastQC-Rust v1.1.1 | 1 | 2.035s | 261.1 MB/s | 261.1 MB/s |
| FastQC-Rust v1.1.1 | 4 | 0.714s | 743.7 MB/s | 185.9 MB/s |
| Sequali 1.0.2 | 1（10 文件串行） | 11.577s | 45.9 MB/s | 45.9 MB/s |
| Sequali 1.0.2 | 10 文件并行 | 1.372s | 387.2 MB/s | 38.7 MB/s |

## 5. gzip 与 zlib 解压专项

| 工具 | 输入 | 线程 | 时间 | 吞吐 |
|---|---|---:|---:|---:|
| **rtqc**（流式解码） | `bench50.fastq.gz` 28.4 MB | 1 | **0.183s** | **155.7 MB/s**（压缩字节） |
| FastQC-Rust v1.1.1 | 同上 | 1 | 0.161s | 177.1 MB/s |
| Java FastQC v0.13.0 | 同上 | 1 | 3.104s | 9.2 MB/s |

> 上表的 rtqc 一行测自旧的手写解码器，待在该机器上重测。

换成 [zstream-rt](https://github.com/dkturingfz/zstream-rt) 并让 `.gz` 也走切块并行之后，在另一台机器（4 vCPU 云主机，
Xeon 2.60GHz，热缓存）上各工具交错运行的中位数如下，只能与本表内的数字比较。`bench50.fastq` 由 `generate_suite.py` 的
`write_short(路径, 250000, 100, 12345)` 生成，再用 `gzip -6` 压缩；第二个文件是它重复 6 次（170 MB → 319 MB）。
两列分别跑 19 轮和 15 轮；这台云主机波动较大，不同批次的中位数可差 20% 左右。

| 工具 | 线程 | `bench50.fastq.gz`（28.4 MB） | 重复 6 次（170 MB） |
|---|---:|---:|---:|
| rtqc v0.1.7（手写解码器） | 1 | 0.335s | 1.911s |
| rtqc v0.1.8（zstream-rt，统计串行） | 1 | 0.227s | 1.250s |
| | 4 | 0.222s | 1.104s |
| **rtqc v0.1.9**（zstream-rt，统计切块并行） | 1 | **0.223s** | **1.086s** |
| | 2 | **0.212s** | **0.811s** |
| | 4 | **0.183s** | **0.672s** |
| FastQC-Rust v1.1.1 | 1 | 0.492s | 2.496s |
| | 2 | 0.386s | 1.458s |
| | 4 | 0.277s | 1.163s |

rtqc 的 `.gz` 解码线程不计入 `-t`：`-t 1` 时 rtqc 的 CPU 时间为 0.329s（FastQC-Rust 0.492s）。
170 MB 的 `.gz` 用 `-t 4` 时，v0.1.9 比 v0.1.8 快约 1.6 倍（各批次 1.6–1.9 倍），峰值内存约 100–135 MB（v0.1.8 为 26 MB）。

`-t 1` 时解码线程与解析线程通过有界通道重叠执行；`-t 2` 以上由解码线程供给切块并行统计。内存不随文件大小增长，并校验每个 member 的 CRC32 / ISIZE。

zlib 解压专项（28.4 MB zlib → 53.1 MB，输出吞吐）：

| 实现 | 时间 | 输出吞吐 |
|---|---:|---:|
| **Rattle `@rattle//examples/zlib/decompress`** | **0.093s** | **569.6 MB/s** |
| zlib-rs 0.6.6（`benchmarks/zlibrs_decompress`） | 0.108s | 493.5 MB/s |

Rattle zlib 比 zlib-rs 0.6.6 快约 **15%**（569.6 vs 493.5 MB/s）。

## 6. 关键优化（本轮）

- 单文件流式 FASTQ 解析：独立 reader 线程 + 有界缓冲池通道（IO 与解析重叠，消除大文件整读内存）
- 流式 gzip（`src/gzip.rt`）：由带证明的 zstream-rt 解码并校验 CRC32 / ISIZE，解码线程边解压边送出 1 MiB 块；
  文件与 stdin 用同一个解码器
- 单文件 `-t2/-t4` 统计并行：≥1MB 的文件（`.gz` 按压缩后大小算，先经解码线程）由单个 reader 一次读入并按 4 行记录边界切 16MB 块，
  通过 `Arc<Vec<u8>>` 无拷贝共享给常驻 chunk workers（核心统计）与 dup/tile/kmer sidecar；worker 常驻并复用 Stats，
  结束只合并一次；各块 GC pair 带块号流式重放以保持 f64 顺序；只读解析在遇到小写序列时才复制记录前缀。
  行号带文件基准行（错误消息与串行一致），不再预扫/重复读文件；记录间空行只计行号不打断 4 行切块，
  尾部空行不再触发串行重做；1GB 短读 615.2 → 1617.3 MB/s、长读 950.4 → 2274.9 MB/s
- `--limits` 阈值/ignore 解析、`--casava` 过滤分母修正、未知选项报错、流式解析错误时关闭通道避免死锁
- `--min_length`/`--max_length` 实现长度过滤（与 Java 一致），`-f/--format` 仅接受 fastq 否则报错，`-k` 等未知选项报错不再吞参数
- 接头 enrichment 改差分数组（命中只 +1，渲染前前缀和），长读多 polyA 时由 O(read_len) 降为 O(1)
- 去重桶哈希混入高位（修复 ×31 低位只依赖部分碱基的问题）
- 质量直方图热路径：长读用 64×u16 每位置紧凑桶（128 B/位置，约 3.2 MB@25kb），短读走直接扁平表
- **纵向 SIMD 碱基计数**：32 碱基/次比较，位置计数器用 u8 数组累积、每 255 reads 汇总到 pos_base；每条 read 的 A/C/G/T/N 计数与 GC 前缀计数顺带用 SIMD popcount 得到
- 单文件按记录切块并行（16MB 块，3 个 chunk worker + 1 个 dup/tile/kmer sidecar）；整数统计直接合并，GC 按块内 read 顺序打包 `(glen,gc)` 后顺序重放，保证 f64 累加逐位一致
- GC 前缀统计在 seq 热循环顺带完成，消除 >100 非整百长度读段的重复扫描
- `BASE_CODE[256]` 无分支查表计数；6 条默认 12bp 接头位并行 Shift-And 扫描
- SIMD（`u8x32`）换行查找（带证明，见 `src/fastq.rt`）与 lowercase 检测；不足 32 字节的尾部逐字节处理
- gzip 解码独立线程、`-t` 文件级线程并行；支持 `--casava` 分组/过滤、目录输入、`fastqc.fo`、自定义 `-a/-c`、`--dup_length`

## 7. 正确性回归（同轮最终验证）

- `bazel build //:rtqc` → exit 0
- `python3 tests/compare_golden.py` → ALL OK（含新增 200,001 reads 科学计数法黄金用例 `bigsci.fastq.gz`）
- `python3 tests/test_correctness.py` → ALL OK（CRC/ISIZE 损坏拒绝、50MB 坏文件 0.03s 退出无死锁、
  `--limits` ignore/阈值、未知选项/缺值报错、`--min_length/--max_length`、Casava 过滤分母、
  >50MB 变长 reads `-t4/-t2` 与 `-t1` 逐字节一致、跨多块错误行号一致、多块流式 gzip 与 plain 一致、lowercase 等价）
- 单/多成员 gzip、`--casava`/`--nofilter`、`--dup_length`、自定义 `-a/-c`、目录/多文件、
  `-t` 线程、`fastqc.fo`、Kmer 启用路径、长读数据与 Java FastQC v0.13.0 对照通过

## 8. 单文件工具对比（v0.1.9，README 的数据来源）

4 vCPU 云主机（Xeon 2.60GHz），热缓存。各工具逐轮交错运行 9 轮（Java 5 轮），取 wall-clock 中位数；峰值内存取各轮最大值。
该机器波动约 20%，只能与本节内的数字比较。

- 工具：rtqc v0.1.9 发布的二进制；FastQC v0.13.0（`-Xmx4g`）；falco 2.0.4（bioconda）；FastQC-Rust 1.1.1；Sequali 1.0.2（PyPI）。
  都用默认设置，只指定输出目录和 `-t`。FastQC v0.13.0 不加 `-t` 时，单个文件默认用 4 线程，这里 1 和 4 线程都明确指定。
- 短读：第 5 节的 `bench50.fastq` 重复 6 次（319 MB，100bp）。长读：`generate_suite.py` 的
  `write_long(路径, 2000, 25000, 54321)`（100 MB，25kb）。`.gz` 都由 `gzip -6` 压缩（170 MB、53 MB）。

用时（秒）/ 峰值内存（MB）：

| 工具 | 线程 | 短读 | 短读 `.gz` | 长读 | 长读 `.gz` |
|---|---:|---:|---:|---:|---:|
| **rtqc** | 1 | **1.025** / 46 | **1.080** / 25 | **0.374** / 101 | **0.459** / 79 |
| falco | 1 | 1.068 / 273 | 1.941 / 181 | 0.636 / 130 | 0.811 / 86 |
| FastQC-Rust | 1 | 1.404 / 24 | 2.527 / 25 | 0.806 / 47 | 1.118 / 49 |
| Sequali | 1 | 2.170 / 178 | 3.246 / 180 | 5.766 / 270 | 6.202 / 271 |
| FastQC（Java） | 1 | 11.198 / 358 | 13.164 / 367 | 4.197 / 507 | 6.154 / 506 |
| **rtqc** | 4 | **0.444** / 251 | **0.670** / 118 | **0.252** / 155 | **0.313** / 135 |
| falco | 4 | 0.494 / 295 | 1.116 / 204 | 0.317 / 214 | 0.612 / 170 |
| FastQC-Rust | 4 | 1.097 / 31 | 1.140 / 39 | 0.583 / 80 | 0.649 / 80 |
| Sequali | 4 | 2.170 / 178 | 2.496 / 191 | 5.539 / 270 | 6.361 / 281 |
| FastQC（Java） | 4 | 5.188 / 890 | 5.150 / 433 | 3.227 / 411 | 4.158 / 410 |

- 未压缩短读上 rtqc 与 falco 的差距（4–11%）小于机器波动，应视为持平；`.gz` 上 rtqc 快约 1.7–2.0 倍。
- rtqc 的 `.gz` 解码线程不计入 `-t`：`-t 1` 时短读 `.gz` 的 CPU 时间为 1.66s（falco 1.93s，FastQC-Rust 2.51s）。
- FastQC-Rust 的内存最低；rtqc 在 `-t 4` 时为 118–251 MB。
