# 14 全局格式与算法规则（✅ 源码级核对：FastQC v0.13.0，2026-12-23）

> 本文档汇总跨模块的公共规则。已由两组实测（冒烟 + 边界）与源码逐行互证：
> Java 0.13.0 与 FastQC-Rust v1.1.1 在全部 8 个测试文件上**逐字节一致**。
> 源码权威：GitHub s-andrews/FastQC master（== v0.13.0 行为）。关键源文件：
> `Graphs/BaseGroup.java`、`Modules/ModuleConfig.java`、`Configuration/limits.txt`、
> `Report/HTMLReportArchive.java`、`Modules/ModuleFactory.java`、`Analysis/AnalysisRunner.java`。

## 1. fastqc_data.txt 生成规则（HTMLReportArchive.saveReport）

```
首行: "##FastQC\t0.13.0"
对每个模块（按 ModuleFactory.getStandardModuleList() 顺序）:
    if module.ignoreInReport(): 跳过（整个模块不出现在 data 和 summary）
    ">>" + name + "\t" + {pass|warn|fail}          ← 小写判定，模块头自带
    module.makeReport(...)                          ← 模块各自的表内容
    ">>END_MODULE\n"
```

- 判定顺序：raisesError() → fail；否则 raisesWarning() → warn；否则 pass
- **ignore 判定**来自 `Configuration/limits.txt`（发行包内置，覆盖代码默认值）
- 模块顺序（Factory）：BasicStats, QualityScores(per-base), QualityScores(per-seq), PerBaseContent, GC, NContent, LengthDistribution, Duplication, Overrep, Adapter, KmerContent（但 Kmer 默认 ignore，见 §6）
- ⚠️ Per tile 在 Factory 列表里吗？——实测：非 Casava 文件无该模块。核对 PerTile模块注册条件（疑在 Factory 中按头部探测决定）⚠️ 待确认

## 2. 数值格式化（全部模块）

- **几乎全部数值按 Java double 打印**（`sb.append(double)` → `Double.toString`）：整数显示 `4.0`、平均值显示最短往返 `32.703500000000005`、NaN 显示 `NaN`
- Rust 对应：`{}` 对 f64 的 Display 与 Java Double.toString 同为最短往返表示；**NaN 都打印 `NaN`**；⚠️ 科学计数法边界（Java `1.0E-4` vs Rust `0.0001`）在质量均值范围（0-93）不触及，GC/百分比也不触及，风险低但记录在案
- 整数字段（Total Sequences、%GC、Count of overrep）例外，按整数打印

## 3. 位置分组函数（per-base 系列共用）：`BaseGroup.makeLinearBaseGroups(maxLength)`

```
若 maxLength ≤ 75：不分组（每位置一组）
否则:
    interval = 第一个使 9 + ceil((maxLength-9)/interval) < 75 的值
              候选顺序 [2,5,10, 20,50,100, 200,500,1000, ...]（{1,2,5}×10^k，k≥0，但 1 不用于 >75 的情况）
    bin 划分:
        位置 1..9: 每位一组
        从 10 起: 若 interval ≤ 10，第一组 10..10+interval-1，之后按 interval 步进
                  若 interval > 10，第一组 10..interval-1，之后从 interval 起按 interval 步进
    最后一位截到 maxLength
```

实证：max=121 → interval 2（65 组）；max=500 → interval 10（59 组）。
`--nogroup`：interval=1。`--expgroup`：递进模式（1-9、10-49 每 5、50-99 每 10、100-499 每 50…
——旧文档描述的正是此模式，**但非默认**！thresholds: startingBase==10&&max>75→5, ==50&&max>200→10, ==100&&max>300→50, ==500&&max>1000→100, ==1000&&max>2000→500）。

## 4. 长度分布分组（仅 08 用）：`SequenceLengthDistribution.getSizeDistribution`

```
minLen/maxLen = 只统计 count>0 的长度；min>0 时 min-=1，max+=1（两侧各垫一位）
interval = 第一个使 (max-min)/interval ≤ 50 的值（⚠️ 整数除法！）候选 [1,2,5]×10^k
starting = (min / interval) * interval            ← 对齐到 interval 的倍数
bin i 覆盖 [starting+i*interval, starting+(i+1)*interval-1]（末尾截到 max）
输出时：首个/末个 bin 若 count==0 则删除（丢弃 padding）
interval==1 时标签是单值，否则 "lo-hi"
```

