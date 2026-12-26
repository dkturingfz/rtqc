# rtqc — 用 Rattle 写的 FASTQ 测序质控工具 · 总体设计

> rtqc = **R**attle + **T**otal verification, **Q**uality **C**ontrol.
> 目标：完整复刻原版 [FastQC](https://www.bioinformatics.babraham.ac.uk/projects/fastqc/) 的全部分析模块，
> 输出 MultiQC 兼容的 `fastqc_data.txt` / `summary.txt`；可视化交给 MultiQC 等下游工具。
> 语言：[Rattle](https://github.com/anthropics/rattle)（依值类型、可端到端形式化验证的类 Rust 语言）。

---

## 1. 目标与非目标

### 目标

1. **行为兼容原版 FastQC**：12 个标准模块的算法、阈值、判定（PASS/WARN/FAIL）与原版一致，
   输出 `fastqc_data.txt`、`summary.txt`，能被 MultiQC 直接解析（MultiQC 依靠 `>>模块名` 的文本格式，与文件头 `##FastQC` 标识）。
2. **验证深度**：所有代码都证明内存安全；目标是解析、计数、直方图、分位数附带 AnTT 功能规约与证明。
   **现状**：解析、分位数、均值和位置分组已证明；逐条 read 的计数与直方图（含 SIMD 代码）没有，靠测试检查。
   `main.rt` 和 `gzip.rt` 用 Rust dialect，其中的算术溢出是运行时 panic，不是证明排除的。完整范围见 [README](README.md#哪些有形式化证明)。
3. **性能：超过现在最快的 FastQC 兼容工具（FastQC-Rust v1.1）**。量化目标：
   - 单线程吞吐 ≥ 72 MB/s（对标其 5.1×）
   - 多线程吞吐 ≥ 197 MB/s（对标其 12.4×）
   - 内存 ≤ 50 MB 量级
   - 依托：Rattle 已验证 O3 后端（对标 LLVM O3）+ 已验证 zlib（解压 1.5× libdeflate）+ SIMD 逐 lane 规约
4. **单二进制**：静态链接、无运行时依赖（Rattle 默认即是）。

### 非目标（v1 不做）

- HTML 报告与绘图（MultiQC / falco-viewer 等替代）
- 质量修剪、过滤、拆分（那是 fastp 的领域）
- 长读专有模块（N50、homopolymer 等，RastQC 的扩展方向，可作远期参考）
- BCL/其他平台原始格式
- casava 分组多文件模式（`--casava`）、`--nogroup` 以外的冷门开关（后续按需补）

---

## 2. 参考实现调研与借鉴

| 工具 | 语言/架构 | 借鉴点 |
|---|---|---|
| **FastQC**（原版） | Java，读入后多次遍历 | **算法与阈值的唯一权威来源**；模块划分、输出格式、分组（grouping）规则都以其为准 |
| **FastQC-Rust**（ewels v1.1，2026） | Rust，**当前 wall-clock 最快的 FastQC 兼容工具** | **对标对象**：10 文件 98GB 完整基准（M1 Pro）——短读 218 MB/s（6 线程）/72 MB/s（单线程），长读 200 MB/s，BAM 82 MB/s，内存 45–155MB（短）；与 Java v0.13 逐字节一致；CPU 剖析公开：gzip 解压占 32% 是并行瓶颈（zlib-rs ~1.1GB/s）、UTF-8 校验占 6%、adapter Teddy 占 12%——**Rattle 已验证 zlib（1.5× libdeflate）与纯字节处理可直接掀掉其两大瓶颈** |
| **Sequali**（2025 论文，LUMC） | Python + C 扩展（ISA-L 解压） | 其论文基准内最快通用 QC；经 ENA 数据集大小归一化（Ryzen 3600，CPU 时间口径）：短读 ~43 MB/s、长读 ~143 MB/s，**长读每核效率领先所有复刻实现**；单文件基本单线程，wall-clock 多线程被 FastQC-Rust 反超；12bp 探针多模式匹配查接头、轻量长读统计结构值得借鉴；其 duplication 的 16bp 指纹 content-based sampling（Xie 2013）虽更优但**改变结果，兼容模式禁用**；AGPL-3.0，clean-room 仅取思想 |
| **RastQC**（2026 论文） | Rust，流式并行 | 与原版 55/55 模块判定一致的**三个关键算法细节**（见 §4 注）；流式并行 + 自适应批大小（~4MB/批）；每位置数组以 1,000 为上限 |
| **Falco** | C++，流式单遍 | 流式状态机解析 + 每模块「边读边累计」的消费者模型；内存有界；结果与原版等价 |
| **fastp** | C++，单遍 | 定长索引数组做统计（位置 × 质量值 → 计数），避免任何全量序列存储 |
| **fastqc-rs** | Rust | 与 rtqc 同定位：输出极简（stdout/文本）、模块子集（6 个统计）；小体量代码库，作 FASTQ 解析与轻量实现的 Rust 参考 |

**共同结论**（rtqc 的架构基础）：

- **一遍扫描**：解析器是唯一驱动者，所有模块都是 `(record) → state'` 的归约（fold）。
- **统计状态定长或按需增长**：按位置分箱（超过分组阈值后合并位置），质量值 0..=93 直接索引，GC 0..=100，长度分箱。
- **只有 duplication/overrepresented 需要哈希表**，且原版本身就带截断策略（见 §4.9/4.10），内存上界可控。

---

## 3. 架构

```
            ┌────────────┐    ┌──────────┐    ┌──────────────────────────┐
 文件/stdin │  Reader     │───▶│ Parser   │───▶│ 分析模块 ×N（fold 消费者）│
 (gzip 二期)│  块读取     │    │ 4 行状态机│    │  每模块一个 struct 状态    │
            └────────────┘    └──────────┘    └───────────┬──────────────┘
                                                          ▼
                                               ┌─────────────────────┐
                                               │ Renderer：summary.txt │
                                               │  + fastqc_data.txt   │
                                               └─────────────────────┘
```

### 3.1 分层（Rattle 视角）

「验证等级」是设计目标，实际做到的见 [README](README.md#哪些有形式化证明)。

| 层 | 内容 | 验证等级 |
|---|---|---|
| `io` | open/read/write、命令行 | `#[unconfined]` 薄壳，无规约（参考官方 `cat`/`cp` 示例） |
| `parser` | FASTQ 字节流 → 记录 | **核心资产**，功能规约：记录数、`seq.len ≡ qual.len`、错误处理与原版一致 |
| `modules` | 每模块一个 total 的 fold | **功能规约重点**：计数/直方图的数学定义 |
| `render` | 状态 → 文本 | 规约较薄：格式逐字对齐原版输出 |

### 3.2 关键数据结构（一期）

```rattle
// 每位置的质量计数：位置分箱后 × 质量值(0..=93) 的计数矩阵
// 原版规则：前 10 个位置单独，之后按 5 个一组、10 个一组递进分箱（Phase 0 核对）
struct QualityMatrix { bins: Vec<[u64; 94]> }

// 每位置 A/C/G/T/N 计数（同分箱规则）
struct BaseCounts { /* bins × 5 计数 */ }

struct ModuleState {
    n_reads: u64,
    lengths: Vec<u64>,        // 按长度直方图，超出 cap 归入区间
    gc_hist: [u64; 101],      // 整条 read 的 GC 百分比
    qual_matrix: QualityMatrix,
    base_counts: BaseCounts,
    n_content: Vec<u64>,      // 每位置 N 计数
    seq_qual_hist: [u64; 94], // 整条 read 平均质量直方图
}
```

所有计数用 `u64`，加法需要溢出证明——`2^64` 条 read 不可能达到，用 `requires { n < limit }` 或循环不变式约束（Falco 同款思路）。

---

## 4. 模块清单与验收标准

> 输出顺序与 `fastqc_data.txt` 的 `>>MODULE_NAME` 一致。FastQC 标准模块共 **12 个**。
> 阈值细节以原版 Java 源码为准，**Phase 0 的任务就是逐模块核对并固化到本文档的分文档**。
> RastQC 论文披露的三个「易错点」（要写进对应分文档）：
> ① Per Sequence GC Content：实现原版 GCModel 的分数 bin 平滑，且**标准差与理论曲线计算以 GC 分布之和（而非 read 总数）为总数**；
> ② Sequence Duplication Levels：估计超出 10 万条唯一序列窗口的重复计数，必须用原版的**迭代二项分布校正公式**；
> ③ Overrepresented Sequences：百分比计算的分母是**总 read 数（而非截断时的计数）**。

| # | 模块 | 算法要点 | WARN/FAIL（Falco/原版，待核对） | 一期 |
|---|---|---|---|---|
| 1 | Basic Statistics | 总数、长度 min/max/mean、总 GC%、N 数 | 不判定 | ✅ |
| 2 | Per base sequence quality | 位置分箱 × 质量分布，输出 10/25/50/75/90 分位与均值 | LQ<10 或 med<25 → W；LQ<5 或 med<20 → F | ✅ |
| 3 | Per tile sequence quality | 需解析 Casava 1.8 头取 tile 号；每 tile 每位置对总体均值的偏差 | 偏差>2 W，>3 F | 二期 |
| 4 | Per sequence quality scores | 整条平均质量直方图 | 众数<27 W，<20 F | ✅ |
| 5 | Per base sequence content | 位置分箱 × 碱基比例 | A/T 或 G/C 差>10% W，>20% F（限前段位置） | ✅ |
| 6 | Per sequence GC content | GC% 直方图 vs 观测均值/方差的理论正态（注意 RastQC 易错点①） | 偏离和超阈值 W/F（erf，需自实现） | 二期 |
| 7 | Per base N content | 每位置 N 比例 | >5% W，>20% F | ✅ |
| 8 | Sequence Length Distribution | 长度直方图，含「35-40」区间表示 | 非单一长度即可 W/F 规则 | ✅ |
| 9 | Sequence Duplication Levels | 序列（截断 75bp）计数，每 50 万条截尾；估计非重复比例（注意易错点②） | 非唯一>20% W，>50% F | 二期 |
| 10 | Overrepresented sequences | top 序列表（>0.1%，注意易错点③） | 有检出即 W | 二期 |
| 11 | Adapter Content | 每位置对接头库（内置列表）3' 端比对命中计数 | 任一位置>5% W | 二期 |
| 12 | K-mer Content | 5-mer 每位置计数，二项分布 p 值 + Bonferroni；报 top 6 | 显著 k-mer 数阈值 W/F | 二期 |

另输出：`summary.txt`（`STATUS\t模块名\t文件名`，每模块一行——含 Basic Statistics 与跳过模块的行数语义，Phase 0 核对）、`fastqc.fo`。

**验收方法（黄金测试）**：同一批真实数据（拟选 SRA 的 5 个物种样本，含 Illumina 短读与边缘情况：空文件、超短读、N 极多、含接头）上，rtqc 与原版 FastQC 的 `fastqc_data.txt` **数值逐行一致**，`summary.txt` 判定逐行一致（RastQC 用 55/55 一致率验证过该路径可行）。

---

## 5. Rattle 特有的设计决策

### 5.1 验证策略分层

这是设计时的策略，第 1、2 条没有全部做到，实际范围见 [README](README.md#哪些有形式化证明)。

1. **全部代码**：内存安全、无 UB、算术无溢出（编译器强制，成本是每个 `+`/`[i]` 的证明义务）。
2. **parsers 与 modules**：手写 AnTT 规约。例：
   - `count_gc : List Byte → ℕ` 递归定义，`ensures { gc ≡ count_gc seq.now ∧ total ≡ length seq.now }`
   - 质量直方图的规约本质是「逐条累计 = 对整个输入列表 fold」的引理（skill 中 `below-append` 的推广）
3. **io 壳**：`#[unconfined]`，不承诺任何事，只做粘合。

### 5.2 已知风险与对策

| 风险 | 对策 |
|---|---|
| Rattle 标准库 hash map 契约覆盖不全（dup/overrep/kmer） | 这些模块放二期；期间先评估 `with_maps` 引理集；必要时用排序数组替代哈希表换取可证明性（性能预算内） |
| GC 理论分布需要 erf/正态 CDF | 自己写 `Float` 规约成本高；可查 `rattle/logic/floats` 的浮点引理覆盖；或用整数化近似（原版输出仅 1 位小数） |
| 位置分箱（grouping）规则的证明 | 分箱是纯函数 `pos → bin`，规约简单；关键是所有模块用**同一个**分箱函数（单一事实来源） |
| Big-int 计数溢出 | 循环不变式带 `n_reads ≤ total_reads` 上界 |
| 编译器「无法生成证明」的边角（官方已知限制） | Rust dialect 起步把 IO/渲染跑通，核心模块逐步迁到 plain Rattle 并补规约；`tests/dialect/README.md` 是官方迁移路径 |

### 5.3 性能策略

**对标与超越 FastQC-Rust v1.1**。其 M1 Pro 剖析：gzip 解压 32% / 解析 13% / Adapter Teddy 12% / per-base 模块 25% / UTF-8 校验 6% / 哈希 4%。按限速步骤逐一映射：

| 限速步骤 | 现有最快方案 | rtqc / Rattle 的对应与升级 |
|---|---|---|
| **gzip 解压（32%，多线程下的串行瓶颈）** | zlib-rs（~1.1GB/s，单线程） | ① Rattle 已验证 zlib（1.5× libdeflate，且 libdeflate > zlib-rs）——**单解码器直接更快**；② 多成员 .gz 可按 member 切分多解码器（bgzip 式零浪费并行）；③ **否决 pugz/rapidgzip 式投机解压**：任意位置起解 + 回退重试，128 核可达 8.7GB/s（HPDC'23 论文），但 FastQC-Rust 实测单成员 .gz 用 4 个投机解码器仅 1.35× 且耗 2.8× CPU + ~900MB 内存——单文件 QC 场景不划算，明确不做 |
| **解析（13%）** | SIMD 换行搜索 + 记录缓冲复用 | 同样采用；纯 `&[u8]` 字节处理天然免去其 6% 的 UTF-8 校验（`&str` 的代价） |
| **Adapter 搜索（12%）** | aho-corasick Teddy（SIMD 多模式一次扫） | 等价方案：Aho-Corasick 自动机或 SIMD 广播比较多探针（见 11 分文档）；自动机转移是纯数组读，确定性 step 函数规约友好 |
| **per-base 模块（25%）** | 256B 查表 + 编译器自动向量化 | 同 + 显式 `Simd` 归并直方图（直方图增量有数据依赖，先 lane 交错预统计再归并规避）；05/07 共享同一次扫描 |
| **哈希模块（4%）** | 标准哈希表 | 二期决策（09/10 分文档三方案）；占比小非重点 |

**关键认知**：其管线在 -t4 饱和的根因是**单解码器供不上料**。rtqc 的解压起点（1.5× libdeflate）若成立，-t4 时供料速度提升 ~1.5×，**整条管线的饱和点上移**——这是超越 218 MB/s 的结构性机会，而非仅常数优化。

其余基础项继续沿用其验证过的做法：模块按测得成本分配 worker；**每模块独占状态、看到全部记录 → 任意线程数输出恒等**（fold 无需合并，天然契合 Rattle 可验证线程）；批量按字节封顶（长读内存平稳）。

**一期单线程**：正确性优先，不加线程；但数据结构按「模块即独立 fold」设计，为并行留好接缝。

底线：不低于原版 FastQC；**目标：超过 FastQC-Rust v1.1**（单线程 ≥72MB/s，多线程 ≥197MB/s，内存 ≤50MB——以同硬件同数据复测为准）。

---

## 6. 项目结构

```
rtqc/
├── MODULE.bazel            # bazel_dep + local_path_override 指向 ~/rattle/rattle-main/rattle
├── BUILD.bazel             # rattle_binary(name = "rtqc")
├── src/
│   ├── main.rt             # #[unconfined] 壳：参数、开文件、调 run()
│   ├── run.rt              # 总驱动：parser fold → 各模块 → render
│   ├── parser/fastq.rt     # 解析状态机（原版容错语义）
│   ├── modules/*.rt        # 每模块 fold + 判定
│   └── render/*.rt         # 文本输出（格式对齐原版）
├── specs/                  # AnTT：count_gc、quantile、直方图等的数学定义
├── proofs/
│   ├── Lib.antt            # default_tactic 规则集
│   └── Invariants.antt     # 所有循环不变式
├── tests/                  # 黄金数据 + 与原版 diff 的脚本
└── docs/
    ├── DESIGN.md           # 本文件（总设计）
    └── modules/            # M1 产出：每模块一份（12 份），算法、阈值出处、规约草稿
```

---

## 7. 里程碑

| 里程碑 | 内容 | 完成标志 |
|---|---|---|
| **M1 算法规约（已完成）** | 对 12 个模块逐个写 `docs/modules/NN-名称.md`：精确伪码、原版阈值及出处（Java 源码行级核对）、边界与容错语义、AnTT 规约草稿；交叉核对 RastQC/FastQC-Rust/falco 的同名实现，分歧点记录并裁决（以原版为准） | 12 份分文档评审通过，无未裁决分歧 |
| **M2 一期：核心模块** | 单文件（普通 FASTQ + stdin）；模块 1/2/4/5/7/8；输出 `fastqc_data.txt`/`summary.txt`；**与原版逐行 diff 为零**；解析器与部分统计函数带功能规约 | 黄金测试 6 模块全一致 |
| **M3 二期：复杂模块** | GC（理论分布）、tile、adapter、k-mer（p 值）；casava 头解析 | 12 模块判定一致 |
| **M4 二期：哈希模块** | duplication、overrepresented + 接头库 | 全 12 模块数值一致 |
| **M5 三期：gzip** | 复用 `examples/zlib` 的已验证 inflate，独立解压线程 | .gz 输入全模块一致 |
| **M6 三期：多文件与性能** | 目录/`.fo` 列表/`--casava`；SIMD 与模块级线程化；基准测试：参照 FastQC-Rust 的 98GB 十文件套件（Illumina WES/AVITI/ONT/BAM），**同机同数据实测 FastQC-Rust v1.1（兼容赛道）与 Sequali（每核效率赛道，尤其长读）**，分单线程/多线程两口径 | **性能报告：wall-clock 与每核吞吐均超过两个参照中的较强者**；另加 Rattle zlib 与 zlib-rs 的解压专项对比 |

> **环境准备（非项目里程碑）**：本机需可运行的参照工具——原版 FastQC（Java v0.13.0，唯一权威）、FastQC-Rust（v1.1.x）、falco（可选），用于交叉核对；黄金数据拟用 SRA 真实样本（5 物种，含 Illumina 短读与边缘情况：空文件、超短读、N 极多、含接头）。
> 工具链（Bazel + Rattle 编译器自举）与仓库搭建同属环境/基础设施，不计入项目里程碑。

各里程碑开工前须确认涉及模块的分文档已固化（M1 已完成全部 12 模块 + 解析器的源码级核对）。

---

## 8. 与原版行为的兼容性约定（Phase 0 核对清单）

> **版本决策（已定）**：权威基准 = **FastQC v0.13.0**（本机已装）。不考虑回退 v0.12 兼容；黄金测试基线全部由 v0.13.0 生成。2026-12-23 冒烟已证实 Java 0.13.0 与 FastQC-Rust v1.1.1 输出逐字节一致，两者互为交叉验证。

实现前必须从原版源码核对并写入分文档：

- [ ] 位置分箱规则（前 10 逐位，然后 5、10…分组）及 `--nogroup`
- [ ] 各模块 WARN/FAIL 精确阈值与作用范围（前 12 位？全部位置？）
- [ ] 非标准行的容错：缺 `+`、长度不一致、空行、`@` 出现在序列中
- [ ] 质量编码探测（Phred+33/64 等）与模块跳过行为
- [ ] 长读（> ~50kb）时各模块的跳过/降级规则
- [ ] 数值格式：小数位数、四舍五入方式（FastQC 用 `Math.round` 风格）
- [ ] duplication 的 75bp 截断、50 万条截尾、迭代二项分布校正公式（RastQC 易错点②）
- [ ] k-mer p 值的自由度与 Bonferroni 系数
- [ ] Per Sequence GC 的 GCModel 分数 bin 平滑与「分布之和为总数」（RastQC 易错点①）
- [ ] Overrepresented 百分比分母 = 总 read 数（RastQC 易错点③）
- [ ] Adapter Content 的内置接头列表与逐位置计数语义
- [ ] 输出小数位与舍入（Java `Math.round` vs Rust/其他——已知 FastQC-Rust 在此下过功夫，核对其 equivalence 报告）
