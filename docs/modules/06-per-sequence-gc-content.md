# 06 Per sequence GC content（二期）

> 状态：✔ 已验证（M3，与 FastQC v0.13.0 逐字节一致）｜RastQC 易错点①所在模块，重点核对

## 1. 输出格式（✅ 2026-12-23 冒烟输出确认）

```
>>Per sequence GC content	warn
#GC Content	Count
0	0.0        ← Count 是带小数点的（整数也显示 0.0）→ 印证分数 bin 平滑（计数是分数）
1	0.0
...
100	...
>>END_MODULE
```

- 行范围 0..100 全打印（0 计数也打印，值 `0.0`）
- Count 列的格式：⚠️ 构造分数计数值（如 12.5）确认是 `12.5` 还是 double toString

## 2. 精确算法（✅ 源码级确认：PerSequenceGCContent + GCModel + NormalDistribution，见 14 §9.6）

⚠️ 与其他模块不同：本模块有自己的**前置截断**——len>1000 → 截到 (len/1000)×1000；len>100 → 截到 (len/100)×100（取前段）；空序列跳过。

```
per-read:
    g = GC计数（只认 'G'/'C' 大写）
    值来自该长度的 GCModel: pos±0.5 → round((g±0.5)×100/len) 附近 2-3 个 bin
    权重 1/claimingCounts[bin]（先验扫描统计每个 bin 被多少 pos 声称）
    gcDistribution[bin] += 权重
render:
    totalCount = Σ gcDistribution（✅ 不是 read 数——RastQC 易错点①）
    mode = 全域众数 bin；向两侧扩展收集 > mode−mode/10 的连续区间，mode = 区间 bin 下标均值
    σ = sqrt(Σ(i−mode)²×dist[i] / (totalCount−1))
    理论[i] = N(mode,σ).pdf(i) × totalCount（pdf 用 Math.pow(Math.E,·) 与 sqrt(2π)，照抄运算次序）
    deviationPercent = Σ|理论−观测| / totalCount × 100 → WARN>15 / FAIL>30
```

## 3. 阈值与判定

| 判定 | 条件 | 出处 |
|---|---|---|
| WARN | deviationPercent > 15 | limits.txt `gc_sequence warn 15`；PerSequenceGCContent.java:180 |
| FAIL | deviationPercent > 30 | limits.txt `gc_sequence error 30` |

（✅ 源码确认：无 erf/CDF——pdf 逐点 ×totalCount 后与观测的绝对差累计 `Σ|理论−观测|/totalCount×100`。理论分布不写入 data 文件，diff 无需其格式。）

## 4. 边界与容错语义

- 空文件、单 read
- 极端 GC（全 GC read：f=100 平滑不越界）
- N 的分母口径 ⚠️
- 长读正常计入（无位置概念）

## 5. 交叉实现对照

| 实现 | 分歧点 |
|---|---|
| RastQC | 论文：GCModel 平滑 + 分布之和为总数（已采信为核对线索，仍需对原版源码行级确认） |
| FastQC-Rust | ⚠️ |
| falco | ⚠️ 已知 falco 对此模块的平滑做过对齐工作 |

## 6. Rattle 实现笔记

- 浮点：`f64`（Rattle float 运算是证明义务：**结果非 NaN**——分母 n=0 需先判）⚠️ 原样复刻原版 double 行为（包括 NaN 边界？原版 len=0 是否可能：parser 不允许空 seq？依赖 13 的结论）
- erf：定点/多项式实现选型，精度目标 = 输出小数位 + 1 位保护
- 证明难点：float 引理覆盖（`RattleIeee`），必要时把平滑拆成整数运算（`g * 100 / n` 的商与余数做整数分摊——⚠️ 若能证明与原版 double 平滑逐值一致，规约和实现都大幅简化；这是本模块最重要的实现决策）

## 7. AnTT 规约草稿

```antt
abbrev pub gc-frac-smooth : ℕ → ℕ → List (ℕ × ℕ)  -- (bin, 权重) 对
-- 若整数分摊可行：weights 由模乘直接给出，完全避开 Float 规约
```

## 8. 测试用例

- [ ] 常规：直方图逐行 diff（平滑是 diff 关键：构造 g/n 非整比例的 read，如 g=1,n=3）
- [ ] 全 GC / 全 AT / 全 N
- [ ] 双峰 GC（混入其它物种序列）触发偏离 WARN
- [ ] 单 read（μ、σ 退化，理论分布形状）
