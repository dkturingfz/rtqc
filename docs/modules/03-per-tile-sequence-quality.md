# 03 Per tile sequence quality（二期）

> 状态：✔ 已验证（M3，与 FastQC v0.13.0 逐字节一致）｜输出顺序：第 3 个模块｜依赖：header（Casava 1.8 tile 号）、qual、group(pos)

## 1. 输出格式（✅ 2026-12-23 Casava 实测确认）

```
>>Per tile sequence quality	warn
#Tile	Base	Mean
1101	1	1.7747499999999974    ← ⚠️ 与预想完全不同：长表格式！每 tile 每分组一行
1101	2	1.7737500000000068
2102	10-11	-5.207250000000002   ← Base 列沿用全局分组标签；Mean=该tile该箱对全体均值的偏差（可负）
...
>>END_MODULE
```

- 三列 `#Tile	Base	Mean`；每 tile 重复一遍全部分组行
- Mean 是**偏差**（tile 均值 − 全体均值），double toString
- 值 = 该 tile 该箱平均质量 − 全 tile 该箱平均质量

## 2. 精确算法（✅ 源码级确认：PerTileQualityScores.java，见 14 §10.1）

```
采样：前 10,000 条全处理；totalCount>10000 后仅 totalCount % 10 == 0 的条目处理（10%）
     （零长度质量 read 直接跳过、不 ++totalCount）
tile 解析：id.split(":")；splitPosition 记忆化：
    首次: >=7段 → splitID[4]；>=5段 → splitID[2]；否则整模块放弃
    parseInt 失败 → 整模块放弃（ignoreInReport=true）；tile 数 >2500 → 放弃并清空
state: HashMap<tile, QualityCount[pos]>；数组随最长 qual 扩展
render:
    encoding = PhredEncoding(minChar of sampled	data)（本模块独立判定）
    groups = BaseGroup.makeBaseGroups(currentLength=最大 qual 长度)
    tile 号升序排列；每 (tile, group)：
        mean = 组内每个 totalCount>0 的位置 getMean(offset) 的非加权平均（全无 → 0.0）
    average[g] = 各 tile mean 的非加权平均（跨 tile 等权）
    deviation[t][g] = mean[t][g] − average[g]
    maxDeviation = max|deviation|
```

⚠️ 两个"非加权"（组内按位置等权、跨 tile 等权）——不是按 read 数加权！

## 3. 阈值与判定（✅ 源码 + limits.txt 确认：warn=5 / error=10）

| 判定 | 条件 | 出处 |
|---|---|---|
| WARN | maxDeviation > 5 | limits.txt `tile warn 5`（代码默认 2/3 被 limits 覆盖，勿用！） |
| FAIL | maxDeviation > 10 | limits.txt `tile error 10` |

- **无最低覆盖豁免**（count==0 → 均值 0.0，不是 NaN）
- **ignoreInReport**（任一）：内部放弃标志（解析失败/超 2500 tile）｜`tile ignore`>0｜`currentLength==0`（无任何质量数据：空文件 → 缺席 ✓）
- `ignoreFilteredSequences() = true`
- 实证：注入 -5 质量偏置 tile → 偏差约 -5.2 → WARN ✓

⚠️ tile 进入判定的最少 read 数门槛；⚠️ 只有 1 个 tile 时（偏差恒 0 → 恒 PASS？）。

## 4. 边界与容错语义

- header 无 tile 信息：跳过整模块（见 §1）
- 超长读位置上限同 02
- tile 数量上界（Illumina 真实 ≤ 数百，但异常 header 可能爆量 ⚠️ 原版有无上限）

## 5. 交叉实现对照

RastQC：实现了完整 per-tile（55/55 含此模块）；FastQC-Rust 同。⚠️ 对照其 tile 门槛。

## 6. Rattle 实现笔记

- `Vec<TileHist>`，tile → index 用排序数组 + 二分（避免 HashMap 规约负担；tile 数小，总吞吐影响可忽略——⚠️ 数值口径核对后决定）
- 内存：tiles × boxes × 94 × 8B（300 tile × 30 箱 ≈ 7MB，可接受）

## 7. AnTT 规约草稿

tile 解析：header 字节列表第 4 个 `:` 后到第 5 个 `:` 的十进制解析——`parse-dec` 的可加/单调引理。
偏差计算复用 02 的 quantile/mean 引理。

## 8. 测试用例

- [ ] Casava 1.8 真实数据（含多 tile）
- [ ] 非 Casava：跳过行为与 summary 行
- [ ] 单 tile（偏差恒 0）
- [ ] 单个异常 tile（低质量 tile 触发 WARN/FAIL）
