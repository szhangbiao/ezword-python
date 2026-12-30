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
- **架构设计**：
  - `src/config.py`：统一环境变量配置（`INGEST_API_URL`, `INGEST_API_KEY`, 批处理大小等）。
  - `src/parsers/`：针对各源数据的独立解析模块（`dict_parser.py`, `ecdict_parser.py` 等）。
  - `src/transformers/`：标准五层树转换层，将源数据转为 `CoursePack` 统一契约。
  - `src/services/`：数据推送服务（`api_service.py` 负责构建规范 JSON 报文并调用 `POST /api/v1/ingest/courses/upsert` 通道）。
  - `main.py`：统一 CLI 控制台命令行入口，支持参数化调度。
- **任务**：
  1. 建立 `src/` 包结构，实现模块分离与单元容错。
  2. 实现整树幂等提交机制：通过 Ingest API Upsert 通道提交（`externalId + source` 确保重入安全）。
  3. 配置标准 `logging` 模块，记录解析、转换、推送的详细日志与响应状态。

### 阶段四：静态化资源导出与端到端验证
- **目标**：适配弱后端 / 纯静态 JAMstack 架构，导出可供前端直接消费的静态资源。
- **任务**：
  1. 编写导出脚本，将数据库中的数据导出为 `courses.json` 及 `course_{id}_detail.json`。
  2. 验证五层树完整性规则（依据 [ezword-课程结构与导入字段说明.md](ezword-课程结构与导入字段说明.md) §9 进行数据校验）。