实证：smoke 64..120 → padded 63..121 → interval 2 → starting 62 → 首bin 62-63(删) → 从 64-65 起 ✓；
long 300..500 → padded 299..501 → 202/2=101>50, 202/5=40≤50 → interval 5, starting 295 → 首bin 295-299(删) → 300-304 起 ✓

## 5. 权威阈值表（limits.txt，覆盖代码内默认值）

| 模块 | WARN | FAIL | 语义（源自 limits.txt 注释与模块源码） |
|---|---|---|---|
| duplication | 70 | 50 | **去重后剩余百分比**低于 70 → WARN，低于 50 → FAIL |
| kmer（默认关） | 2 | 5 | top kmer 的 `-log10(二项p值)` > 2 → W，> 5 → F |
| n_content | 5 | 20 | 任一位置 N% > 5 / > 20 |
| overrepresented | 0.1 | 1 | 0.1% = **报告门槛**；任一超显序列 > 0.1% → W；> 1% → F |
| quality_base_lower | 10 | 5 | 任一箱 LQ < 10（⚠️ 判定方向核对中）/ < 5 |
| quality_base_median | 25 | 20 | 任一箱中位数 < 25 / < 20 |
| sequence | 10 | 20 | 任一箱 max(|A−T|,|G−C|) > 10 / > 20（百分点） |
| gc_sequence | 15 | 30 | Σ|观测%−理论%| > 15 / > 30 |
| quality_sequence | 27 | 20 | **众数 ≤ 27 → WARN；众数 ≤ 20 → FAIL**（⚠️ `<=` 而非 `<`！源码 :135,:143） |
| tile | 5 | 10 | 任一 tile 任一位置偏差 > 5 / > 10 |
| sequence_length | 1 | 1 | 二元开关：变长 → WARN；存在 0 长度 read → FAIL |
| adapter | 5 | 10 | 任一位置任一接头 > 5% / > 10%；**另有特殊分支：longestAdapter > longestSequence（含空文件）→ 恒 WARN**（"无法分析"） |

⚠️ 注意：代码内默认（ModuleConfig.readParams 的 params.put）与 limits.txt 有两处不同（quality_sequence 代码里 warn=20/error=27 **写反**、tile 代码 2/3），**limits.txt 后读覆盖之，运行时生效的是 limits.txt 值**——rtqc 内置 limits.txt 同值。

## 6. Kmer 模块（12）默认禁用

- `limits.txt: kmer ignore 1` → v0.13.0 **默认不运行** Kmer 模块（data 与 summary 均无）
- 启用时（remove ignore / 改 limits）：**k=7**（`MIN_KMER_SIZE=MAX_KMER_SIZE=7`，非旧文档的 5！）
- 判定基于 commons-math3 BinomialDistribution 的 p 值；报告 top 富集 kmer（条数上限 ⚠️ 核对 KmerContent calculateEnrichment，默认报多少条）
- rtqc 决策：默认禁用 + `--kmers` 开启，同内置 limits 值

## 7. 空文件 / 边界行为汇总（实测逐字节记录于 m05-edge）

| 情形 | 行为 |
|---|---|
| 空文件 | `File type	null`；两个质量模块（per-base/per-seq quality）**整体缺席**（data+summary）；GC 模块仍打印 0..100 全表（值 0.0）；dup 行值全部 `NaN`（0/0）；Length/Content/N 模块只有表头；adapter → WARN（无法分析分支）；summary 8 行 |
| 单 read (10bp) | 全模块正常；overrepresented FAIL（唯一 read 占 100% > 1%） |
| 单碱基 read | per-base quality 的 Median/LQ/UQ/P10/P90 = `NaN`（单值无法求分位）；per-base content：该位 100% 某碱基 → FAIL |
| Phred 探测 | 空文件仍显示 `Encoding Sanger / Illumina 1.9`（探测默认）；stderr 警告 `could this file be Phred64 encoded?`（仅 stderr，不影响 data） |
| Total Bases 单位 | `0 bp`、`99.4 kbp`（单位规则 ⚠️ Math.round 后拼单位，核对 BasicStats 源码的 kbp/Mbp/Gbp 阈值） |

## 8. 原版并行模型（AnalysisRunner，v0.13.0）——模块级并行，**无 merge**

