# 04 Per sequence quality scores

> 状态：☐ 规约中（一期）｜依赖：qual（编码平移）、每条 read 的平均质量

## 1. 输出格式（✅ 2026-12-23 冒烟输出确认）

```
>>Per sequence quality scores	warn
#Quality	Count
26	102.0
27	781.0
28	117.0
>>END_MODULE
```

- **只打印非零 bin**（冒烟数据仅 26/27/28 三行）——不是固定 0..93 全打！
- Count 为 double 格式（整数也带 `.0`）

## 2. 精确算法（伪码）

```
state: [u64; 94] 直方图（key = 整条 read 的平均质量）
for r in records:
    avg = sum(qual) / len(qual)   ⚠️ 舍入方式：原版 double 算术后取整？trunc/round？
    hist[avg] += 1
```

⚠️⚠️ 这是 Sequali 论文点名批的「Phred 直接平均（非期望错误率）」——**原版的口径就是 Phred 算术平均，忠实复刻，不改**。
avg 的舍入是 diff 全等的关键坑（double 除法 + cast）。

## 3. 阈值与判定（✅ 源码 PerSequenceQualityScores.java:135,143 + limits.txt 确认）

| 判定 | 条件 | 出处 |
|---|---|---|
| WARN | **众数 ≤ 27**（注意 `<=` 而非 `<`！） | limits.txt `quality_sequence warn 27`；源码 `mostFrequentScore <= getParam(warn)` |
| FAIL | 众数 ≤ 20 | limits.txt `quality_sequence error 20` |

⚠️ 实证：smoke 数据众数恰为 27 → WARN（若按 `<` 则不触发——`<=` 是关键语义）。
⚠️ 代码内默认值 warn=20/error=27 是**写反的**，被 limits.txt 覆盖，运行时生效 27/20。
众数并列时 tie-break 与 0 条 read 行为 ⚠️ 待核对 calculateDistribution。

## 4. 边界与容错语义

- 空文件 ⚠️
- 含 N 但质量正常的 read 正常计入
- 短读（len=1）：avg = 该质量值

## 5. 交叉实现对照

Falco/falco、FastQC-Rust 均实现；⚠️ FastQC-Rust 对 avg 舍入的处理记录。

## 6. Rattle 实现笔记

- sum 用 `Simd<u16/u32, N>` 求和（Rattle 逐 lane 契约 + 归并），avg 一个除法
- 整数实现路径：⚠️ 若原版是 double 平均，需确认整数 `sum*2 ≥ n*(k+1/2)` 型比较能否逐值等价（黄金测试覆盖所有边界）——规约时决定实现为整数比较或定点

## 7. AnTT 规约草稿

```antt
abbrev pub avg-qual : List ℕ → ℕ   -- 数学定义：floor(sum/len) 或 round，与原版对齐后固定
-- 引理：avg (xs ++ ys) 不满足可加 —— 本模块 per-record 独立，无需可加引理
```

## 8. 测试用例

- [ ] 常规：直方图逐行 diff
- [ ] 恰好 .5 均值的 read（舍入方式的试金石：构造 sum=45,len=2）
- [ ] 众数并列、众数恰在 27/20 边界
- [ ] len=1 read、空文件
