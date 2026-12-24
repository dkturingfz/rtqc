# 13 FASTQ 解析与编码探测（核心资产）

> 状态：☑ 已固化（2026-12-23 源码级确认：FastQFile.java / Sequence.java / PhredEncoding.java / BaseGroup.java / AnalysisRunner.java）
> rtqc 内部公共组件，非输出模块（决定所有模块的输入口径）

## 1. 职责

1. 字节流 → 记录（id / seq / midLine / qual），**严格 4 行制**（见 §2）
2. 记录级校验与容错（语义与原版逐例一致）
3. "编码探测" = 一道 min-char 常量映射（见 §3）
4. colorspace 检测（仅首条 read 的正则判定）+ 转换
5. 位置分组函数 `BaseGroup`（per-base 系列共用，见 14 §3）

## 2. 原版解析器行为（✅ 源码确认：FastQFile.readNext，`BufferedReader.readLine` 语义）

| 项 | 原版行为 | 备注 |
|---|---|---|
| 行终止符 | Java `readLine()`：`\n`、`\r\n`、`\r` 都接受并剥离；末行无换行符也可读 | rtqc 的 SIMD 换行搜索需覆盖；纯 `\n` 数据是主路径 |
| 多行 FASTQ | **不支持**：seq/qual 各只读一行 | 与原猜测相反（旧假设"原版接受多行"作废） |
| 记录之间空行 | header 读取循环里 `id.length()==0 → continue`——**可跳过空行** | 空行只在这个位置被忽略 |
| header 行 | 必须 `@` 开头，否则抛 `SequenceFormatException("ID line didn't start with '@' at line N")`；内容不校验 | |
| plus 行 | 必须 `+` 开头，否则 `SequenceFormatException("Midline '...' didn't start with '+' at line N")`；不要求与 header 一致 | |
| seq/qual 长度不一致 | **完全不校验**（Sequence 构造也无校验） | 各模块各自按实际长度处理 ⚠️ 黄金测试补一个错位样例确认行为 |
| 非法质量字符 | 解析器不校验；模块层：`char>=150` → QualityCount 抛异常；min<33 → PhredEncoding 抛异常 | 错误传播路径（对文件报告 "Failed" 面板/退出码）⚠️ 小尾巴 |
| 空序列（len 0） | 接受（seq=""），各模块按零长度处理（SequenceLengthDistribution 会 FAIL） | |
| 截断记录 | 抛 `SequenceFormatException("Ran out of data in the middle of a fastq entry.  Your file is probably truncated")` | 4 行任一缺 |
| 大小写 | **seq 统一 `toUpperCase()`**（FastQFile:198-201）；qual 原样 | 所有模块看到大写序列 |
| colorspace | 仅首条 read 正则 `^[GATCNgatcn][\.0123456]+$` → isColorspace；转换见下 | 颜色空间转换逻辑（refBase 逐位推导）二期 |
| Casava 过滤 | `--casava` 模式且未 `--nofilter` 时：`id.indexOf(":Y:")>0` → `setIsFiltered(true)` | 各模块 `ignoreFilteredSequences()` 决定是否跳过 |
| 输入来源 | 文件参数或 stdin（文件名 `stdin:` 前缀）；`.gz` 按扩展名或 content-type 探测 → **MultiMemberGZIPInputStream**（支持多成员 gz）；`.bz2` 按扩展名 | rtqc 三期：gzip（多成员 cut = 天然并行点！） |
| 文件名 | `setFileName` 去掉 `"stdin:"` 前缀 | BasicStats Filename 行 |

## 3. 编码"探测"（✅ PhredEncoding.getFastQEncodingOffset——**无真正探测**）

- **默认：无条件 Sanger**（`Sanger / Illumina 1.9`，offset 33）；min 质量字符 ≥ 64 且文件非空时仅 stderr 建议（不影响输出）
- `--phred64` 强制 offset 64：min==65 → `Illumina 1.3`，否则 `Illumina 1.5`；文件含 < 64 字符 → 抛异常退出
- `minChar < 33` → 抛异常；空文件 → 默认 Sanger（占位值 1000 不触发路径）
- **探测输入 = 全文件质量字符最小值**（无取样）；各质量模块各自独立算 min（PerBaseQualityScores/PerTileQualityScores 各自调同一函数）
- **对 rtqc 含义**：质量直方图按**原始字符值**累计（[150] 槽），offset 只在 render 时减——单遍可行，无两遍

## 4. Rattle 实现笔记

- Reader：`&[u8]` 大块缓冲 + SIMD `\n` 搜索；记录缓冲复用、零逐条分配（FastQC-Rust 技法）；遇 `\r` 处理 readLine 兼容（可先只支持 \n/\r\n、\r 单字符案例列入测试）
- 状态机：固定 4 步（ID → Seq → Mid → Qual）+ 记录间空行跳过 + EOF 截断错误
- 验证策略：**严格 4 行**大幅简化了状态机规约（不用做多行拼接的等价性证明）
- IO 壳：`#[unconfined]` 的 open/read；`--stdin`/`--casava`/`--nofilter`/`--phred64`/`--dup_length`/`--nogroup`/`--expgroup`/`--kmers` 参数面
- 错误路径：`SequenceFormatException` 对应的错误消息文本与进程行为（退出码/输出）⚠️ 实现期核对

### 解析规则只有一处：`next_record`（src/main.rt）

`next_record(data, pos, line_no, last)` 是唯一判断"什么是一条记录"的函数：读出 `pos` 处的记录并前移 `pos` 与行号；
`last = false` 时，数据末尾不完整的记录返回 `None`，由调用者补数据后从同一 `pos` 重试。使用者：

- `parse_into`：stdin 与并行 worker 的内存块
- `parse_stream_rx`：普通文件与 `.gz` 的流式读取
- `ChunkReader`：按记录边界切块；切块时已发现格式错误，因此报告的总是文件中的第一个错误，无需串行重做
- `is_long_read_file`：抽样判断长读

长度过滤、Casava 过滤与大写化同样只有一处：`add_record`。

## 5. AnTT 规约草稿

```
Record 不变式：无强制等长（原版不校验——spec 里如实反映或放宽）
parse: List Byte → Result (List Record) ParseError
parse_step: State → Byte → State（可做成 4 行计数式状态机，无回退）
-- 主引理：parse 与 foldl parse_step 的桥接
-- 引理：合法输入上记录数 = 完整 4 行组数；截断输入必返 ParseError
-- 分组函数 group 单调覆盖（14 §3 的 makeLinearBaseGroups 纯函数）
```

## 6. 测试用例

- [ ] 标准 4 行 ×N（末尾有/无换行）
- [ ] `\r\n` 混合、单独 `\r`
- [ ] 记录间空行（允许）
- [ ] seq 与 qual 长度不等（原版不校验——记录实际行为）
- [ ] 缺 `+` 行、缺 header、截断记录（错误消息）
- [ ] 空文件 / 只有 header
- [ ] 全 A / 全 N / 大小写混合（验证 uppercase）
- [ ] 质量字符 33..126 边界、<33、>=150
- [ ] `--phred64` 双跑
- [ ] `.gz`（含多成员 gz）——三期
- [ ] colorspace 样例（SOLiD 真实数据，二期）