- reader 线程按 BATCH_SIZE=1024 取批次，投递给每个 processor 队列（同一 Sequence[] 引用共享）
- **模块被切分给各 processor**：`moduleSplits[p] = modules[from..to]`（连续切片，大小 = ceil(模块数/N)）
- 每个模块**只有一个实例**，只在某一个 processor 线程上按序处理全部批次 → **不存在状态合并（无 merge 方法）**
- `ignoreFilteredSequences()`：tile/per-base quality/dup(length 由 BasicStats 共享的 ld 决定) 等模块忽略被过滤 read（Casava 头 `Y`）；各模块实现不同：PerTile=true, PerBaseQuality=true, Overrep=true ⚠️ 其余清单以各模块源码为准
- 结论：**rtqc 可直接采用同一并行模型**——模块级分配、每模块单线程按序 fold、输出与线程数无关

## 9. 源码核对成果（2026-12-23 第二轮：9 项全部完成）

### 9.1 Total Bases 单位（BasicStats.formatLength，静态方法）

```
double length = 总碱基数（long）
if ≥1e9: /=1e9, " Gbp"; elif ≥1e6: /=1e6, " Mbp"; elif ≥1e3: /=1e3, " kbp"; else " bp"
然后做"有效数字截断"（不是四舍五入！）:
    s = Double.toString(length)
    取直到第一个 '.'（含），若 '.' 后第 1 位存在且 ≠ '0'，多保留这 1 位
    （即：整数值 → 无小数；非整 → 1 位小数）  实证 "99.4 kbp"
```

### 9.2 duplication / overrepresented 共享状态（OverRepresentedSeqs）

- **截断：50bp**（不是 75！）；`--dup_length N` 可覆盖（截 min(N, len)）；≤50bp 不截
- **OBSERVATION_CUTOFF = 100,000 唯一序列**：达到后 frozen（不再新增 key，旧 key 继续累计；**countAtUniqueLimit 记录 frozen 时刻的总 read 数**）
- 无"50 万条停止读取"逻辑——模块读全文件（⚠️ 09 文档伪码里 R=500,000 删除！）
- overrep 报告线：`percentage = count(seq)/总read数 × 100 > 0.1`（warn 参数 0.1 就是报告门槛）→ **全列**（无 top 条数限制），按 count 降序（`Long.compare(o.count,count)`）；FAIL 按 top1 > 1%
- Possible Source = ContaminentFinder.findContaminantHit(seq)，无命中显示 `No Hit`
- **dup 外推公式（getCorrectedCount，迭代连乘，非闭式二项）**：
  ```
  if countAtUniqueLimit == totalCount: return 观测数      // 未 frozen，无需外推
  if totalCount - 观测数 < countAtUniqueLimit: return 观测数
  pNotSeeing = 1
  limitOfCaring = 1 - 观测数/(观测数+0.01)
  for i in 0..countAtUniqueLimit-1:
      pNotSeeing *= (totalCount - i - dupLevel)/(double)(totalCount - i)
      if pNotSeeing < limitOfCaring: pNotSeeing=0; break
  return 观测数 / (1 - pNotSeeing)
  ```
- **槽位映射**：dupLevel 1..9 → 槽0..8；10..50→">10"槽；…（tempDupSlot = dupLevel−1，>9→>49→>99→>499→>999→>4999→其余 全部映射，含 >2^31 溢出的 kludge（tempDupSlot<0 →槽15））
- `totalPercentages[slot] += count*dupLevel`；最后 `slot 占比 = Σ/ rawTotal × 100`，rawTotal = Σ corrected×dupLevel
- **Total Deduplicated Percentage = dedupTotal/rawTotal × 100**（dedupTotal=Σ corrected；rawTotal=0 → 100，空文件即此路径）；判定：该值 **< 50 → FAIL，< 70 → WARN**（低于阈值报警，不是超过！）
- ⚠️ RastQC 论文的"迭代二项校正"就是上述连乘的概率解释；我们的伪码以此源码为准

### 9.3 overrepresented 输出格式（补）

- 列头 `#Sequence	Count	Percentage	Possible Source`（注意第三列是 **Percentage** 不是 Percent of total）
- 无检出：仅模块头 + END（冒烟已证）
- 行数不受限（>0.1% 全列）；count 并列时 HashMap 迭代顺序 ⚠️ 理论上不稳定——黄金测试用 count 互异的数据规避

### 9.4 编码"探测"（PhredEncoding.getFastQEncodingOffset）——真相：无探测

