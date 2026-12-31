# ezword-python Agent 协作指南

欢迎来到 `ezword-python` 项目！本文件定义了 AI 助手在协助开发本仓库时的核心规范、架构契约与协作流程。

---

## 1. 项目概述与定位

- **项目名称**：`ezword-python`
- **核心定位**：针对 Ezword 英语学习系统（覆盖少儿英语、成人英语、考试备考、教材同步等多场景），负责英语词典、开源词书、教材语料、经典例句及音频资源的**采集、清洗、标准化映射与入库**。
- **技术栈**：
  - **语言与开发环境**：Python 3.x
  - **数据库**：本地 Docker PostgreSQL 数据库 + 本地 SQLite 缓存与全量词典数据库
  - **后端对接**：常规情况下统一使用官方 **Ingest API** 通道（`POST /api/v1/ingest/courses/upsert`）进行数据提交，严禁常规业务中直连 PG 数据库写入（保证契约校验、任务追溯与素材关联机制完整生效）。对齐 `ezword-server` 服务端架构。
  - **音频处理**：有道发音 API + Python `edge-tts`（带前置静音填充）+ `pydub`
  - **依赖与凭证**：依赖清单见 `requirements.txt`（离线生成 JSON 零第三方依赖，仅调用 Ingest API 需要 `requests`）；`INGEST_API_URL` 与 `INGEST_API_KEY` 由 `src/config.py` 按 **进程环境变量 > 项目根目录本地 `.env` 文件 > 默认值** 的优先级读取（`.env` 已加入 `.gitignore`，代码内不设默认 Key），也可用 `main.py --api-key` 临时覆盖；新机器初始化时把 `.env.example` 复制为 `.env` 并填入真实值即可

---

## 2. 目标数据结构契约（5 层树状模型 & SQLite 查词库解耦）

系统采用了**“课程包 5 层树状模型”与“独立查词 SQLite 数据库”彻底解耦**的架构：

1. **课程包 5 层树状模型（面向跟读与背单词学习）**：
```text
course_packs (课程包 / 元信息 / 类型 / 难度分级)
└── course_chapters (章节 / 单元 Unit)
    └── course_lessons (课次 Lesson)
        ├── words (词条：单词 / 短语 / 长句 / 阅读段落)
        └── practice_lines (练习句：英文 / 中译 / 语块拆分 chunks / 重读标记)
```
- 幂等要求：所有节点必须具备全局唯一的 `externalId`，保持简短可识别（如 `nce1`, `nce85_1`, `yl_3a`, `dict_cet43`, `oxf_basic`, `col_basic`）。

**词条 / 练习句扩展字段（2026-12 起，服务端已支持）**：
- `words.sensesJson`：多词性释义 `{pos, meaning, meaningEn}[]`，顶层 `pos`/`meaning` 必须与之同源派生（dict 源多词性词条拼成 `adj. xxx；n. xxx`）。
- `words.extraJson`：dict 长尾字段（phrases/synos/rels/antos/remMethod/picture/usspeech/ukspeech/wordRank/star/exams），结构见《课程结构与导入字段说明》§6.1。
- `practice_lines.startTime` / `endTime`：**单位是秒（Float）**，不是毫秒；LRC 毫秒时间戳需除以 1000。字段名没有 `Ms` 后缀。
- `practice_lines.sourceJson`：例句出处 `{level, year, type, paper}`（真题级别/年份/题型/卷次）。
- ⚠️ **词条 example/exampleZh 已移除（2026-12-31）**：例句统一放 `practice_lines`（全量保留，不做去重），词条与例句的归属靠 externalId 约定 `…/item_N/s_M`。服务端 prisma 列、DTO、proto 字段号 7/8（reserved）均已删除，传这两个字段会被 whitelist 静默剥离。
- ⚠️ 服务端全局 `ValidationPipe({ whitelist: true })` 会**静默剥离** DTO 未声明的字段：新增字段必须先改 `ezword-server` 的 `ingest.dto.ts` 再使用。

2. **独立查词 SQLite 数据库（面向 CloudBase CDN 托管与本地查词）**：
- `db/ecdict_master.db`：770,611 词全量底座。
- `db/ecdict_core.db`：8,669 词精简高频库。

---

## 3. 数据资源清单 (Data Assets)

**原始数据源统一存放在 `sources/` 目录**，主要来源参见 [README.md](../README.md)：

