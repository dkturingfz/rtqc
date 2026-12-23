# 05 Per base sequence content

> 状态：☐ 规约中（一期）｜依赖：seq、group(pos)

## 1. 输出格式（逐字节对齐）

```
>>Per base sequence content	<标题>
#Position	G	A	T	C
1-5	31.2	18.8	19.0	31.0
...
>>END_MODULE
```

⚠️ 列顺序固定为 **G A T C**（非字母序）。百分比小数位（1 位?）与舍入 ⚠️；N 碱基行不存在（N 归 07 模块）——每行 G+A+T+C 是否=100%（分母含 N 时不足 100）⚠️ 分母核对。

## 2. 精确算法（✅ 源码确认：PerBaseSequenceContent.java，见 14 §10.3）

```
state: 每箱 counts[5]（A/C/G/T/N 各一，N 留给 07 复用）
for r in records:
    for (pos, b) in r.seq: counts[group(pos)][classify(b)] += 1
render: pct = 100 * count[b] / count[箱内总]（含 N? ⚠️）四舍五入 ⚠️
```

## 3. 阈值与判定

| 判定 | 条件 | 出处 |
|---|---|---|
| WARN | 任一箱 |T−A| > 10 或 |C−G| > 10（百分点） | limits.txt `sequence warn 10` |
| FAIL | 任一箱 |T−A| > 20 或 |C−G| > 20 | limits.txt `sequence error 20` |

✅ 源码确认：**判定遍历全部 group，无位置截断、无最低覆盖豁免**；
只统计大写 G/A/T/C；**分母 = G+A+T+C（N 不进分母）**；`pct = count/(double)total*100`；
某组 total==0（全 N）→ 0/0=NaN → 比较为 false 不触发；
ignoreInReport 只看 `sequence ignore` 参数（空文件仍输出空表头 ✓）。
⚠️ 旧猜测"只看前 12 箱"是错的——不存在。
⚠️ 大小写碱基是否并入大写计数（见 13 §2）。

## 4. 边界与容错语义

- 空文件、单条 read
- 超长读位置上限 ⚠️（与 02 一致核对）
- 变长 read：末端箱分母只计「有该位置数据的 read」⚠️

## 5. 交叉实现对照

| 实现 | 分歧点 |
|---|---|
| FastQC-Rust | ⚠️ 判定范围（前 12 箱?）与其 equivalence 记录 |
| RastQC | ⚠️ |

## 6. Rattle 实现笔记

- 与 02 共用 256 字节查表（classify: A/a→A, c/C→C, ...，N→N）
- SIMD 归并直方图（每 lane 5 计数 × 32 lane 缓冲再归并）
- 潜在与 02、06、07 共享一次扫描的多个累计器（单遍多模块的收益点）

## 7. AnTT 规约草稿

```antt
-- classify 的查表定义 + 计数可加引理（同 01/02 模式）
abbrev pub base-pct : ℕ → List Byte → ℕ   -- 百分比（取整后）
```

## 8. 测试用例

- [ ] 常规：全表逐行 diff（重点：N 存在时 G+A+T+C ≠ 100 的行）
- [ ] 固定开头偏置序列（触发 WARN；如随机 + 硬编码前 10 位）
- [ ] 全 N（pct 全 0? 分母爆炸?）
- [ ] 大小写混合 input
- [ ] 变长 read 末端箱
