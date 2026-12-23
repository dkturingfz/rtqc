# 11 Adapter Content（二期）

> 状态：✔ 已验证（M3，与 FastQC v0.13.0 逐字节一致）｜设计文档曾把它并入 10，已独立

## 1. 输出格式（✅ 2026-12-23 冒烟/边界实测确认）

```
>>Adapter Content	pass
#Position	Illumina Universal Adapter	Illumina Small RNA 3' Adapter	Illumina Small RNA 5' Adapter	Nextera Transposase Sequence	PolyA	PolyG
1	0.0	0.0	0.0	0.0	0.0	0.0
2	...
10-11	1.4	0.0	0.0	1.1	0.0	0.0
...
>>END_MODULE
```

- Position 从 **1** 开始，**分组标签与 per-base 模块共用 BaseGroup（线性分组）**——实例：dup 数据 maxLength=109 → `1..9` 逐位后 `10-11`、`12-13`…（实测 ✓）
- 列集合（6 个 adapter 名，顺序固定）：Illumina Universal Adapter / Illumina Small RNA 3' Adapter / Illumina Small RNA 5' Adapter / Nextera Transposase Sequence / PolyA / PolyG
- 值为 double toString（`0.0`、`1.4`）
- 分支①（longestAdapter > longestSequence）：**不写表**——仅模块头 + END（空文件实证 `>>Adapter Content\twarn` + END ✓）

## 2. 精确算法（✅ 源码级确认：AdapterContent.java，见 14 §10.6）

```
adapters = Configuration/adapter_list.txt 的 6 条 12bp 探针（硬编码表，见下）
totalCount = 0; longestSequence = 0
positions[a] = long[]（可扩展数组，扩展时新槽位用旧末值填充 carry-over!）
for r in records:
    ++totalCount                              ← 每条 read 都计（不管有没有命中）
    if len > longestSequence && len−12 > 0:
        longestSequence = len
        positions[a].expand to (longestSequence−12)+1，新槽位 = 旧末值
    for a in adapters:
        idx = r.seq.indexOf(adapters[a].seq)  ← 整条 12bp 的首次出现！
        if idx >= 0:
            for i in idx ..= longestSequence−12: positions[a][i] += 1
render(calculateEnrichment):
    maxLength = max_a positions[a].length
    groups = BaseGroup.makeBaseGroups(maxLength)
    enrich[a][g] = ( Σ_{p∈group∩[0,len)} positions[a][p]*100d/totalCount ) / (upper−lower+1)
    注：除以"完整组宽"（即使组尾超出数组）
```

- **6 条接头（12bp）**：`AGATCGGAAGAG` Illumina Universal Adapter｜`TGGAATTCTCGG` Illumina Small RNA 3' Adapter｜`GATCGTCGGACT` Illumina Small RNA 5' Adapter｜`CTGTCTCTTATA` Nextera Transposase Sequence｜`AAAAAAAAAAAA` PolyA｜`GGGGGGGGGGGG` PolyG
- 序列已由解析器 uppercase（见 13）
- **性能注**：indexOf 整条 12bp、每读只取首次（= 最左出现）；Aho-Corasick 一次扫描天然给最左匹配（语义等价）；或 SIMD 广播比较。规约上 AC 转移函数友好

## 3. 阈值与判定（✅ 源码 + limits.txt 确认）

| 判定 | 条件 | 出处 |
|---|---|---|
| WARN | ① longestAdapter > longestSequence（**无法分析即 WARN**）；或 ② 任一 enrichment > 5 | limits.txt `adapter warn 5`；源码 :258 |
| FAIL | 任一 enrichment > 10 | limits.txt `adapter error 10` |

⚠️ 实证：空文件 → WARN（分支①）；dup 文件注入 2.4% 接头（最高 1.4%）→ PASS。
`ignoreFilteredSequences`：未覆写（默认 false？⚠️ 与 14 §10.8 一并收尾）。

## 4. 边界与容错语义

- 空文件：longestSequence=0 < 12 → 分支①（WARN + 不写表）✓
- read 全短于 12bp：同样分支①
- 长读：positions 数组随最长读长度伸展，无位置上限（但 carry-over 语义见 §2）
- 大小写：解析器已 uppercase，无需模块处理

## 5. 交叉实现对照

| 实现 | 结论 |
|---|---|
| FastQC-Rust | Teddy SIMD 一次扫全 adapter——与我们的 AC 方案同类，保持语义一致（冒烟/边界已证） |
| falco/RastQC | ⚠️ 无需再核 |

## 6. Rattle 实现笔记

- 候选 1：Aho-Corasick（6 个 12bp 模式，状态数极小；最左匹配的首次位置语义与 indexOf 一致）
- 候选 2：`Simd<u8,32>` 广播比较的朴素多串 —— M2 时 spike 定夺
- 自动机步进是纯数组读 → 规约友好（转移函数即 spec）

## 7. AnTT 规约草稿

```antt
-- 自动机转移 δ : ℕ → Byte → ℕ；匹配不变式：到达状态 s ⟺ 后缀匹配某 adapter 前缀
```

## 8. 测试用例

- [ ] 无接头数据（全 0.0 表，分组标签 1..9, 10-11…）
- [ ] 注入 Universal Adapter 在 read 中段（验证 index→末位全累加 + carry-over 槽位）
- [ ] 接头出现率 5% / 10% 边界
- [ ] 短读（<12bp）→ 分支①
- [ ] 每 adapter 列头逐字节