| 目录 | 内容 | 对应模块 |
| --- | --- | --- |
| `sources/dict/` | `kajweb/dict` 词书 ZIP（81 本全量支持，含 CET4/6、考研、同步教材） | `src/parsers/dict_parser.py`、`src/services/dict_ingest_service.py` |
| `sources/ECDICT/` | `ecdict.csv` 大词库（音标、释义、词频、`tag` 考试标签） | `src/parsers/ecdict_parser.py`、`src/services/ecdict_ingest_service.py`、`src/services/dictionary_db_builder.py` |
| `sources/iReader/` | NCE1~4 (美音 `NCE` 与英音 `85/`) 及 译林课本 `3A`~`6B` 的 MP3 + LRC | `src/parsers/ireader_parser.py`、`src/services/ireader_ingest_service.py` |
| `sources/xingrong-courses/` | 星荣口语表达课 `data/courses/*.json` | `src/parsers/xingrong_parser.py`、`src/services/xingrong_ingest_service.py` |

产出目录：
- `data/examples/`：人可读的标准无前缀样例 JSON（`nce1.json`, `nce85_1.json`, `yl_3a.json`, `dict_cet43.json`, `xingrong.json`, `oxf_basic/inter/adv.json`, `col_basic/inter/adv.json`）。
- `db/`：`ecdict_master.db` 与 `ecdict_core.db` 独立 SQLite 文件。

---

## 4. 工程级别代码设计规范

1. **项目结构模块化**：
   - `src/` 包结构：`config.py`、`parsers/`（按源解析）、`transformers/ezword_builder.py`（五层树构建）、`services/`（按源服务及 SQLite 构建）。
   - 统一命令行入口为根目录 `main.py`，支持 `--source dict | nce | xingrong | ecdict | ecdict-db`：
     - `python main.py --source dict --target json --max-words 40`
     - `python main.py --source dict --all-books [--max-books N]`（批量处理目录中的全部 81 本词书，与 `--book-zip` 互斥；单本失败不中断，最后汇总并以退出码反映）
     - `python main.py --source ecdict-db`（先构建 `db/ecdict_master.db` 与 `db/ecdict_core.db`；只写 `db/`，不接受 `--target api` / `--output` / `--max-words`）
     - `python main.py --source ecdict`（查 `db/ecdict_master.db` 生成牛津/柯林斯阶梯课，依赖上一步产物；`--target api` 会逐门提交 6 门课程，`--output` 为输出目录，`--max-words` 为牛津/柯林斯各维度的采样上限）
     - `python main.py --source nce --nce-code 85/NCE1 --target api --upload-assets`（`--upload-assets` 同时上传课次 MP3/LRC 与课程封面：译林/英音 `cover.{png,jpeg,jpg}`、美音 `{目录名}.jpg`）
     - `python main.py --source dict --target api --upload-assets --max-words 40`（先上传词书官方封面为 `image` 素材拿 `coverAssetId`，随课程树提交；`--all-books` 批量提交同样逐本处理。封面下载/上传失败只告警跳过，不阻断课程提交）
   - 课程包 `coverAssetId`：ingest 课程包 DTO 已暴露（指向 `staging_assets`），发布时服务端自动上传云端并回填 `coverFileId`；离线 JSON 不携带该字段。
   - 统一样例生成入口为 `scripts/generate_all_examples.py`。
   - 所有 Ingest 提交统一走 `src/services/ingest_client.py`（按需导入 `requests`、校验 HTTP 状态与业务 `code`）；查词库构建先写 `.building` 临时库、成功后原子替换，失败保留原产物并以非 0 退出码结束。
2. **特殊语料规则**：
   - **开源词书 (dict)**：`externalId` 统一由 `bookLists.txt` 的 `book_id` 派生为 `dict_{book_id 小写去下划线}`（如 `CET4_3` → `dict_cet43`）；该规则在 81 本内唯一，去掉尾部 `_N` 会让 `CET4_1/2/3` 之类撞车，故不可简化。样例生成与 CLI 共用 `dict_ingest_service.build_dict_wordbook_tree` 同一套实现。
   - **译林小学英语 (`3A`~`6B`)**：Unit 分 Cartoon/Story/Word 三部分；**Word 置顶为 Lesson 1**；标题为 `Unit X Title【Word/Cartoon/Story】`；前缀 `yl_`。
   - **新概念英语 (NCE)**：美音标题 `新概念英语第X册美音` (`nceX`)；`85/` 英音标题 `新概念英语第X册英音` (`nce85_X`)。
   - **简短 externalId**：无多余修饰词，保持干净（如 `nce1`, `col_basic`）。
