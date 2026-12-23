# 模块规约文档索引（M1 产出）

每模块一份分文档，模板见 [00-template.md](00-template.md)。
**规则：每份文档评审通过（阈值有 Java 源码行级出处、伪码无歧义、交叉实现分歧已裁决）之前，对应模块不得开工写代码。**

裁决优先级：原版 FastQC Java 源码 > 官方文档 > FastQC-Rust（其 equivalence 页面）> RastQC / falco（仅用于交叉验证与坑位提示）。

⚠️ = 待核对（M1 从原版源码确认）；文档中所有写明「出处」的数字必须落实为 `文件:行号`。

| # | 模块 | 文档 | 一期 | 状态 |
|---|------|------|------|------|
| — | 模板 | [00-template.md](00-template.md) | — | — |
| — | FASTQ 解析与编码探测 | [13-fastq-parser.md](13-fastq-parser.md) | ✅ | ☑ 已固化（源码确认：4行制/编码/uppercase/colorspace/casava） |
| 1 | Basic Statistics | [01-basic-statistics.md](01-basic-statistics.md) | ✅ | ☑ 已固化 |
| 2 | Per base sequence quality | [02-per-base-sequence-quality.md](02-per-base-sequence-quality.md) | ✅ | ☑ 已固化 |
| 3 | Per tile sequence quality | [03-per-tile-sequence-quality.md](03-per-tile-sequence-quality.md) | 二期 | ✔ 已验证（M3） |
| 4 | Per sequence quality scores | [04-per-sequence-quality-scores.md](04-per-sequence-quality-scores.md) | ✅ | ☑ 已固化（阈值阈值已确认；众数tie-break细节⚠️小项） |
| 5 | Per base sequence content | [05-per-base-sequence-content.md](05-per-base-sequence-content.md) | ✅ | ☑ 已固化 |
| 6 | Per sequence GC content | [06-per-sequence-gc-content.md](06-per-sequence-gc-content.md) | 二期 | ✔ 已验证（M3） |
| 7 | Per base N content | [07-per-base-n-content.md](07-per-base-n-content.md) | ✅ | ☑ 已固化 |
| 8 | Sequence Length Distribution | [08-sequence-length-distribution.md](08-sequence-length-distribution.md) | ✅ | ☑ 已固化 |
| 9 | Sequence Duplication Levels | [09-sequence-duplication-levels.md](09-sequence-duplication-levels.md) | 二期 | ✔ 已验证（M4） |
| 10 | Overrepresented sequences | [10-overrepresented-sequences.md](10-overrepresented-sequences.md) | 二期 | ✔ 已验证（M4） |
| 11 | Adapter Content | [11-adapter-content.md](11-adapter-content.md) | 二期 | ✔ 已验证（M3） |
| 12 | K-mer Content | [12-kmer-content.md](12-kmer-content.md) | 二期（**默认禁用**，见 14 §6） | ✔ 已验证（M3：`--kmers` 开启路径已实测） |
| — | **全局规则（阈值表/分组/格式化/边界）** | [14-format-rules.md](14-format-rules.md) | — | ✅ M1 完成：16 项源码核对（§9+§10）+ 解析器，余 6 小尾巴（§10.8） |

状态流转：☐ 规约中 → ☑ 已固化（可开工）→ ⚒ 已实现 → ✔ 已验证（`bazel build` 全绿 + 黄金 diff 为零）

## 外部参考实现的本地副本

交叉核对前需在本机装好（环境准备，非项目里程碑）：

| 工具 | 用途 | 安装方式 |
|---|---|---|
| FastQC（Java 原版） | 唯一权威：阈值、行为、输出 | 官网 / bioconda |
| FastQC-Rust | 最快兼容实现；equivalence 页面 | `cargo install fastqc-rust` 或 release 二进制 |
| falco（可选） | 交叉验证 + 容错语义提示 | bioconda |
| sequali（可选） | 性能技法参考（AGPL，只读思想） | `pip install sequali` |