- **默认：无条件 Sanger**（`Sanger / Illumina 1.9`，offset 33）；仅当观测到 min 质量字符 ≥ 64 且文件非空时，**stderr 打印建议警告**（不影响输出与判定）
- `--phred64`：强制 offset 64；min==65 → `Illumina 1.3`，否则 `Illumina 1.5`；若文件含 <64 的字符 → **直接抛异常退出**
- `minChar<33` → 抛异常；空文件 → 默认 Sanger（实测 `File type null` 文件仍显示 Sanger/1.9）
- **rtqc 实现大幅简化**：无状态探测机，一个 min 字节统计 + 常量映射

### 9.5 per-base/per-tile 质量分位数与均值（QualityCount）

- 直方图数组 `[long;150]`（字符 0..149，越界抛异常——Phred86@64 上限）
- **getMean(offset)** = Σcounts[i]×(i−offset) / totalCounts（double 除法）
- **getPercentile(offset, p)**：`total = totalCounts*p/100`（long **截断**除法）→ 从低到高累计，**首个 count ≥ total 的字符**（阶梯式，无插值；返回 char，打印即为整数——冒烟输出的 "37.0" 来自上层 double 包装 ⚠️ 核对 makeReport 的拼装路径：值进 double 数组再 toString）
- 10/25/50/75/90 分位均此算法；单值样本 → totalCounts*50/100=0 但首个 count≥0 即命中 → 其实有值；**单碱基 read 时 Median=NaN** 的机制 ⚠️ 在 PerBaseQualityScores 的分位调用处（疑空直方图路径），核对后回填 02

### 9.6 GC 理论分布公式（PerSequenceGCContent + GCModel + NormalDistribution）

- **GC 模块的长读截断（先于计数！）**：len>1000 → 截到 (len/1000)×1000；len>100 → 截到 (len/100)×100（取序列前段，TODO 注释自认应随机取样）；空序列跳过
- **GCModel（每个长度缓存一个模型）**：pos(GC计数) ±0.5 → lowP/highP = round((count±0.5)×100/len)——注意 `Math.round` 产生对称取整；第一遍统计每 bin 被"声称"的次数 claimingCounts[p]；第二遍给模型值 **权重 1/claimingCounts[p]**——一条 read 的计数按权重分摊进 [lowP..highP] 2-3 个 bin。实证 smoke 的 Count 全是 x.0/x.5 值。
- **理论分布中心 = 峰值邻域均值**：先找全域 mode（firstMode）；向两侧扩展收集 > mode−mode/10（即 ≥90% mode，注释笔误说 95%）的相邻 bin，mode = 这些 bin 下标均值（fellOffTop/Bottom 任一触界 → mode=firstMode）
- **σ = sqrt(Σ(i−mode)²×gcDist[i] / (totalCount−1))**（totalCount=Σ smoothing 后的分布——**RastQC 易错点①再次确认：不是 read 数**）
- 理论计数[i] = nd.pdf(i) × totalCount，pdf 用 `Math.pow(Math.E, …)` 与 `Math.sqrt(2π)`（**非** commons-math3 的高精度版——我们自己实现时逐操作照抄 double 运算次序）
- **deviationPercent = Σ|理论−观测| / totalCount × 100**；WARN >15、FAIL >30
- 输出直方图 0..100 全打（含 0.0）；⚠️ 理论分布不输出到 data 文件（只是图叠加）

### 9.7 Kmer 默认关（已证，同 §6）

### 9.8 模块执行顺序与并行模型（ModuleFactory + AnalysisRunner）

- Factory 顺序（data 文件顺序）：BasicStats → PerBaseQualityScores → **PerTileQualityScores**（紧跟 per-base）→ PerSequenceQualityScores → PerBaseSequenceContent → PerSequenceGCContent → NContent → SequenceLengthDistribution → DuplicationLevel → OverRepresentedSeqs → AdapterContent → KmerContent
- 并行模型（AnalysisRunner）：单 reader 线程批次投递 → N processor **各持模块的连续切片（互不重叠）**，每模块一个实例、单线程按序处理 → **无 merge**。详见 §8（已更正）

## 10. 源码核对成果（第三轮：§9.9 的 7 项全部完成）

### 10.1 PerTileQualityScores（tile 解析 / 显隐 / 抽样 / 计算）

