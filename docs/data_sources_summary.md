# ezword-python 数据源采样分析与课程结构对齐总结

本文档汇总并对比分析了存放在 `sources/` 目录下的 6 大典型开源英语数据源的特征，并给出其向 [ezword-课程结构与导入字段说明.md](ezword-课程结构与导入字段说明.md) 中定义的**五层树状模型**对齐的映射指导。

---

## 1. 数据源采样特征分析

### 1.1 `sources/dict` (`kajweb/dict`) —— 词书与同步教材库
- **存储形式**：ZIP 压缩包（内含 JSON Lines 格式 `.json` 文件）。
- **包含内容**：60+ 本权威词书（CET4/6、考研、专四专八、雅思、托福、GRE、SAT、GMAT、BEC、人教版/外研版/北师大版中小学全套教材）。
- **字段丰富度**：★★★★★（极高）
  - `headWord`：单词 / 短语正文
  - `ukphone` / `usphone`：英美式国际音标
  - `trans`：包含词性 `pos`、中文释义 `tranCn` 及英文解释 `tranOther`
  - `sentence`：高品质双语例句（`sContent` + `sCn`）
  - `phrase`：常用词组与短语搭配（`pContent` + `pCn`）
  - `remMethod`：词根词缀助记（如：`sens(感觉) + ible -> 可感觉到的`）
  - `relWord` / `syno`：同根词与同近义词派生
- **应用场景**：**背单词 / 词书课程**的主力数据源（完全匹配 `words` 词条及 `practice_lines` 练习句）。

---

### 1.2 `sources/ECDICT` (`skywind3000/ECDICT`) —— 权威大词典
- **存储形式**：CSV 文件 (`ecdict.csv`)。
- **字段特征**：
  - `word`：单词正文
  - `phonetic`：音标
  - `translation` & `definition`：简明释义与详细释义
  - `tag`：考试标签（`zk`, `gk`, `cet4`, `cet6`, `toefl`, `ielts`, `gre`, `oxford3000`）
  - `frq` & `collins`：词频排名与柯林斯星级
  - `exchange`：词形变化（复数、过去式、比较级等，如 `p:apples/d:applied`）
- **应用场景**：作为**全局基础大词典（Word Bank）**，用于词频筛选、词形校验及补充标签。

---

### 1.3 `sources/xingrong-courses` (星荣英语笔记 / 句乐部)
- **存储形式**：PDF 解析脚本 + TypeScript `seed.ts`。
- **字段特征**：
  - `coursePack`：课程包（如《星荣零基础学英语》）
  - `course`：具体课次/章节
  - `statement`：地道句型、整句英文 `en`、中文 `zh` 及其发音音频
- **应用场景**：**场景口语 / 长句听写 / 语法表达课**的核心语料源（完全匹配 `practice_lines` 和 `content_type: "speaking/reading"`）。

---

### 1.4 `sources/DictionaryData` (`LinXueyuanStdio/DictionaryData`)
- **存储形式**：以 `>` 分隔的 CSV（`word.csv`, `book.csv`）。
- **字段特征**：
  - `vc_vocabulary`：词汇
  - `vc_phonetic_uk` / `vc_phonetic_us`：英美音标
  - `vc_frequency` / `vc_difficulty` / `vc_acknowledge_rate`：词频、难度系数与认知率
- **应用场景**：补充词汇难度分级与认知率数据。

---

### 1.5 `sources/english-dictionary` & `sources/iReader`
- **存储形式**：牛津双语词典（OALD4/8）与阅读文本语料。
- **应用场景**：语篇阅读与高级例句补充。

---

## 2. 统一目标课程数据结构对齐指南

根据各源数据特点，向 [ezword-课程结构与导入字段说明.md](ezword-课程结构与导入字段说明.md) 的 **五层树模型** 靠拢的标准化映射规范如下：

```mermaid
graph TD
    A[sources 数据源] --> B[对应课程包 course_packs]
    B --> C[章节 course_chapters]
    C --> D[课次 course_lessons]
    D --> E1[词条 words]
    D --> E2[练习句 practice_lines]
```

### 映射细则表

| 目标层级 | 目标字段 | `sources/dict` 来源 | `sources/ECDICT` 来源 | `sources/xingrong-courses` 来源 |
| :--- | :--- | :--- | :--- | :--- |
| **课程包 `course_packs`** | `externalId` | `dict_{bookId}` | `ecdict_master` | `xingrong_{packId}` |
| | `title` | 词书标题（如 `四级真题核心词`） | `ECDICT 权威大词典` | `星荣零基础学英语` |
| | `type` | `words` | `words` | `speaking` / `general` |
| **章节 `course_chapters`** | `externalId` | `dict_{bookId}/ch_{n}` | `ecdict/ch_{n}` | `xingrong/ch_{n}` |
| | `name` | `Unit {n}` 或按词频分组名 | 按字母表或词频分组 | 课时大类 |
| **课次 `course_lessons`** | `externalId` | `dict_{bookId}/ch_{n}/l_{m}` | `ecdict/ch_{n}/l_{m}` | `xingrong/ch_{n}/l_{m}` |
| | `title` | `Lesson {m}`（建议每课 20~30 词） | `Lesson {m}` | 对应 PDF 的 Lesson 标题 |
| **词条 `words`** | `externalId` | `dict_{bookId}/.../w_{k}` | `ecdict/.../w_{k}` | - |
| | `word` | `headWord` | `word` | - |
| | `kind` | 判断是否含空格 -> `word` / `phrase` | `word` / `phrase` | - |
| | `phonetic` | `/{ukphone or usphone}/` | `/{phonetic}/` | - |
| | `meaning` | `trans[].tranCn` 拼接 | `translation` | - |
| | `example` | `sentence.sentences[0].sContent` | - | - |
| | `exampleZh` | `sentence.sentences[0].sCn` | - | - |
| **练习句 `practice_lines`**| `externalId` | `dict_{bookId}/.../s_{k}` | - | `xingrong/.../s_{k}` |
| | `en` | `sentence.sentences[i].sContent` | - | `statement.en` |
| | `zh` | `sentence.sentences[i].sCn` | - | `statement.zh` |
| | `chunksJson` | 英文按空格/标点切分为数组 | - | 语块切分数组 |

---

## 3. 采样工具与结论
已通过脚本 [scripts/sample_extractor.py](file:///D:/booslink/ezword-python/scripts/sample_extractor.py) 完成各源数据的结构采样，样本存放在 [data_sources_samples.json](file:///D:/booslink/ezword-python/docs/data_sources_samples.json) 中。

下一步可根据此对齐指南，为各数据源建立模块化的 ETL Parser（置于 `src/parsers/` 下）并导入目标系统。
