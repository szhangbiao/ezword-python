# ezword-python 数据源采样分析与课程结构对齐总结

本文档汇总并对比分析了存放在 `sources/` 目录下的 6 大典型开源英语数据源的特征，并给出其向 [ezword-课程结构与导入字段说明.md](ezword-课程结构与导入字段说明.md) 中定义的**五层树状模型**及**离线查词数据库**的标准化对齐指导。

---

## 1. 数据源采样特征分析

### 1.1 `sources/dict` (`kajweb/dict`) —— 词书与同步教材库 (81 本全量词书)
- **存储形式**：`bookLists.txt` 目录清单与 `sources/dict/book/` 下的 81 个 ZIP 压缩包（内含 JSON Lines 格式 `.json` 文件）。
- **包含内容**：81 本权威词书（CET4/6、考研、专四专八、雅思、托福、GRE、SAT、GMAT、BEC、人教版 PEP 小学英语 3A~6B 等）。
- **字段丰富度**：★★★★★（极高）
  - `headWord`：单词 / 短语正文
  - `ukphone` / `usphone`：英美式国际音标
  - `trans`：包含词性 `pos`、中文释义 `tranCn` 及英文解释 `tranOther`
  - `sentence`：高品质双语例句（`sContent` + `sCn`）
  - `phrase`：常用词组与短语搭配（`pContent` + `pCn`）
  - `remMethod`：词根词缀助记
- **对应模块**：[src/parsers/dict_parser.py](file:///D:/booslink/ezword-python/src/parsers/dict_parser.py) 与 [src/services/dict_ingest_service.py](file:///D:/booslink/ezword-python/src/services/dict_ingest_service.py)（支持全量 81 本自动化批处理入库）。

---

### 1.2 `sources/ECDICT` (`skywind3000/ECDICT`) —— 权威大词典与专有阶梯课
- **存储形式**：CSV 文件 (`ecdict.csv`，77 万词条)。解析器显式指定该文件名（目录下同时存在 `ecdict.mini.csv` 样例文件，早期「取目录首个 CSV」的实现会因文件系统顺序随机选错源）。
- **字段特征**：
  - `word`：单词正文
  - `phonetic`：音标
  - `translation` & `definition`：简明释义与详细释义
  - `tag`：考试标签（`zk`, `gk`, `cet4`, `cet6`, `toefl`, `ielts`, `gre`, `oxford3000`）
  - `frq` & `collins`：词频排名与柯林斯星级（1~5星）
- **对应模块与解耦设计**：
  1. **查词底座**：[src/services/dictionary_db_builder.py](file:///D:/booslink/ezword-python/src/services/dictionary_db_builder.py) 离线生成 `ecdict_master.db` (77万词) 与 `ecdict_core.db` (8.6k词)。
  2. **专有课程**：[src/services/ecdict_ingest_service.py](file:///D:/booslink/ezword-python/src/services/ecdict_ingest_service.py) 查 `db/ecdict_master.db`（`dictionary` 表，上一步产物）按 Oxford 和 Collins 维度划分为 6 门三级阶梯课程（`oxf_basic/inter/adv`, `col_basic/inter/adv`）。

---

### 1.3 `sources/iReader` —— 新概念英语 (美音/英音) 与 译林版小学英语 (3A~6B)
- **存储形式**：目录 `sources/iReader/resources/` 下的 `book.json` + MP3 音频 + LRC 毫秒级时间戳字幕。
- **包含内容**：
  - 美音新概念：`NCE1`~`4`（标题 `新概念英语第X册美音`，`externalId: nce1`）
  - 英音新概念：`85/NCE1`~`4`（标题 `新概念英语第X册英音`，`externalId: nce85_1`）
  - 译林小学英语：`3A`~`6B`（标题 `译林版小学英语X年级X册`，`externalId: yl_3a`）
- **对应模块**：[src/parsers/ireader_parser.py](file:///D:/booslink/ezword-python/src/parsers/ireader_parser.py) 与 [src/services/ireader_ingest_service.py](file:///D:/booslink/ezword-python/src/services/ireader_ingest_service.py)（智能处理译林课本【Word】/【Cartoon】/【Story】结构并支持素材上传）。

---

### 1.4 `sources/xingrong-courses` —— 星荣口语表达课
- **存储形式**：`data/courses/*.json`（地道句型与场景表达）。
- **对应模块**：[src/parsers/xingrong_parser.py](file:///D:/booslink/ezword-python/src/parsers/xingrong_parser.py) 与 [src/services/xingrong_ingest_service.py](file:///D:/booslink/ezword-python/src/services/xingrong_ingest_service.py)（`externalId: xingrong_speak`）。

---

## 2. 统一映射指南与代码实现矩阵

| 数据源 | 数据源文件 | 核心转换 Parser | Ingest & DB Service | 生成的 Example/DB 产物 |
| :--- | :--- | :--- | :--- | :--- |
| **开源词书 (dict)** | `bookLists.txt` & `book/*.zip` | `src/parsers/dict_parser.py` | `src/services/dict_ingest_service.py` | `data/examples/dict_cet43.json` |
| **新概念美音 (NCE)** | `resources/NCE1`~`4` | `src/parsers/ireader_parser.py` | `src/services/ireader_ingest_service.py` | `data/examples/nce1.json` |
| **新概念英音 (NCE85)** | `resources/85/NCE1`~`4` | `src/parsers/ireader_parser.py` | `src/services/ireader_ingest_service.py` | `data/examples/nce85_1.json` |
| **译林课本 (Yilin)** | `resources/3A`~`6B` | `src/parsers/ireader_parser.py` | `src/services/ireader_ingest_service.py` | `data/examples/yl_3a.json` |
| **ECDICT 查词库** | `ecdict.csv` | `src/parsers/ecdict_parser.py` | `src/services/dictionary_db_builder.py` | `db/ecdict_master.db`, `db/ecdict_core.db` |
| **牛津/柯林斯阶梯课** | `db/ecdict_master.db`（`--source ecdict-db` 产物） | —（直接查 SQLite `dictionary` 表） | `src/services/ecdict_ingest_service.py` | `oxf_basic.json`, `col_basic.json` 等 |
| **星荣口语课** | `data/courses/*.json` | `src/parsers/xingrong_parser.py` | `src/services/xingrong_ingest_service.py` | `data/examples/xingrong.json` |