- **ignoreInReport 条件（任一）**：内部 ignore 标志为真（见下）｜`tile ignore` 参数>0｜`currentLength == 0`（未处理到任何有质量数据的 read，如空文件）
- 内部 ignore 标志置真条件：① header 冒号切分 `splitID.length < 5`（无论 1.8+ 7 段还是旧 5 段都不够）② `Integer.parseInt` 失败（NumberFormatException）③ **tile 数 > 2500**（stderr 打印并清空 map、放弃）
- **tile 解析**：`id.split(":")`；splitPosition 初 -1：先按 `>=7 段 → [4]`（Casava 1.8+ tile）；否则 `>=5 段 → [2]`（旧格式 tile）；首次定下的 splitPosition 之后**沿用该位置**（若长度不够或 parseInt 失败 → 整模块放弃）
- **抽样**：`++totalCount` 后 `if (totalCount > 10000 && totalCount % 10 != 0) return;`——**前 10000 条全计，之后每 10 条取 1 条**（10%）。零长度质量 read 直接跳过（不 ++totalCount）
- **数据结构**：`HashMap<Integer tile, QualityCount[pos]>`，数组长度随最长 qual 扩展（新位置新 QualityCount）
- **编码判定**：本模块独立调 `PhredEncoding.getFastQEncodingOffset(全域 min 质量字符)`（= BasicStats 同规则，但只看抽样后的数据）
- **getMean(tile, minbp, maxbp, offset)**：对组内每位置（1-based lower−1..upper−1），仅当该位置 totalCount>0 时计入，**对位置 getMean(offset) 做非加权平均**；count==0 → 0.0
- **偏差**：`averageQualitiesPerGroup[g] = 各 tile 均值(非加权平均)`；`means[t][g] = tile均值 − average`；`maxDeviation = max |means|`（判定用，跳过 NaN 吗？本模块无 NaN 路径——count==0 返回 0.0——**注意：无最低覆盖豁免**）
- 判定：`maxDeviation > 5` WARN / `> 10` FAIL；ignoreFilteredSequences() = true
- 输出：tile 号升序；每 tile 每 group 一行 `<tile>\t<group标签>\t<deviation double>`；表头 `#Tile\tBase\tMean`

### 10.2 PerBaseQualityScores（NaN 路径 + 分位/均值拼装）

- **ignoreInReport**：`quality_base ignore>0 || qualityCounts.length == 0`（无任何非零长 quality 数据 → 空文件缺该模块 ✓）
- **均值**：组内每位置 totalCount>0 才计，`getMean(offset)` 非加权平均；全无 → 0.0
- **分位数（Median/LQ/UQ/P10/P90）**：组内每位置**仅当 totalCount > 100** 才计，对该位置 `getPercentile(offset,p)` 非加权平均；count==0 → **Double.NaN** ← 单碱基/极少 read 时 NaN 来源
- **判定**：遍历各组，**LQ 为 NaN 的组跳过**（"not enough data"）；否则 `LQ < 5 或 Median < 20 → FAIL`；`LQ < 10 或 Median < 25 → WARN`（即：组内没有 >100 覆盖的位置 → 免判定）
- 输出：means/medians/quartiles 是 double[] → `sb.append(double)` Double.toString（`37.0`、`NaN` 的来源）
- encoding：同 10.1（独立计算，基于全量 qualityCounts）

### 10.3 PerBaseSequenceContent（计数/分母/判定范围）

- **只统计大写 `G`/`A`/`T`/`C`**（其它字符包括 N、小写都不计入任何 count）；解析器已统一 uppercase（见 10.7）
- 每组分箱聚合 counts 后：`total = g+c+a+t`（**N 不进分母**）；`pct = count/(double)total*100`（无舍入）
- **判定：遍历全部 group，无位置截断、无最低覆盖豁免**；`|T−A| > 10` 或 `|C−G| > 10` → WARN；`> 20` → FAIL（`sequence warn 10 / error 20`）
- 某组 total==0（全 N）→ 0/0 = NaN → 比较为 false → 不触发
- 输出列序：`#Base\tG\tA\tT\tC`（percentages 内部顺序 T,C,A,G，输出重排为 G,A,T,C）

### 10.4 NContent

- 每位置两个 long 数组：`char=='N'` ++nCounts，**其它任何字符**（A/C/G/T/小写/怪字符）++notNCounts
- 分组百分比：`100 * (ΣnCount) / (ΣnCount + ΣnotNCount)`（double）
- **判定：全部 group 无豁免**；任一 `> 5` → WARN；`> 20` → FAIL
- ignoreInReport：只看 `n_content ignore` 参数（**不检查无数据**——空文件仍输出表头行 ✓）

### 10.5 Contaminant 匹配（ContaminentFinder + Contaminant + ContaminantHit）

