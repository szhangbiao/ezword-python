# dict 词书数据结构扩展 · 后续改动计划

> 目的：让课程契约能承载 `sources/dict` 词书的丰富字段（多词性、短语、同近、同根、反义、记忆法、真题例句、真题选择题、图片、发音参数、词频星级），并顺手修掉练习句时间戳被服务端 whitelist 剥离的 bug。
>
> 本文档是**交接文档**：换会话 / 换模型后可直接据此继续，无需重读历史对话。
> 制定时间：2026-12-31。状态：**服务端三层已完成；python 侧 P0/P1/P3 已完成**；**2026-12-31 晚追加契约变更：词条 example/exampleZh 全链路移除**（server prisma 列/DTO/service/packer/proto 字段号 7/8 reserved/admin 表单与展示/verify 脚本/python builder 参数与 dict 服务），例句全量进 practice_lines、归属靠 externalId 约定 `item_N/s_M`。客户端 `ezword-client` 的 Word 模型与 WordCard 仍渲染 example（mock 驱动），尚未同步，属待办。

---

## 0. 一句话现状

- **服务端（`D:/booslink/ezword-server`）已改完并通过类型检查 + proto 往返验证**，改动**尚未 git commit**。
- **python 侧（`D:/booslink/ezword-python`）一行未改**，工作区干净。
- 剩下的是「让 python 真正产出这些新字段」+「文档/测试同步」+「端到端验证」。

---

## 1. 已完成部分（不要重做）

### 1.1 数据库（已应用到本地 `ezword-dev` 容器）

迁移：`apps/server/prisma/migrations/20261231083902_add_word_senses_extra_and_line_source/migration.sql`

| 表 | 新列 | 类型 | 可空 |
| --- | --- | --- | --- |
| `words` | `senses_json` | JSONB | ✅ |
| `words` | `extra_json` | JSONB | ✅ |
| `practice_lines` | `source_json` | JSONB | ✅ |

均为可空列，**无需数据迁移**；现有数据完好（校验过：1 课程包 / 19 练习句 / 1 api_key）。

**注意（踩过的坑）**：
- 该库原本没有 `_prisma_migrations` 表（是用 `db push` 建的），prisma 判定 drift 并要求 `reset`（会清空 api_key）。已用 `prisma migrate resolve --applied` 把 `20261230030902_init` 和 `20261230045111_add_dictionary_course_type` 标记为已应用，drift 已消除。**不要再 reset。**
- 改动前已 `pg_dump` 备份到 `/tmp/ezword_before_senses.sql`（1833 行）。
- `prisma generate` 时引擎 dll 被正在运行的 dev server（PID 3156，占 3000 端口）占用报 EPERM；**类型定义已生成成功**（`sensesJson`/`extraJson` 61 处、`sourceJson` 31 处），只有引擎 dll 未替换。**dev server 重启后运行时自动生效**；若运行时报字段不存在，先停 dev server 再 `npx prisma generate`。

### 1.2 ingest DTO（`apps/server/src/modules/ingest/dto/ingest.dto.ts`）

新增类（全部字段 `@IsOptional()`，嵌套用 `@ValidateNested` + `@Type`）：

`IngestWordSenseDto`、`IngestWordPhraseDto`、`IngestWordSynoDto`、`IngestWordRelItemDto`、`IngestWordRelDto`、`IngestWordExamChoiceDto`、`IngestWordExamDto`、`IngestWordExtraDto`、`IngestLineSourceDto`

已注入字段：

| DTO | 新增字段 |
| --- | --- |
| `IngestInlineWordDto` | `sensesJson?: IngestWordSenseDto[]`、<br>`extraJson?: IngestWordExtraDto` |
| `IngestWordItemDto` | 同上（batch 接口用） |
| `IngestInlineLineDto` | `startTime?: number`（**秒**）、`endTime?: number`（**秒**）、`sourceJson?: IngestLineSourceDto` |

> ⚠️ 全局 `ValidationPipe({ whitelist: true })`：**DTO 未声明的键会被静默剥离**。以后 dict 源再加字段，必须同步补 DTO，否则导入后字段丢失。

### 1.3 ingest service（`apps/server/src/modules/ingest/ingest.service.ts`）

`upsertWord` / `batchUpsertWords` / `upsertLine` 的 `update` + `create` 块已透传新字段（JSON 列用 `as unknown as Prisma.InputJsonValue`，空值传 `undefined` 以免覆盖已有数据）。

### 1.4 proto（`packages/proto/proto/course_chapter.proto`）

