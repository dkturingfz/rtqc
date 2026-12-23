# 12 K-mer Content（二期，最后一个）

> 状态：✔ 已验证（M3，`--kmers` 开启；与启用 kmer 的 FastQC v0.13.0 逐字节一致）｜**默认禁用**（✅ v0.13.0 limits.txt `kmer ignore 1`——data 与 summary 均不出现，4 个测试文件实测确认）；rtqc 同样默认关、`--kmers` 开启
> ⚠️ **k=7**（源码 `MIN_KMER_SIZE=MAX_KMER_SIZE=7`，非旧文档的 5-mer！4^7=16384 个 kmer × 位置）｜计算量最重的模块

## 1. 输出格式

```
>>Kmer Content	warn?    （仅在模块启用时出现）
#Sequence	Count	...
```

⚠️ 因默认关闭，尚无实测样本；临时改 limits.txt（或去掉 `kmer ignore 1`）启用原版后重跑补格式。

## 2. 精确算法（伪码）

```
k = 7（✅ 源码硬编码 MIN=MAX=7；FastQCConfig.kmer_size 系统属性 fastqc.kmer_size 可配 ⚠️ 核对其生效路径）
state: counts[kmer=16384][pos-bin]（⚠️ 位置范围上限，原版为控内存只算前 N bp?）+ 全局 kmer 计数
for r in records:
    for pos in 0..r.len-k:
        counts[code(r.seq[pos..pos+k])][group(pos)] += 1
        global[code] += 1
render:
    每个 (kmer, pos)：observed p̂；expected p = global[kmer] / total
    p-value = 二项尾概率（⚠️ 原版精确检验式：binomial survival；⚠️ 自由度与 Bonferroni 校正系数）
    排序取 top；percent 列的分母 ⚠️
```

⚠️ 二项尾概率的数值实现（对数域? 迭代乘?）与 Java 对照精度——diff 全等的数值坑。

## 3. 阈值与判定

| 判定 | 条件 | 出处 |
|---|---|---|
| WARN | 显著 k-mer 数（校正后 p < 0.01）> 3? | ⚠️ 记忆值（3 与 511 两数字待核实出处） |
| FAIL | > 511? | ⚠️ |

## 4. 边界与容错语义

- 含 N 窗口：跳过整窗 ⚠️（含 N 的 k-mer 是否丢弃规则）
- read 长度 < 5：无贡献
- 空 / 小文件（p 值检验在小样本的退化）
- 位置上限与 group 复用

## 5. 交叉实现对照

| 实现 | 分歧点 |
|---|---|
| FastQC-Rust | ⚠️ kmer 的 top 选择细节（tie-break） |
| RastQC | ⚠️ |
| fastqc-rs | k 可配的轻量实现，可参考其计数结构 ⚠️ |

## 6. Rattle 实现笔记

- counts 尺寸：16384 × bins × 8B（30 bin ≈ 4MB）定长可数组化
- 7-mer 滚动编码：`code' = (code << 2 | b2) & 16383`——整数运算 + 位运算的证明义务（`bit_and/or` 已在 prelude；`native.Bits` 引理集）
- p 值：对数域公式，⚠️ 与 Java 逐值一致后固化（差分测试脚本）
- SIMD：滚动 7-mer 的并行化受相邻依赖限制 → 先按 lane 展开 7 相位再归并

## 7. AnTT 规约草稿

```antt
abbrev pub code : List Byte → ℕ      -- 7-mer 编码
abbrev pub code-shift : ℕ → Byte → ℕ
-- 引理：code (w ++ [b]) ≡ code-shift (code w) b（滚动一致性，核心）
-- counts 可加引理同 02/05
```

## 8. 测试用例

- [ ] 常规：top 表逐行 diff（含 p 值显示格式）
- [ ] 注入固定 7-mer 富集（触发显著）
- [ ] 全 N read / 含 N 窗口
- [ ] 小文件 p 值退化输出
- [ ] tie-break（等 p 值的多 k-mer）