- 列表：`Configuration/contaminant_list.txt`——**186 行，151 条有效条目**（`name<TAB>sequence`，跳过 `#` 与空行；非法行 stderr 跳过）；rtqc 内嵌同内容（附 FastQC 来源 attribution）
- 匹配方向：forward 与 reverse-complement 都查（revcomp 为逐字符 A↔T, C↔G 反转）
- **规则**：
  1. query 长度 8..19：**精确子串**命中 forward 或 reverse 即返 `ContaminantHit(dir, len=query.len, 100%)`（先 forward 后 reverse，命中即返，不再走长匹配）
  2. 否则（len≥20 等）：在 `offset ∈ [−(forward.len−20), q.len−20)` 扫描，逐位比对**允许 ≤1 个 mismatch**；记录最长连续命中段；**段长 > 20bp 才算命中**；`percentID = (span − mismatches)*100/span`（整数整除）；best = span 最长，tie → percentID 高
  3. 全部 contaminants 中取 best：**length 最长，tie → percentID 高**（先 forward 后 reverse）
- 输出字符串：`name + " (" + percentID + "% over " + length + "bp)"`；无命中 → `No Hit`
- query 输入是 overrep 的 key（**截断 50bp** 后的序列，见 09）

### 10.6 AdapterContent（计数语义 / 输出）

- **接头表**：`Configuration/adapter_list.txt` 6 条 **12bp 探针**：Illumina Universal Adapter `AGATCGGAAGAG`、Illumina Small RNA 3' Adapter `TGGAATTCTCGG`、Illumina Small RNA 5' Adapter `GATCGTCGGACT`、Nextera Transposase Sequence `CTGTCTCTTATA`、PolyA `AAAAAAAAAAAA`、PolyG `GGGGGGGGGGGG`
- **processSequence**：`++totalCount`（每条序列都计！）→ 若 len>longestSequence 且 len−12>0：longestSequence=len；所有 adapter 的 positions 数组扩到 `(longestSequence−12)+1`，**新槽位用旧末值填充**（carry-over！）→ 对每个 adapter：`indexOf(整条12bp)` 取**首次**命中位置 index；`index>=0` 时对 `i ∈ [index, longestSequence−12]` **每个位置都 incrementCount(i)**（即"从首次命中点起到可容忍的最远位置"全部累计）
- **calculateEnrichment**：maxLength = max(positions.length)；`groups = BaseGroup.makeBaseGroups(maxLength)`；对每 adapter 每 group：`Σ_{p∈group∩[0,len)} (positions[p]*100d)/totalCount`，再 `/(upper−lower+1)`（**除以完整组宽**，即使组尾超出数组）
- 判定：`any enrichment > 5` WARN；`> 10` FAIL；**另有 `longestAdapter > longestSequence` → WARN 且 makeReport 不写表**（实测空文件仅 `>>Adapter Content\twarn` + END ✓）
- 输出：表头 `#Position\t` + 6 个 adapter 名；每 group 一行 `标签 + 6 个 double`（Double.toString）
- ignoreFilteredSequences：未覆写 → 默认？

### 10.7 解析器补充：序列统一大写（FastQFile.java:198-201）

- `new Sequence(this, seq.toUpperCase(), quality, id)`——**所有模块看到的 seq 已 uppercase**（colorspace 转换也先 toUpperCase）。13 文档的"大小写处理"确认：uppercase 后再进各模块

### 10.8 rtqc 仍待核对（小尾巴，非阻塞——M1 至此收尾）

- [ ] `ignoreFilteredSequences()` 各模块完整清单（Casava 过滤 read：目前确认 PerTile/PerBaseQuality/Overrep/BasicStats(返回false) ；其余各模块看源码）
- [ ] 解析错误传播路径：抛 SequenceFormatException 后 CLI 的输出/退出码/报告面板
- [ ] seq/qual 长度不等时的实际行为（原版不校验；黄金测试补一个错位样例）
- [ ] Kmer 启用路径（默认关）的实测格式补齐（二期开工前做）
- [ ] PerSequenceQualityScores.calculateDistribution 的众数 tie-break 细节
- [ ] AdapterContent 的 ignoreFilteredSequences 是否覆写（默认 false?）

**M1（算法规约）状态：完成。** 16 项源码级核对全部完成（§9 九项 + §10 七项），另加解析器全套源码确认（13 号文档）。
剩余 6 条小尾巴均为二期/实现期顺手可核，不阻塞 M2。


