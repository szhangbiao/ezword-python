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

所有待采集或下载的数据源存放在 `data/` 目录下（或通过远程 API/仓库拉取），主要来源参见 [README.md](../README.md)：
1. **ECDICT 大词库**（`data/ecdict.csv`）：包含几十万词条、国际音标、详细释义、词频及 `tag` 考试标签（CET4/CET6/高考/托福/雅思等）。
2. **开源词书与教材数据**（`kajweb/dict` 词书库、人教版/外研社版同步教材、新概念英语 NCE 课文与例句）。
3. **海量词表与语法库**（`english-words`, `Mor`, `103976`, `en2zh`, `DictionaryData` 等）。

---

## 4. 工程级别代码设计规范（项目级 & 可重复运行 & 易维护）

为了保证代码具备**项目级别可维护性、高扩充性与安全可重复运行能力**，所有 Python 代码开发必须遵守以下规范：

1. **项目结构模块化（非一次性单文件脚本）**：
   - 统一采用包目录结构（如 `src/` 包含 `config`, `database`, `parsers`, `transformers`, `services`）。
   - 提供统一的命令行入口（如 `main.py` 或 CLI 参数控制），支持指定任务运行（如 `python main.py --source dict --target api`）。
2. **幂等性与可重复运行（Re-runnability & Idempotency）**：
   - 保证脚本可以重复无副作用运行。
   - 常规入库统一通过 **Ingest API**（`POST /api/v1/ingest/courses/upsert`）进行整树幂等 Upsert 提交。不直连 PG 数据库写表。
3. **健壮性与可维护性**：
   - 使用标准类型注解（Type Hints）与统一日志库（`logging`），严禁泛滥使用裸 `print`。
   - 实现单条数据容错隔离：单个异常节点不应导致整批 ETL 崩溃。
4. **工具使用守则**：
   - 严禁使用 shell 命令（如 `sed`、`echo`、`cat << EOF`）直接读写或查看文件。
   - 必须使用内置工具 `write_file`、`replace_file_content`、`read_file`、`find_files`、`grep` 等。