新增 message：`WordSense`、`WordPhrase`、`WordSyno`、`WordRelItem`、`WordRel`、`WordExamChoice`、`WordExam`、`WordExtra`、`LineSource`。
`WordItem` 加 `repeated WordSense senses = 12` / `WordExtra extra = 13`；
`PracticeLineItem` 加 `LineSource source = 10`。
`packages/proto/src/index.ts` 的 `PROTO_SCHEMA_VERSION` 已升版本。

### 1.5 chapter-packer（`apps/server/src/modules/publisher/chapter-packer.service.ts`）

新增 `asRecord/asArray/asString/asInt` + `mapSenses/mapWordExtra/mapLineSource`，把可空 JSON 列**安全收敛**为 proto 结构（protobufjs `verify()` 类型不匹配会直接抛错中断发布，所以统一「取不到就跳过」）。

### 1.6 已做的验证

- `npx tsc -p apps/server/tsconfig.json --noEmit` ✅
- `npx tsc -p packages/proto/tsconfig.json --noEmit` ✅ + `npm run build --prefix packages/proto` ✅
- proto 往返实测：新结构 595 字节、旧结构 220 字节，`senses`/`extra.phrases`/`extra.exams`/`extra.rels`/`line.source`/`startTime`/`endTime` 全部正确解回 ✅
- 管理后台（`apps/admin`）只读词条字段，新增可空列不破坏它 ✅
- 客户端（`ezword-client`）`localRepo.ts` 仍是 mock、`content.ts` 的 `Word` 只有 8 字段 → **proto 扩展几乎零兼容包袱** ✅

---

## 2. 字段映射总表（python 侧照此实现）

| dict 源字段 | python 内部 | JSON key（发给 ingest） | DB 列 | proto |
| --- | --- | --- | --- | --- |
| `trans[].pos` + `tranCn` | `senses[]` | `words[].sensesJson[].pos` / `.meaning` | `words.senses_json` | `WordSense.pos/meaning` |
| `trans[].tranOther` | `senses[].meaning_en` | `sensesJson[].meaningEn` | 同上 | `WordSense.meaningEn` |
| `phrase.phrases[].pContent/pCn` | `extra.phrases[]` | `words[].extraJson.phrases[].en/.zh` | `words.extra_json` | `WordPhrase` |
| `syno.synos[].pos/tran/words` | `extra.synos[]` | `extraJson.synos[].pos/.tran/.words[]` | 同上 | `WordSyno` |
| `relWord.rels[].pos/words[].word/tran` | `extra.rels[]` | `extraJson.rels[].pos/.words[].{word,tran}` | 同上 | `WordRel` / `WordRelItem` |
| `antos[]`（字符串数组） | `extra.antos[]` | `extraJson.antos[]` | 同上 | `WordExtra.antos` |
| `remMethod.val` | `extra.rem_method` | `extraJson.remMethod` | 同上 | `WordExtra.remMethod` |
| `picture` | `extra.picture` | `extraJson.picture` | 同上 | `WordExtra.picture` |
| `usspeech` / `ukspeech` | `extra.usspeech/ukspeech` | `extraJson.usspeech/.ukspeech` | 同上 | `WordExtra.usspeech/ukspeech` |
| `wordRank` | `extra.word_rank` | `extraJson.wordRank`（int） | 同上 | `WordExtra.wordRank` |
| `star` | `extra.star` | `extraJson.star`（int） | 同上 | `WordExtra.star` |
| `exam[].question/choices/rightIndex/explain/examType` | `extra.exams[]` | `extraJson.exams[]` | 同上 | `WordExam` / `WordExamChoice` |
| `realExamSentence.sentences[].sContent/sCn` | `real_exam_sentences[]` | `lines[]`（+ `sourceJson`） | `practice_lines` | `PracticeLineItem` |
| `realExamSentence` 的 `sourceInfo`（level/year/type/paper） | `source` | `lines[].sourceJson.{level,year,type,paper}` | `practice_lines.source_json` | `LineSource` |
| LRC 时间轴 | `start_ms/end_ms` | `lines[].startTime` / `.endTime`（**秒**） | `practice_lines.start_time/end_time` | `startTime/endTime` |

**源数据覆盖率参考**（81 本、每本抽 30 词、共 2430 条）：`phrase` 67%（均 6.4 条/词）、`syno` 85%、`relWord` 69%（均 3.5 词/词）、`tranOther` 86%、`remMethod` 37%、`realExamSentence` 5%（8 本有）、`exam` 1.3%（9 本有）、`picture` 1.2%、`usspeech/ukspeech` 92%、`wordRank` 100%、`star` 36%；词书 `cover/introduce/tags` 81 本全有。

---

## 3. 剩余改动计划（按顺序执行）

### 阶段 P0-1：修时间戳字段名 + 单位（必做，独立可上线）

**问题**：python 发 `startTimeMs`/`endTimeMs`（毫秒），服务端 DTO 现在要 `startTime`/`endTime`（**秒**）。NCE 与译林的 LRC 时间轴目前**完全进不了库**。

