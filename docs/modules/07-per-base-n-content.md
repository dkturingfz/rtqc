# 07 Per base N content

> 状态：☐ 规约中（一期）｜依赖：seq、group(pos)｜最简单的一期模块，也是 05 的伴随统计

## 1. 输出格式（✅ 2026-12-23 冒烟输出确认）

```
>>Per base N content	pass
#Base	N-Count
1	0.0
2	0.0
...
>>END_MODULE
```

- 表头是 `#Base	N-Count`；值是**百分比、double 格式**（`0.0`、如 5.2）
- Base 列沿用全局分组函数（1..9 逐位、之后 2 位组）

## 2. 精确算法（✅ 源码确认：NContent.java，见 14 §10.4）

```
state: 每箱 n_count、total_count（与 05 共享 per-record 单遍累计）
for r in records:
    for (pos, b) in r.seq:
        total[group(pos)] += 1
        if b == 'N': n_count[group(pos)] += 1
render: pct = 100 * n / total（小数位 ⚠️）
```

## 3. 阈值与判定

| 判定 | 条件 | 出处 |
|---|---|---|
| WARN | 任一分组 N 比例 > 5 | limits.txt `n_content warn 5` |
| FAIL | 任一分组 N 比例 > 20 | limits.txt `n_content error 20` |

✅ 源码确认：**无最低覆盖豁免**，全部 group 参与判定；只有精确 `char=='N'` 算 N 计数，
**其它任何字符（A/C/G/T/小写/怪字符）都进 notN**；百分比 = 100×ΣnCount/(ΣnCount+ΣnotNCount)。
ignoreInReport 只看 `n_content ignore`（空文件仍输出表头 ✓）。

⚠️ 是否有最低覆盖豁免（末端箱样本少时噪声 N 放大）。

## 4. 边界与容错语义

- 空文件、全 N（100%）
- 变长 read 末端分母
- 小写 n 是否算 N ⚠️

## 5. 交叉实现对照

⚠️ 三家（FastQC-Rust / RastQC / falco）对照记录填此处。

## 6. Rattle 实现笔记

- 直接复用 05 的 counts 数组（N 槽即本模块计数）——**与 05 合并为同一 fold 的两个读出**，证明只做一次
- 无独立数据结构

## 7. AnTT 规约草稿

复用 05 的 classify/计数可加引理；n-pct 定义一个除法取整。

## 8. 测试用例

- [ ] 常规逐行 diff（重点小数位）
- [ ] 按位置注入 N 的合成数据（触发 5%/20% 两档）
- [ ] 全 N、无 N
- [ ] 变长末端箱
