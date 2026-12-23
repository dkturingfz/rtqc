# 02 Per base sequence quality

> 状态：☐ 规约中（一期）｜输出顺序：第 2 个模块｜依赖：qual（受编码探测平移影响）、group(pos)

## 1. 输出格式（逐字节对齐）✅ 已由 2026-12-23 冒烟输出确认

```
>>Per base sequence quality	fail    ← 模块头带小写判定
#Base	Mean	Median	Lower Quartile	Upper Quartile	10th Percentile	90th Percentile
1	36.74	37.0	35.0	40.0	32.0	40.0
10-11	35.3695	36.0	33.0	38.0	31.0	40.0    ← 分段标签带连字符
...
>>END_MODULE
```

**分组规则（实测确认）**：位置 1-9 逐位；之后 2 位组（10-11, 12-13, ...）；更远处的递进（5/10/…）需更长 read 确认 ⚠️ 用 >75bp 长读数据补测；`--nogroup` 语义 ⚠️。

**⚠️ 最大坑位确认：Mean 列是 Java double 的默认 toString（最短往返表示）**：
- `32.703500000000005`、`21.383223926380367`、`34.5245` ——不是固定位数！
- Median/Quartile/Percentile 均带 `.0`（也是 double 格式化，如 `37.0`、`32.5`）
- **rtqc 必须复刻 Java `Double.toString` 的最短往返十进制算法**（Rust 的 `{}` 对 f64 语义恰好同为最短往返——⚠️ 但 Java 的指数形式边界如 `1.0E-4` 与 Rust `0.0001` 有差异，质量均值不会触及该区间，评估后记录）；此决策同样影响 04/06/07 所有含小数的模块
- 10^x 科学计数法在 Mean 极端值（≈0）下的行为用合成数据补测 ⚠️

- 原版实现类：⚠️ 核对（`QualityByBase`?）

## 2. 精确算法（✅ 源码级确认：QualityCount.java，见 14 §9.5）

```
state: 每个分箱一个 [u64; 150] 字符级直方图（字符 0..149，越界抛异常）
for r in records:
    for (pos, ch) in r.qual:
        posHist[pos][ch] += 1        ← 注意：先按"位置"累计（不是按组！）
render(offset):                       ← 每组的统计是"对组内位置逐一计算再非加权平均"
    posMean(i)    = Σ posHist[i][ch]×(ch−offset) / totalCount(i)          （仅 totalCount>0 的位置参与）
    posPctile(i,p)= total=totalCount(i)×p/100（截断）→ 首个累计≥total 的字符−offset
    Mean[g]       = 对组内所有 totalCount>0 的位置 posMean(i) 非加权平均；全无 → 0.0
    Median/LQ/UQ/P10/P90[g] = 对组内所有 **totalCount(i)>100** 的位置 posPctile(i,p) 非加权平均；
                              无此类位置 → Double.NaN    ← 单碱基 read 的 NaN 来源 ✅
```

**三个关键语义（都极易写错）**：
1. 分位数/均值是**逐位置先算、再对位置做算术平均**（不是组内合并直方图算分位！）
2. 分位数入组的门槛是 **totalCount(i) > 100**（严格大于）；均值门槛是 > 0
3. 分位数是阶梯式取值（无插值），total 用整除截断；空 → NaN

## 3. 阈值与判定（✅ 源码确认：PerBaseQualityScores.java raisesError/raisesWarning）

| 判定 | 条件 | 出处 |
|---|---|---|
| WARN | 任一（非 NaN）组 Lower Quartile < 10 或 Median < 25 | limits.txt quality_base_lower:warn 10, quality_base_median:warn 25 |
| FAIL | 任一（非 NaN）组 Lower Quartile < 5 或 Median < 20 | limits.txt quality_base_lower:error 5, quality_base_median:error 20 |

- **LQ 为 NaN 的组整组跳过**（"not enough data"——即组内无任何位置 totalCount>100）
- **ignoreInReport**：`quality_base ignore>0 || qualityCounts.length==0`（无任何质量数据 → 整个模块缺席：空文件实证 ✓）
- `ignoreFilteredSequences() = true`（跳过被 Casava 过滤的 read）

## 4. 边界与容错语义

- 空文件：输出仅列头？summary 行为 ⚠️
- 超长读：位置数上限（超过后不统计 or 并入末箱）⚠️
- 编码探测为 Phred+64 时：所有 q 先平移再统计 ⚠️ 平移时机（见 13 第 3 节）

## 5. 交叉实现对照

| 实现 | 结论 | 分歧点 |
|---|---|---|
| FastQC-Rust | ⚠️ | 其 equivalence 报告可能有分位数对照记录 |
| falco | ⚠️ | falco README 提到分位数对齐所下的功夫 |

## 6. Rattle 实现笔记

- `[u64; 94] × 箱数` 的扁平 `Vec<u64>`，SIMD 方案：按 lane 交错先写入 16/32 份小直方图再归并（直方图增量有数据依赖，这是保持 SIMD 的标准解法）
- 分位数：纯直方图累计循环，规约简单
- 内存：箱数 × 94 × 8B（150bp read ≈ 30 箱 ≈ 22KB）

## 7. AnTT 规约草稿

```antt
-- hist 的数学定义：对 qual 列表的 fold
abbrev pub qual-hist-at : ℕ → List ℕ → ℕ → ℕ
-- 引理：hist (xs ++ ys) q ≡ hist xs q + hist ys q（可加性，default_tactic 需要它）
-- 分位数 quantile : List ℕ → ℕ → ℕ 定义为累计计数首次越过阈值的值
```

## 8. 测试用例

- [ ] 常规：全表逐行 diff（重点 Mean 的小数位、分位数）
- [ ] 单条 read、长度 1
- [ ] 全同质量值（分位数退化情形）
- [ ] Phred+33/64 双跑
- [ ] 长读截断行为