| 文件 | 改动 |
| --- | --- |
| `src/transformers/ezword_builder.py` | `build_practice_line` 参数 `start_time_ms/end_time_ms` → `start_time/end_time`（float 秒）；输出 key `startTimeMs/endTimeMs` → `startTime/endTime` |
| `src/services/ireader_ingest_service.py`（约 107 行） | 传参改为 `start_time=pl["start_time_ms"]/1000`、`end_time=pl["end_time_ms"]/1000`（保留两位小数即可） |
| `src/parsers/ireader_parser.py` | **保持产出 ms 不变**（内部单位不动，只在 service 层换算），避免牵动解析测试 |
| `tests/test_pipeline.py`（73-76、137-138 行） | 断言改为秒：`startTime == 2.71` / `endTime == 5.61`；解析器层仍断言 `start_time_ms == 2500` |

验收：`python -m unittest discover -s tests` 全绿；`python main.py --source nce --target json` 产出的 lines 含 `startTime`/`endTime` 且为秒。

### 阶段 P0-2：修多词性错配 + 释义清洗（必做）

**问题**：`parse_dict_zip_file` 只取 `trans[0].pos`，却把所有 `tranCn` 拼进 `meaning` → 约 13% 词条词性与释义对不上（实测 `explosive` → `pos: "adj"` 却含 n 义「炸药」）；释义还带源数据前导空格与全角逗号（`" 取消， 撤销； 删去"`）。

| 文件 | 改动 |
| --- | --- |
| `src/parsers/dict_parser.py` | ① 保留**全部** `trans` 条目为 `senses` 列表，每条 `{pos, meaning, meaning_en}`；② 新增 `clean_meaning()`：strip、合并连续空白、中英分隔符统一为 `；`；③ `pos`/`meaning` 顶层字段改为由 senses 派生：单词性 → `pos` + `meaning`；多词性 → `pos` 留空或取首个，`meaning` 拼成 `adj. xxx；n. xxx`（**pos 与 meaning 必须同源**，不再错配） |
| `src/services/dict_ingest_service.py` | `build_word_item` 传 `senses=` |

验收：抽查 `explosive` 等多词性词条，`pos` 与 `meaning` 一致；释义无前导空格、无全角/半角混用。

### 阶段 P1-1：`ezword_builder` 支持新字段

`build_word_item` 增加 `senses: Optional[List[dict]] = None`、`extra: Optional[dict] = None`、`content: str = ""`；
`build_practice_line` 增加 `source: Optional[dict] = None`。
**只有非空时才写入 key**（避免给所有源塞空对象，也避免覆盖服务端已有数据）。

### 阶段 P1-2：`dict_parser` 提取全部源字段

在 `parse_dict_zip_file` 的 `inner_c` 上补齐（全部容错：缺字段就用空值，不要抛）：

```
phrase.phrases[]        -> extra.phrases[{en, zh}]
syno.synos[]            -> extra.synos[{pos, tran, words[]}]
relWord.rels[]          -> extra.rels[{pos, words:[{word, tran}]}]
antos[]                 -> extra.antos[]            # 源里是字符串数组，注意可能是 dict，需兼容
remMethod.val           -> extra.remMethod
picture                 -> extra.picture
usspeech / ukspeech     -> extra.usspeech / .ukspeech
wordRank / star         -> extra.wordRank / .star   # int() 转换，失败给 0
exam[]                  -> extra.exams[{question, choices:[{index, choice}], rightIndex, explain, examType}]
sentence.sentences[]    -> sentences[]（不变）
realExamSentence        -> real_exam_sentences[{en, zh, source:{level,year,type,paper}}]
```

要点：
- `wordRank` 在源数据顶层（`data.wordRank`），不在 `inner_c` 里，注意取数位置。
- 返回结构新增 `senses`、`extra`、`real_exam_sentences` 三个键；旧键 `word/phonetic/pos/meaning/sentences` **保持不变**（向后兼容现有测试与调用方）。
- 81 本 × 全量词条共 153,009 条，注意解析性能：只在 `max_words` 截断前做必要解析，**不要**为了统计去全量展开。

### 阶段 P1-3：`dict_ingest_service` 填充新字段

- `build_word_item` 传 `senses`、`extra`；`example`/`exampleZh` 取**首条** `sentences`（让词条不再是「裸词」），其余例句仍进 `practice_lines`。
- `realExamSentence` 也进 `practice_lines`，并带 `source=`。
- externalId 规则**保持不变**（`dict_{book_id小写去下划线}` + `/ch_N/l_N/item_N/w|s_N`），否则服务端会新建课程而不是更新。

