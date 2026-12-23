# 01 Basic Statistics

> 状态：☐ 规约中（一期）｜输出顺序：第 1 个模块｜依赖：全部记录的 seq、qual、header（Filename）、探测编码

## 1. 输出格式（逐字节对齐）✅ 已由 2026-12-23 冒烟输出确认（Java 0.13.0 = FastQC-Rust v1.1.1 逐字节一致）

```
>>Basic Statistics	pass          ← 模块名后 TAB + 小写判定
#Measure	Value
Filename	smoke.fastq
File type	Conventional base calls
Encoding	Sanger / Illumina 1.9
Total Sequences	1000
Total Bases	99.4 kbp             ← 带单位简写（kbp/Mbp/Gbp），格式规则 ⚠️ 仍需核对（阈值截断）
Sequence length	64-120
Mean Length	99                   ← ⚠️ 小数位规则（此处恰整）
Median Length	100
%GC	50
>>END_MODULE
```

- 原版实现类：⚠️ 核对 `uk.ac.babraham.FastQC.Modules.BasicStatistics`
- summary.txt：✅ 冒烟实测——**10 行，不含 Basic Statistics**（原版 summary 从 per-base quality 开始列模块）；格式 `PASS|WARN|FAIL\t模块名\t文件名`（全大写判定）；Kmer/Per tile 模块在不适用时**不出现**在 summary
- 输出头：`##FastQC\t0.13.0`（版本号字符串写入首行 ⚠️ rtqc 写什么：仿写同版本号还是自己的？黄金 diff 时需剥离首行或对齐——**决策：rtqc 输出 `##FastQC\t0.13.0` 保持全文件逐字节一致**）

## 2. 精确算法（✅ 源码确认：BasicStats.java + SequenceLengthDistribution.medianLength）

```
state: actualCount, totalBases, g/a/t/cCount, minLength/maxLength, lowestChar=1000
for r in records:
    actualCount += 1; totalBases += len
    fileType ??= (colorspace ? "Colorspace converted to bases" : "Conventional base calls")
    只统计大写 G/A/T/C（解析器已 uppercase）；N 不计
    lowestChar = min(所有质量字符)
输出（getValueAt）:
    Filename        = name（setFileName 去掉 "stdin:" 前缀）
    File type       = null(空文件) / Conventional base calls / Colorspace converted to bases
    Encoding        = PhredEncoding.getFastQEncodingOffset(lowestChar)
    Total Sequences = actualCount
    Total Bases     = formatLength(totalBases)   ← §9.1 的截断+单位算法
    Sequence length = min==max ? min : "min-max"
    Mean Length     = totalBases / actualCount   ← long 整除（截断！）
    Median Length   = medianLength(): 累计 count 严格 > total/2 的长度；total==0 → 0
    %GC             = ((g+c)*100) / (a+t+g+c)   ← long 整除；分母 0 → 0（整数）
```

✅ %GC 是整数除法截断：`((g+c)*100)/(a+t+g+c)`（N 不在分母），分母 0 → 0。

## 3. 阈值与判定

无 WARN/FAIL（⚠️ 确认：summary 行始终 PASS）。

## 4. 边界与容错语义

- 空文件：各字段输出什么（0? "-"?）⚠️
- 长度全等时 Sequence length 单值格式
- Filename：传入路径原样 or basename ⚠️（影响 MultiQC 样本名）
- 多行 FASTQ 的长度按拼接后计

## 5. 交叉实现对照

| 实现 | 结论 | 分歧点 |
|---|---|---|
| FastQC-Rust / RastQC / falco | ⚠️ | RastQC 特别提到 Total Bases 行的现代 MultiQC 需求 |

## 6. Rattle 实现笔记

- 计数用 `[u64; 256]` 查表（SIMD 化碱基分类时复用同一张 256 字节表）
- 计数溢出：`n < 2^40` 型上限不变式（u64 计数，证明易）

## 7. AnTT 规约草稿

```antt
abbrev pub count-of : Byte → List Byte → ℕ   -- 遍数
-- ensures: counts 反映 fold over records
-- 引理：counts(A..T,N) 在 (r1 ++ r2) 上可加
```

## 8. 测试用例

- [ ] 常规文件：7 字段逐行 diff
- [ ] 空文件 / 单条 read / 单碱基 read
- [ ] 全 N 序列（%GC 分母口径试金石）
- [ ] 变长 vs 等长
- [ ] Filename 传相对/绝对/stdin("-") 三种 ⚠️ stdin 时显示什么
