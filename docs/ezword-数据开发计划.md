# ezword-python 数据开发计划

本项目是 `ezword` 系统的英语词典、词书、教材与短语例句的数据采集与 ETL 数据工厂（ezword-python）。旨在为系统采集、清洗、整合高质量的数据，并全面支撑**听、说、读、写**四维学习场景。

数据当前以 [ezword-课程结构与导入字段说明.md](ezword-课程结构与导入字段说明.md) 中定义的 **五层树状模型** 作为暂定参考基线，后续在数据采样分析过程中可结合实际源数据特点进行优化调整；入库时统一使用官方 **Ingest API** 通道（`POST /api/v1/ingest/courses/upsert`）提交。

---

## 阶段规划

### 阶段一：开源数据源分析与示例采样（当前阶段）
- **目标**：全面梳理 [README.md](../README.md) 中列出的开源数据源特点，提取示例数据。
- **任务**：
  1. **分析开源词书与教材数据 (`kajweb/dict`)**：分析 60+ 本词书 JSON/ZIP 文件的字段结构（包含 `headWord`, `usphone`, `ukphone`, `trans`, `sentence`, `phrase`, `relWord` 等）。
  2. **分析 ECDICT 大词库**：分析 `ecdict.csv` 的字段格式（包含音标、简明释义、详细释义、词频及 `tag` 考试标签）。
  3. **分析教材语料 (NCE 等)**：提取课文、长句拆分及情景对话数据。

### 阶段二：样例 JSON 先行生成与结构微调（核心安全策略）
- **核心原则**：**样例先行，确认后再全量**。针对每种源数据类型，先生成 1 份符合五层树契约的标准 Example JSON 样例文件（存储在 `data/examples/` 目录下），供人工检查和微调，确认无误后再启动全量批处理。
- **样例生成清单**：
  1. `example_dict_cet4.json`：针对 `sources/dict`（词书/同步教材类）生成的样例 JSON。
  2. `example_nce1.json`：针对 `sources/iReader`（新概念 NCE 长音频 + LRC 时间戳）生成的样例 JSON。
  3. `example_xingrong.json`：针对 `sources/xingrong-courses`（场景口语/表达课）生成的样例 JSON。
  4. `example_ecdict.json`：针对 `sources/ECDICT`（词库大纲类）生成的样例 JSON。
- **结构微调与确认**：根据生成的 Example JSON 文件，检查字段对齐（`words`、`practice_lines`、`chunksJson`、`startTimeMs`/`endTimeMs` 等），用户确认无误后再进入阶段三。

### 阶段三：生产级 Python ETL 架构设计与 Ingest API 入库
- **目标**：按照**项目级别、模块化、可重复运行（幂等）、易维护**的规范设计 ETL 架构，并统一通过 Ingest API 执行全量数据入库。
- **架构设计（已落地）**：
  - `src/config.py`：路径与默认分包参数；`INGEST_API_URL` 可由环境变量覆盖，`INGEST_API_KEY` 无默认值，必须由 `INGEST_API_KEY` 环境变量或 `--api-key` 显式提供。
  - `src/parsers/`：按源分立的解析模块（`dict_parser.py`, `ecdict_parser.py`, `nce_parser.py`, `xingrong_parser.py`）。
  - `src/transformers/ezword_builder.py`：标准五层树构建层，将源数据转为 `CoursePack` 统一契约。
  - `src/services/`：按源分立的 4 个导入服务（`dict_ingest_service.py`, `ecdict_ingest_service.py`, `nce_ingest_service.py`, `xingrong_ingest_service.py`），各自构建整树并调用 `POST /api/v1/ingest/courses/upsert`；NCE 服务额外支持先上传 MP3/LRC 素材获取 `audioAssetId` / `lrcAssetId`，且仅在显式开启 `--upload-assets` 时上传。
  - `main.py`：统一 CLI 入口，默认 `--target json` 离线产出到 `data/export/`，显式 `--target api` 才提交网络请求；`--source` 支持 `dict` / `ecdict` / `nce` / `xingrong`。
  - `requirements.txt`：仅 `requests` 一个第三方依赖，且按需导入，离线 JSON 生成零依赖。
  - `tests/test_pipeline.py`：标准库 `unittest` 覆盖构建器、解析器、凭证安全与 CLI 参数校验。
- **任务**：
  1. 建立 `src/` 包结构，实现模块分离与单元容错。（已完成）
  2. 实现整树幂等提交机制：通过 Ingest API Upsert 通道提交（`externalId + source` 确保重入安全）。（已完成，当前仍以小规模采样验证为主）
  3. 配置标准 `logging` 模块，记录解析、转换、推送的详细日志与响应状态。（已完成）
  4. 全量数据导入与静态资源导出待推进。

### 阶段四：静态化资源导出与端到端验证
- **目标**：适配弱后端 / 纯静态 JAMstack 架构，导出可供前端直接消费的静态资源。
- **任务**：
  1. 编写导出脚本，将数据库中的数据导出为 `courses.json` 及 `course_{id}_detail.json`。
  2. 验证五层树完整性规则（依据 [ezword-课程结构与导入字段说明.md](ezword-课程结构与导入字段说明.md) §9 进行数据校验）。
