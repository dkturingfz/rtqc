# 08 Sequence Length Distribution

> 状态：☐ 规约中（一期）｜依赖：每条记录长度

## 1. 输出格式（✅ 2026-12-23 冒烟输出确认）

```
>>Sequence Length Distribution	warn
#Length	Count
64-65	4.0
66-67	2.0
68-69	1.0
...
120-121	24.0
>>END_MODULE
```

- **长度 bin 规则实测**：对齐偶数边界的 2 宽区间（64-65、66-67、…），范围内**零计数 bin 也打印**（72-73	0.0）
- ⚠️ 更长读（>100bp+）时 bin 宽是否扩大（如 10 宽）待长读补测；恰好单 bin（等长）时的显示（预期单值 `35`）待补测
- Count 是 double 格式（`4.0`）

## 2. 精确算法（伪码）

```
state: [u64; MAX_LEN+1] 精确长度直方图（MAX_LEN ⚠️ 原版上限，超长处理）
for r in records: hist[len] += 1
render: 精确直方图按原版规则合并成输出 bin
```

## 3. 阈值与判定

| 判定 | 条件 | 出处 |
|---|---|---|
| WARN | 长度可变（任一非主 bin 计数 > 阈值?）或最短 < 5bp | ⚠️ |
| FAIL | ⚠️ 记忆中有「任一 read < 5bp」档，行级核对 |

⚠️ 变长的量化定义（阈值是「非众数 bin 的占比」还是绝对计数）核对。

## 4. 边界与容错语义

- 空文件：输出 "0"bin? summary ⚠️
- 长度完全一致（最常见 Illumina 情形，恒 PASS）
- 等长但极短（<5bp 触发档位）
- 超长（> MAX_LEN 上限的长度并入末 bin 或禁用模块 ⚠️）

## 5. 交叉实现对照

⚠️ RastQC 对长读的处理（cap 1000 是它的内存策略，**输出语义仍须原版**——核对原版对 >50kb 读此模块的行为）；FastQC-Rust 记录填此。

## 6. Rattle 实现笔记

- 定长数组 + 单 fold；与 01 的 min/max/len_sum 同一累计器
- 输出 bin 化是纯函数 `render_bins(hist)`，规约薄

## 7. AnTT 规约草稿

```antt
abbrev pub len-hist : List ℕ → ℕ → ℕ   -- 可加引理同 02
abbrev pub render-bin : List (ℕ × ℕ) → List (ℕ × ℕ)  -- 合并纯函数
```

## 8. 测试用例

- [ ] 等长数据（单 bin）
- [ ] 跨 bin 边界的变长（如 39/41/45 混合）
- [ ] <5bp read
- [ ] 长读跨越原版 MAX_LEN 上限
- [ ] 空 / 单 read