### 阶段 P2：词书元数据（可选）

`get_dict_book_catalog()` 目前只取 `id/title/wordNum/offlinedata`，补 `introduce` / `cover` / `tags`：
- 课程包 `intro` 用官方 `introduce`（替换硬编码「包含高频核心词汇与经典真题双语例句」）；
- `level` 按 `tags` 推导（CET4/IELTS/考研…），不再恒定 `B1`；
- 章节名可改用 `wordRank` 区间（替换硬编码 `Unit N 核心词汇`）。
- ⚠️ `cover` 目前 ingest 未暴露 `coverAssetId`，`tags`→`tagsJson` 需先有 `categoryId` 与同名筛选组，否则后台编辑会静默丢弃。**这两项先只保留在 python 产出里，不提交。**

### 阶段 P3：验证与文档

1. python 单测：新增/修改测试覆盖 senses 派生、extra 提取、时间戳单位。
2. 全量冒烟：`--source dict`、`--source dict --all-books`、`--source nce`、`--source xingrong`、`--source ecdict`。
3. 契约校验：11 份 `data/examples/` 仍满足「ID 唯一 / 枚举合法 / 无空章节课次 / 单课 ≤500」。
4. **端到端入库验证**（需 dev server 重启后）：用 `scripts/verify-ingest.mjs` 或手工 POST 一本小词书，确认 `words.senses_json` / `extra_json` / `practice_lines.source_json` / `start_time` 真有值：
   ```bash
   docker exec ezword-dev psql -U ezword -d ezword -c \
     "SELECT word, pos, senses_json, extra_json FROM words ORDER BY created_at DESC LIMIT 3;"
   ```
5. 文档同步（**必做**）：
   - `ezword-python/docs/ezword-课程结构与导入字段说明.md`：补 `sensesJson` / `extraJson` / `sourceJson` / `startTime` / `endTime` 字段说明。
   - `ezword-python/.agents/AGENTS.md`：补新字段与「DTO whitelist 会剥未声明字段」的注意事项。
   - `ezword-python/README.md`：如有 CLI 行为变化需同步。
6. 服务端 `git commit`（当前 6 个文件未提交）。

---

## 4. 风险与硬约束

| 风险 | 说明 / 应对 |
| --- | --- |
| **whitelist 静默剥离** | python 产出但 DTO 未声明的字段会消失且**不报错**。字段名必须与 §2 表格逐字一致（camelCase）。 |
| **时间单位** | 服务端规范是**秒**（prisma Float / proto double / 后台 DTO `@IsNumber()`）。python 内部 ms，只在 service 层 `/1000`。 |
| **幂等 upsert 会 update 已有课程** | P1/P2 改动会改变已入库课程内容，属预期；但**不要改 externalId**，否则变成新建课程。 |
| **旧 `cet4_core`** | 服务端若已有 `cet4_core` 课程，重新生成 `dict_cet43` 会新建而非更新，需另行做别名/迁移映射（历史遗留，未处理）。 |
| **样例会被覆盖** | `data/examples/dict_cet43.json` 内容会变。改前先备份到临时目录。 |
| **500 上限安全** | 实测 20 词/课最多 71 条练习句；短语也做成 `kind=phrase` 词条约 148 条/课，仍远低于 500。若真要加短语词条，需复测。 |
| **不要 reset 数据库** | 会清空 api_key（python `.env` 里的 Key 依赖它）。 |
| **prisma generate EPERM** | dev server 占用引擎 dll；先停 dev server 再 generate。 |
| **契约装不下的字段** | `exam`（已用 `extra.exams` 承载）、`picture`（已进 `extra.picture`）、`wordRank`/`star`（已进 `extra`）、`usspeech/ukspeech`（只存参数，**未做**音频下载 + `assets/upload` 换 `audioAssetId`）。 |

---

## 5. 明确不做

- `text_to_chunks()` 及其 `chunksJson` / `accentWordsJson` 接线 —— 用户已明确搁置。
- 4A 源目录缺 Word Lists —— 用户已明确略过。
- 译林 Word Lists 拆成 `words` 词条 —— 文档未要求。
- 正式 `ecdict-db` 107MB 重建 —— 原子替换逻辑已用临时目录验证，不动正式产物。

---

## 6. 建议执行顺序（省额度版）

1. **P0-1 时间戳**（改动最小、可独立验证、还修了个真 bug）
2. **P0-2 多词性错配 + 释义清洗**
3. **P1-1 builder + P1-2 parser + P1-3 service**（三处一起改，一次跑通）
4. **P3 单测 + 冒烟 + 端到端**
5. **P3 文档同步 + 服务端 commit**
6. P2 元数据（可延后）

每步结束跑一次 `python -m unittest discover -s tests`，避免错误累积到最后。
