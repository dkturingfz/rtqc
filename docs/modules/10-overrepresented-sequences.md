# 10 Overrepresented sequences（二期，哈希模块）

> 状态：✔ 已验证（M4，与 FastQC v0.13.0 逐字节一致）｜RastQC 易错点③所在模块

## 1. 输出格式（✅ 2026-12-23 冒烟/边界实测确认，Java 0.13.0 = FastQC-Rust v1.1.1）

```
>>Overrepresented sequences	fail
#Sequence	Count	Percentage	Possible Source
AGTCACAAACAGCACGATTGCGTTACGGAGCCAGTCACGCGCAGC...	31	1.55	No Hit
...
>>END_MODULE
```

- 列头 `#Sequence	Count	Percentage	Possible Source`（✅ 第三列是 **Percentage**）
- 无检出（正常数据极常见）：**只有模块头 + END**（无表头行）——冒烟已证
- 行集：**全列**（>0.1% 的所有序列，无 top 条数上限），按 count 降序（`Long.compare(o.count,count)`）
- 命中 contaminant 时 Possible Source 为 `name (xx% over NNbp)`，无命中 `No Hit`

## 2. 精确算法（✅ 源码级确认，见 14 §9.2/9.3 与 §10.5）

```
状态（与 duplication 模块共享同一个 OverRepresentedSeqs 实例）:
    sequences map（key = 截断 50bp 或 --dup_length）、count = 总 read 数、frozen、countAtUniqueLimit
每 read:
    ++count；key 截断（length>50 → 前 50bp）
    已有 key → count++（未 frozen 时 countAtUniqueLimit = count）
    新 key → 未 frozen 时插入=1（满 100000 唯一 → frozen）
render:
    percentage = count(seq)/count × 100           ← 分母是全文件 read 数（✅ 易错点③）
    报告门槛: percentage > 0.1（warn 参数值即门槛）→ 全列，count 降序
    Possible Source = ContaminentFinder.findContaminantHit(seq)
```

## 3. 阈值与判定（✅ 源码确认：OverRepresentedSeqs.java:284-292）

| 判定 | 条件 | 出处 |
|---|---|---|
| WARN | overrep 列表非空（任一序列 > 0.1%，按 overrep[0].percentage > warn 参数） | limits.txt `overrepresented warn 0.1` |
| FAIL | top1 的 percentage > 1 | limits.txt `overrepresented error 1`；实证 dup 数据 1.55% → FAIL ✓ |

## 4. Contaminant 匹配算法（✅ 完整解码，见 14 §10.5）

- 列表 `Configuration/contaminant_list.txt`：186 行，**151 条**（`name<TAB>seq`，跳过 # 与空行）
- query = overrep key（截断 50bp 序列）→ toUpperCase；**forward 与 reverse-complement 都查**
- **len 8..19**：精确子串（forward 优先）命中 → 直接返回 `(len=query长, 100%)`
- **否则（len≥20）**：offset ∈ [−(fwd.len−20), q.len−20) 滑动比对，**容忍 ≤1 mismatch**；
  记录最长连续命中段；**段长 >20bp 才算命中**；`percentID = (span−mismatches)*100/span`（整数整除）
- 151 条取 best：span 最长，tie → percentID 高；输出字符串 `name + " (" + percentID + "% over " + length + "bp)"`

## 5. 边界与容错语义

- **空文件**：count=0 → 无百分比计算；实测输出 `>>Overrepresented sequences	pass` + END ✓
- **单 read 文件**：唯一序列占比 100% → FAIL（实测 single.fastq ✓）
- count 并列时排序依赖 HashMap 迭代序（理论不稳定）——黄金测试用互异 count 数据规避
- TotalSequences 来源：本模块自己的 count（每 read ++），不依赖 BasicStats

## 6. 交叉实现对照

| 实现 | 结论 |
|---|---|
| FastQC-Rust | 冒烟+边界全一致 |
| RastQC | 分母选择已披露（一致） |
| Sequali | 做法不同（跨读采样 + UniVec + SW 鉴定，**不兼容，仅记录**） |

## 7. Rattle 实现笔记

- 哈希结构选型同 09（同一基础设施；两者共享状态的结论也适用于实现层）
- 151 条 contaminant 列表 + 6 条 adapter 列表需**内嵌同一份数据**（来源 FastQC 发行版，附 attribution）

## 8. AnTT 规约草稿

同 09 的多重集口径；percent 的分子分母约定写死在 spec 里防错。
contaminant 匹配是纯函数 `find_match : List Byte → List Byte → Option Hit`（可规约但工作量大，二期）。

## 9. 测试用例

- [ ] 正常数据（无命中：模块头 + END 两行）
- [ ] 注入接头读 0.1%/1% 两档（触发 WARN/FAIL）
- [ ] 恰好在截断/门槛边界的构造数据
- [ ] 命中 contaminant 的 Possible Source 逐字节（含 8-19bp 子串捷径与 ≥20bp 滑动匹配两路径）
- [ ] 空文件 / 单 read / 高重复（dup 文件已知 FAIL 1.55%）
