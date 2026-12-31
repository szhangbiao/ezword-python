# ezword-python 数据开发计划

本项目是 `ezword` 系统的英语词典、词书、教材与短语例句的数据采集与 ETL 数据工厂（ezword-python）。旨在为系统采集、清洗、整合高质量的数据，并全面支撑**听、说、读、写**四维学习场景。

数据以 [ezword-课程结构与导入字段说明.md](ezword-课程结构与导入字段说明.md) 中定义的 **五层树状模型** 为基础；入库时统一使用官方 **Ingest API** 通道（`POST /api/v1/ingest/courses/upsert`）提交。

---

## 阶段规划与架构落地现状

### 阶段一：开源数据源分析与基础解析器搭建（已完成）
- **目标**：全面梳理 [README.md](../README.md) 中列出的开源数据源特点，搭建模块化解析器 (`src/parsers/`)。
- **已落地成果**：
  1. **开源词书与教材数据 (`sources/dict`)**：支持 `bookLists.txt` 中全量 **81 本** 官方词书元数据与 81 个离线 ZIP 压缩包（包含 CET4/6、考研、专四专八、雅思、托福、GRE、人教版 PEP 小学英语 3A~6B 等）。
  2. **ECDICT 权威大词库 (`sources/ECDICT`)**：实现 77 万词条的高性能流式解析器 (`ecdict_parser.py`)。
  3. **iReader 教材语料 (`sources/iReader`)**：支持新概念英语（美音 `NCE1`~`4` 与英音 `85/NCE1`~`4`）及译林版小学英语（`3A`~`6B`）。
  4. **星荣口语表达课 (`sources/xingrong-courses`)**：解析真实 JSON 语料中的场景造句与表达语块。

### 阶段二：样例 JSON 先行生成与规则微调（已完成）
- **核心原则**：**样例先行，无前缀命名，精简 externalId**。在 `data/examples/` 目录下生成各源的标准样例 JSON 供校验。
- **落地样例清单**：
  1. `nce1.json`：新概念英语第一册美音（`externalId: "nce1"`, `title: "新概念英语第一册美音"`）。
  2. `nce85_1.json`：新概念英语第一册英音（`externalId: "nce85_1"`, `title: "新概念英语第一册英音"`）。
  3. `yl_3a.json`：译林版小学英语三年级上册（`externalId: "yl_3a"`, 特殊三部分单元处理与【Word】/【Cartoon】/【Story】格式化）。
  4. `dict_cet43.json`：四级词书样例（`externalId: "dict_cet43"`，由 `bookLists.txt` 的 `book_id: CET4_3` 派生）。
  5. `xingrong.json`：星荣口语表达课样例（`externalId: "xingrong_speak"`）。
  6. `oxf_basic.json` / `oxf_inter.json` / `oxf_adv.json`：牛津 3000 核心词渐进式三级专有课程。
  7. `col_basic.json` / `col_inter.json` / `col_adv.json`：柯林斯 3~5 星高频词渐进式三级专有课程。

### 阶段三：生产级 Python ETL 架构设计与 Ingest API 入库（已完成）
- **架构落地细节**：
  - **解耦设计（基础词典 vs 课程包）**：
    - **基础查词底座**：不走 5 层树课程模型，而是直接由 `src/services/dictionary_db_builder.py` 离线构建为纯净的 SQLite 数据库：`db/ecdict_master.db`（77万全量词典）与 `db/ecdict_core.db`（8,669 词精简版），用于手动上传至 CloudBase CDN / 客户端本地离线检索。
    - **专有课程包**：基于 Oxford 和 Collins 维度划分，按**每课 20 词、每单元 100 词**切分为 6 门渐进式课程包（基础篇、进阶篇、高阶篇），去除 `[Collins X星]` 等多余描述，保持 `meaning` 纯净。数据源为**上一步产出的 `db/ecdict_master.db`（`dictionary` 表）**，因此需先执行 `python main.py --source ecdict-db`；该库缺失时直接报错退出，不再静默产出空课程。`--source ecdict` 支持 `--target api`（逐门提交 6 门课程）、`--output`（输出目录）与 `--max-words`（牛津/柯林斯各维度采样上限）。
  - **iReader 特殊资源转换处理**：
    - **美音 vs 英音**：默认 `NCE1`~`4` 标题为`新概念英语第X册美音`（`externalId: nceX`）；`85/` 目录为`新概念英语第X册英音`（`externalId: nce85_X`）。
    - **译林版课本 (`3A`~`6B`)**：每个 Unit 包含 Word Lists、Cartoon Time、Story Time 三部分。**单词表（Word Lists）强制排在 Lesson 1**；课次标题由 LRC 头部大标题格式化为 `Unit X Title【Word】`、`Unit X Title【Cartoon】`、`Unit X Title【Story】`；`externalId` 统一以 `yl_` 为前缀（如 `yl_3a`）。
  - **模块划分**：
    - `src/config.py`：统一路径与默认分包参数。
    - `src/parsers/`：按源独立解析（`dict_parser.py`, `ecdict_parser.py`, `ireader_parser.py`, `xingrong_parser.py`）。
    - `src/transformers/ezword_builder.py`：标准五层树构建工厂。
    - `src/services/`：数据服务层（`dict_ingest_service.py`, `ecdict_ingest_service.py`, `ireader_ingest_service.py`, `xingrong_ingest_service.py`, `dictionary_db_builder.py`）。
  - **统一调度入口**：
    - `main.py`：统一 CLI 控制台调度器，支持 `--source dict | nce | xingrong | ecdict | ecdict-db`。
    - `scripts/generate_all_examples.py`：一键调用 `src/` 下模块刷新生成 `data/examples/` 下的所有样例 JSON。

---

## 特殊规则与规范汇总

| 规则维度 | 具体规范说明 | 涉及文件 |
| --- | --- | --- |
| **`externalId` 命名** | 全项目统一保持简短且高度可识别：`nce1`, `nce85_1`, `yl_3a`, `xingrong_speak`, `oxf_basic`, `col_basic`；词书统一为 `dict_{book_id 小写去下划线}`（如 `dict_cet43`，81 本内唯一） | 全局 `src/` |
| **基础词典 (Dictionary)** | 不走课程 5 层树，由 `ecdict_parser` 直接构建 `ecdict_master.db` (77万词) 和 `ecdict_core.db` (8.6k词) 托管 CloudBase | `src/services/dictionary_db_builder.py` |
| **译林课本 (Yilin)** | 每个 Unit 分为 Word/Cartoon/Story 三部分；**Word 置顶为 Lesson 1**；标题为 `Unit X Title【Word/Cartoon/Story】`；前缀 `yl_` | `src/parsers/ireader_parser.py` |
| **新概念英语 (NCE)** | 默认 `NCE` 为美音（标题后缀 `美音`）；`85/` 为英音（标题后缀 `英音`，前缀 `nce85_`） | `src/services/ireader_ingest_service.py` |
| **释义文本 (Meaning)** | 去除 `[Collins 4星]` 等硬编码格式化前缀，保持 `meaning` 字段纯净释义 | `src/services/ecdict_ingest_service.py` |
| **开源词书 (dict)** | 100% 覆盖 `bookLists.txt` 中 81 本词书；支持单本（`--book-zip`）与全量 81 本（`--all-books [--max-books N]`）自动化批处理入库 | `src/services/dict_ingest_service.py` |
