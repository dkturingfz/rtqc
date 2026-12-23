# 09 Sequence Duplication Levels（二期，哈希模块）

> 状态：✔ 已验证（M4，与 FastQC v0.13.0 逐字节一致）｜RastQC 易错点②所在模块

## 1. 输出格式（✅ 2026-12-23 冒烟输出确认，Java 0.13.0 = FastQC-Rust v1.1.1 逐字节一致）

```
>>Sequence Duplication Levels	pass
#Total Deduplicated Percentage	100.0
#Duplication Level	Percentage of total
1	100.0
2	0.0
3	0.0
4	0.0
5	0.0
6	0.0
7	0.0
8	0.0
9	0.0
>10	0.0
>50	0.0
>100	0.0
>500	0.0
>1k	0.0
>5k	0.0
>10k+	0.0
>>END_MODULE
```

- 第一行是表头 `#Total Deduplicated Percentage	<值>`（去重总百分比，不是模块标题行！）；第二行才是列表头
- 行集固定：`1..9`、`>10`、`>50`、`>100`、`>500`、`>1k`、`>5k`、`>10k+`（与旧资料常写的 1..10+ 很不同！）
- 数值：百分比一位小数显示（`100.0`）；⚠️ 非整值时是否 double toString 待构造数据验证
- 空文件/无检出情形：⚠️ 空 fastq 上补测

## 2. 精确算法（✅ 源码级确认：OverRepresentedSeqs + DuplicationLevel，见 14 §9.2）

```
状态（与 overrep 模块共享！独立模块实例由 OverRepresentedSeqs.duplicationLevelModule() 提供）:
    sequences: HashMap<String, Long>；count: 总read数；uniqueSequenceCount
    countAtUniqueLimit；frozen: bool
for r in records:
    ++count
    key = r.seq 截断: --dup_length N 时 min(N,len)，否则 len>50 → 前 50bp（⚠️ 是 50 不是 75！）
    已有 key → count++（未 frozen 时同步 countAtUniqueLimit = count）
    新 key  → 若未 frozen: 插入（=1）；countAtUniqueLimit = count
              若 uniqueSequenceCount == 100_000 → frozen=true（此后新 key 直接丢弃）
    （⚠️ 无"读 50 万条后停止"逻辑——模块读完整个文件）
render: 外推（getCorrectedCount 迭代连乘公式，见 14 §9.2）→ 槽位映射 → 槭占比 ×100
    Total Deduplicated Percentage = dedupTotal/rawTotal×100（除 0 → 100）
```

⚠️ 与 Sequali 差异声明：Sequali 用 16bp 指纹 + content-based sampling（Xie 2013，更准更省）但**数值与原版不同 → 兼容模式禁用**，仅记录为未来 `--modern` 模式候选。

## 3. 阈值与判定（✅ 源码确认：方向是"低于阈值报警"）

| 判定 | 条件 | 出处 |
|---|---|---|
| WARN | Total Deduplicated Percentage **< 70** | limits.txt `duplication warn 70`；DuplicationLevel.java:253 |
| FAIL | Total Deduplicated Percentage **< 50** | limits.txt `duplication error 50` |

⚠️ 语义注意：与"重复率高"等价（去重后剩余 <70% 即重复 >30%），但代码字面是 **dedup% < 阈值**。实证：dup 数据（100 唯一/2000）→ 7.5% → FAIL ✓。
空文件：rawTotal=0 → dedup%=100 → PASS（实测 ✓）。

## 4. 边界与容错语义

- 空文件 / N < 窗口（未达上限：无外推，直接比例？⚠️）
- 全相同序列（degenerate：高桶吃满）
- 恰好在 U/R 边界的构造用例
- 截断 seq_key 时 75bp 处的字符细节（含 N）

## 5. 交叉实现对照

| 实现 | 分歧点 |
|---|---|
| RastQC | 论文：迭代二项校正 + window 100K（已采信为线索，仍需原版行级确认 + 窗口确切值） |
| falco | ⚠️ falco 文档记过原版此模块语义细节 |

## 6. Rattle 实现笔记

- **哈希表选型**（决定证明成本）：
  a. 库 HashMap：性能最好、契约最薄 ⚠️ 评估 `with_maps` 引理集
  b. 排序数组 + 手写探查（Rattle 可证明性最好，速度慢常数）
  c. 2^17 开放寻址 + FNV（自己写：证明中等，性能近 HashMap）——倾向在实现前（M4）做个 200 行 spike 对比
- 内存上界：U × 75B ≈ 7.5MB（key 截断保证）
- seq_key 的 `Vec<u8>` 复用缓冲，避免逐 key 分配

## 7. AnTT 规约草稿

去重计数本质是 multiset 直方图——把 map 语义写成 `List (Seq × ℕ)` 的多重集，fold 可加引理照旧成立；**探查结构的正确性**（无碰撞丢失）是难点，倾向把「map 层」实现为 trait + 两实现（可信版 ListMap 用于规约锚定，快速版哈希 + 一致性由黄金测试兜底，证明范围声明在 THREAT 文档）

## 8. 测试用例

- [ ] 常规：17 行逐行 diff（重点行集 `>10..>10k+` 与一位小数显示）
- [ ] 全唯一（无截断路径）
- [ ] 精确构造 hit U 上限的合成数据（外推公式激活）
- [ ] 高重复（PCR duplicate 模拟）触发 20%/50%
- [ ] 长序列截断语义（两 read 前 75bp 相同）
