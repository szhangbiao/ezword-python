# ezword-python Agent 协作指南

欢迎来到 `ezword-python` 项目！本文件定义了 AI 助手在协助开发本仓库时的核心规范、架构契约与协作流程。

---

## 1. 项目概述与定位

- **项目名称**：`ezword-python`
- **核心定位**：针对 Ezword 英语学习系统（覆盖少儿英语、成人英语、考试备考、教材同步等多场景），负责英语词典、开源词书、教材语料、经典例句及音频资源的**采集、清洗、标准化映射与入库**。
- **技术栈**：
  - **语言与开发环境**：Python 3.x
  - **数据库**：本地 Docker PostgreSQL 数据库 + 本地 SQLite 缓存
  - **后端对接**：常规情况下统一使用官方 **Ingest API** 通道（`POST /api/v1/ingest/courses/upsert`）进行数据提交，严禁常规业务中直连 PG 数据库写入（保证契约校验、任务追溯与素材关联机制完整生效）。对齐 `ezword-server` 服务端架构。
  - **音频处理**：有道发音 API + Python `edge-tts`（带前置静音填充）+ `pydub`
  - **依赖与凭证**：依赖清单见 `requirements.txt`（离线生成 JSON 零第三方依赖，仅调用 Ingest API 需要 `requests`）；凭证通过环境变量 `INGEST_API_KEY` 或 `main.py --api-key` 显式提供，代码内不设默认 Key

---

## 2. 目标数据结构契约（暂定基线）

采集与清洗后的数据，当前以 [ezword-课程结构与导入字段说明.md](../docs/ezword-课程结构与导入字段说明.md) 中定义的 **五层树状模型** 作为暂定基线契约。后续在数据采集与分析过程中，**可根据实际源数据的特点对该结构进行迭代优化与调整**：

```text
course_packs (课程包 / 元信息 / 类型 / 难度分级)
└── course_chapters (章节 / 单元 Unit)
    └── course_lessons (课次 Lesson)
        ├── words (词条：单词 / 短语 / 长句 / 阅读段落)
        └── practice_lines (练习句：英文 / 中译 / 语块拆分 chunks / 重读标记)
```

### 核心幂等要求
- 所有节点必须具备全局唯一的 `externalId`。
- 层级 ID 命名推荐规则：`dict_{bookId}/ch_{ch_idx}/l_{l_idx}/w_{w_idx}`。
- 同一 `source + externalId` 重复导入时触发 `upsert`（自动更新非覆盖）。

---

## 3. 数据资源清单 (Data Assets)

**原始数据源统一存放在 `sources/` 目录**（`data/` 仅用于存放产出：样例、离线整树与静态导出，不存放原始语料），主要来源参见 [README.md](../README.md)：

| 目录 | 内容 | 对应模块 |
| --- | --- | --- |
| `sources/dict/` | `kajweb/dict` 词书 ZIP（80+ 本，含 CET4/6、考研、同步教材） | `src/parsers/dict_parser.py`、`src/services/dict_ingest_service.py` |
| `sources/ECDICT/` | `ecdict.csv` 大词库（音标、释义、词频、`tag` 考试标签） | `src/parsers/ecdict_parser.py`、`src/services/ecdict_ingest_service.py` |
| `sources/iReader/` | NCE1~4 及 3A~6A 的 MP3 + LRC 时间戳字幕、`book.json` | `src/parsers/nce_parser.py`、`src/services/nce_ingest_service.py` |
| `sources/xingrong-courses/` | 星荣口语表达课 `data/courses/*.json` | `src/parsers/xingrong_parser.py`、`src/services/xingrong_ingest_service.py` |
| `sources/DictionaryData/` | 词汇难度、认知率与词频补充 CSV | 待接入 |
| `sources/english-dictionary/` | 牛津 / 柯林斯 / 简明英汉等词典语料 | 待接入 |

产出目录：`data/examples/`（阶段二人工确认用样例 JSON）、`data/ingest_output/`（离线整树产物）、`data/export/`（`main.py --target json` 默认导出目录）。

---

## 4. 工程级别代码设计规范（项目级 & 可重复运行 & 易维护）

为了保证代码具备**项目级别可维护性、高扩充性与安全可重复运行能力**，所有 Python 代码开发必须遵守以下规范：

1. **项目结构模块化（非一次性单文件脚本）**：
   - 统一采用 `src/` 包结构：`config.py`、`parsers/`（按源解析）、`transformers/ezword_builder.py`（五层树构建）、`services/`（按源分立的 `*_ingest_service.py`）。
   - 统一命令行入口为根目录 `main.py`，默认离线生成 JSON，显式指定 `--target api` 才访问 Ingest API：
     - `python main.py --source dict --target json --max-words 40`
     - `python main.py --source nce --target api --upload-assets --max-units 5`（需先设置 `INGEST_API_KEY`）
   - 素材上传仅在 `--source nce --target api --upload-assets` 且凭证存在时执行，禁止隐式上传。
2. **幂等性与可重复运行（Re-runnability & Idempotency）**：
   - 保证脚本可以重复无副作用运行。
   - 常规入库统一通过 **Ingest API**（`POST /api/v1/ingest/courses/upsert`）进行整树幂等 Upsert 提交。不直连 PG 数据库写表。
   - 凭证只从环境变量 `INGEST_API_KEY` 或 `--api-key` 读取，不写入代码默认值。
3. **健壮性与可维护性**：
   - 使用标准类型注解（Type Hints）与统一日志库（`logging`），严禁泛滥使用裸 `print`。
   - 实现单条数据容错隔离：单个异常节点不应导致整批 ETL 崩溃。
4. **工具使用守则**：
   - 严禁使用 shell 命令（如 `sed`、`echo`、`cat << EOF`）直接读写或查看文件。
   - 必须使用内置工具 `write_file`、`replace_file_content`、`read_file`、`find_files`、`grep` 等。
5. **依赖与验证**：
   - 第三方依赖统一登记在 `requirements.txt`；HTTP 依赖 `requests` 按需导入，离线构建不得因缺少第三方库而失败。
   - 核心逻辑与 CLI 参数校验由 `tests/` 下的标准库 `unittest` 覆盖，改动后运行 `python3 -m unittest discover -s tests` 验证。
