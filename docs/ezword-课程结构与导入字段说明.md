# 课程结构与导入字段说明

> **用途**：写脚本（或让 Agent）批量导入课程时的字段契约与结构参考。
> **权威来源**：`apps/server/prisma/schema.prisma`（表结构）、`apps/server/src/modules/ingest/dto/ingest.dto.ts`（导入 DTO）、`apps/server/src/modules/ingest/ingest.service.ts`（入库行为）、`packages/proto/proto/course_chapter.proto`（客户端产物契约）。
> **与《ezword-server-数据库设计说明.md》的分工**：那本是全库 24 张表的字段清单；本文只聚焦课程导入链路，给出可直接照着拼请求体的口径。
> **推荐通道**：外部脚本一律走 `POST /api/v1/ingest/*`，不要直写数据库（见 §9）。

---

## 1. 课程数据是一棵五层树

```
course_packs（课程包 / 元信息 / 状态 / 发布版本）
└── course_chapters（章节，.bin 打包粒度）
    └── course_lessons（课次）
        ├── words（词条与学习内容：单词 / 短语 / 长句 / 阅读段落）
        └── practice_lines（练习句与语块拆分）
```

旁路关联（不属于树，但导入时会用到）：

| 表 | 作用 | 与树的关系 |
| --- | --- | --- |
| `course_categories` | 一级分类与专属筛选标签组 | `course_packs.category_id` 指向它；`tags_json` 的键来自它的 `filter_groups_json` |
| `course_pack_categories` | 课程包-分类多对多 | 后台维护，ingest 不写 |
| `staging_assets` | 音频/图片/视频暂存索引 | 词条的 `audio_asset_id`、课程包的 `cover_asset_id` 指向它 |
| `word_bank_releases` | 发布历史快照 | 发布时生成，导入不写 |
| `api_keys` / `ingest_jobs` | 外部凭证与批次记录 | 每次成功导入自动写一条 `ingest_jobs` |

**一句话**：一次 `courses/upsert` 调用即可把整棵树灌成可编辑草稿，无需先建课程再逐批补词条。

---

## 2. 导入通道与鉴权

| 接口 | 用途 | 需要的 Scope |
| --- | --- | --- |
| `POST /api/v1/ingest/courses/upsert` | 整树幂等导入（推荐） | `courses:write` |
| `POST /api/v1/ingest/words/batch` | 向已有课次批量补词条，单批 ≤500 | `words:write` |
| `POST /api/v1/ingest/assets/upload` | 上传音频/图片/视频，返回 `id` 供 `audioAssetId` 引用 | `assets:write` |

- 请求头：`X-API-Key: <明文>`，也支持 `Authorization: ApiKey <明文>`。
- 凭证不在 `.env` 里，而是数据库 `api_keys` 表的 `key_hash`（SHA256 明文）；`source` 字段决定幂等命名空间。
- 响应统一信封 `{ code, message, data }`，业务码与 HTTP 状态码并存：

| `code` | HTTP | 含义 |
| --- | --- | --- |
| `0` | 200 | 成功 |
| `4000` | 400 | DTO 校验失败 / 业务参数错误 |
| `4001` | 401 | 缺凭证、凭证无效/禁用/过期 |
| `4003` | 403 | 缺 Scope |
| `4004` | 404 | 资源不存在 |
| `4290` | 429 | 限流 |
| `5000` | 500 | 内部错误 |
- 端口由 `.env` 的 `SERVER_PORT` 决定（默认 3000）；`SWAGGER_ENABLED=true` 时可在 `/api/docs` 查接口。
- ⚠️ **全局 `ValidationPipe({ whitelist: true })`**：请求体里 DTO 未声明的键会被**静默剥离且不报错**。给 ingest 加新字段时必须同步补 DTO，否则数据悄悄丢失。
- **现成参考实现**：`scripts/verify-ingest.mjs`（`pnpm verify:ingest`）是一条完整的端到端链路 —— 素材上传 → 整树导入 → 幂等重入 → 异常断言 → 补词条 → 后台编辑 → 两次发布与 `.bin` 反序列化校验 → 自清理。写脚本前读它比读本文更快定位调用顺序；`docs/ezword-server-开发计划.md` 3.2 节有接口速览。

---

## 3. 幂等模型（最容易踩错的地方）

**五张树表全部有 `UNIQUE(source, external_id)`**：`course_packs`、`course_chapters`、`course_lessons`、`words`、`practice_lines`。

- `source` 由服务端从 `api_keys.source` 取（当前开发 Key 为 `external_api`），**不接受请求体传入**。
- `externalId` 由脚本提供，是外部系统的主键。同一 `source + externalId` 重复调用会 **update 而非 insert**，返回的 `action` 为 `created` / `updated`。
- 所有层级的 `externalId` 在**同一张表内全局唯一**，不只是同一父节点下唯一。建议用带层级前缀的稳定 ID，例如 `cet4_core_500/ch1/l1/w1`，避免不同课程间撞车。
- **只 upsert，不删除**：外部源已下线的子节点不会被删（防止误删后台人工补充内容）。需要删节点要走后台接口。
- 词条若已归属另一课次，只有在新旧课次属于**同一课程包**时才允许移动；跨课程包移动会报 `400`「禁止跨课程包移动」。

---

## 4. 字段速查表

标记说明：**必** = 必填；`—` = 可选；「生成」= 服务端维护，脚本不要传。

### 4.1 课程包（`IngestCourseDto` → `course_packs`）

| DTO 字段 | 数据库列 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- | --- |
| `externalId` | `external_id` | String | **必** | — | 幂等键的一部分，`MinLength(1)` |
| `title` | `title` | String | **必** | — | 课程包标题，`MinLength(1)` |
| `type` | `type` | 枚举 | — | `general` | 见 §5 |
| `intro` | `intro` | String | — | null | 简介 |
| `coverFileId` | `cover_file_id` | String | — | null | 云端封面 fileID；**导入阶段通常不传**，本地素材走 `coverAssetId`（ingest 已支持，见 §4.1 生成列说明） |
| `level` | `level` | String | — | null | CEFR 难度（A1~C2 等），自由文本 |
| `categoryId` | `category_id` | String | — | null | **必须已存在于 `course_categories`**，否则 400 |
| `tagsJson` | `tags_json` | Object | — | null | 见 §6 的口径差异警告 |
| `visibility` | `visibility` | 枚举 | — | `public` | 见 §5 |
| `chapters` | → `course_chapters` | Array | — | `[]` | 章节数组，嵌套 DTO |
| `id` | `id` | String | 生成 | `cuid(2)` | 主键 |
| — | `status` | 枚举 | 生成 | `draft` | 导入后固定草稿，不自动发布 |
| — | `version` | Int | 生成 | `0` | 发布时递增 |
| — | `source` | String | 生成 | Key 的 source | 幂等命名空间 |
| — | `cover_asset_id` | String | 生成 | null | **已暴露**：ingest 课程包 DTO 支持 `coverAssetId`（指向 `staging_assets`，先经 `/api/v1/ingest/assets/upload?kind=image` 上传图片获得）；发布时服务端自动上传云端并回填 `cover_file_id` |
| — | `assigned_phones_json` | Json | 生成 | null | `assigned` 定向名单，ingest 未暴露 |
| — | `owner_uid` / `owner_name` / `owner_avatar` | String | 生成 | null | 作者归属，ingest 未暴露 |
| — | `created_at` / `updated_at` / `deleted_at` | DateTime | 生成 | — | 时间戳 |

### 4.2 章节（`IngestChapterDto` → `course_chapters`）

| DTO 字段 | 数据库列 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- | --- |
| `externalId` | `external_id` | String | **必** | — | 幂等键 |
| `name` | `name` | String | **必** | — | 章节名；发布完整性校验要求非空 |
| `intro` | `intro` | String | — | null | 章节简介 |
| `sortOrder` | `sort_order` | Int ≥0 | — | `0` | 排序，升序打包 |
| `vipOnly` | `vip_only` | Boolean | — | `false` | VIP 章节；manifest 会对其脱敏、不下发下载地址 |
| `lessons` | → `course_lessons` | Array | — | `[]` | 课次数组 |
| — | `published_file_id` / `published_size` / `published_hash` | — | 生成 | null | 发布时写入 `.bin` 产物信息 |

### 4.3 课次（`IngestLessonDto` → `course_lessons`）

| DTO 字段 | 数据库列 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- | --- |
| `externalId` | `external_id` | String | **必** | — | 幂等键 |
| `title` | `title` | String | **必** | — | 课次标题 |
| `audioAssetId` | `audio_asset_id` | String | — | null | 课次整段音频（如 NCE 课文朗读），指向 `staging_assets.id`（见 §8） |
| `audioFileId` | `audio_file_id` | String | — | `""` | 发布后云端 fileID |
| `sortOrder` | `sort_order` | Int ≥0 | — | `0` | 排序，升序打包 |
| `words` | → `words` | Array ≤500 | — | `[]` | 词条数组 |
| `lines` | → `practice_lines` | Array ≤500 | — | `[]` | 练习句数组 |

### 4.4 词条（`IngestInlineWordDto` / `IngestWordItemDto` → `words`）

| DTO 字段 | 数据库列 | proto 字段 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `externalId` | `external_id` | — | String | **必** | — | 幂等键；`words/batch` 里同样必填 |
| `lessonExternalId` | — | — | String | **必**（仅 batch） | — | 指向课次的 `externalId`，整树导入时由父级隐含 |
| `word` | `word` | `word` | String | **必** | — | 词条正文；校验要求非空 |
| `kind` | `kind` | `kind` | 枚举 | — | `word` | 见 §5 |
| `phonetic` | `phonetic` | `phonetic` | String | — | `""` | 音标 |
| `pos` | `pos` | `pos` | String | — | `""` | 词性 |
| `meaning` | `meaning` | `meaning` | String | — | `""` | 释义 |
| `content` | `content` | `content` | String | — | `""` | 扩展正文（长句/阅读段落用） |
| `sensesJson` | `senses_json` | `senses` | `{pos, meaning, meaningEn}[]` | — | null | 多词性释义列表；`pos`/`meaning`/`meaningEn` 均可空。顶层 `pos`/`meaning` 与之同源派生 |
| `extraJson` | `extra_json` | `extra` | `IngestWordExtraDto` | — | null | 词条扩展信息，结构见 §6.1 |
| `audioAssetId` | `audio_asset_id` | — | String | — | null | 指向 `staging_assets.id`，见 §8 |
| `audioFileId` | `audio_file_id` | `audioFileId` | String | — | `""` | 发布后云端 fileID；导入阶段一般不传 |
| `sortOrder` | `sort_order` | `sortOrder` | Int ≥0 | — | `0` | 升序打包 |

⚠️ **契约变更（2026-12-31）**：词条的 `example` / `exampleZh` 字段已移除（prisma 列 `example` / `example_zh`、DTO、proto `WordItem` 字段号 7/8 均已删除并 reserved）。例句统一放练习句 `practice_lines`；词条卡片如需例句，按 externalId 约定 `…/item_N/s_M` 反查归属。

打包时 `audioFileId` 取值优先级：词条自身的 `audio_file_id` → 由 `audio_asset_id` 查 `staging_assets.cloud_file_id` → `""`。

### 4.5 练习句（`IngestInlineLineDto` → `practice_lines`）

| DTO 字段 | 数据库列 | proto 字段 | 类型 | 必填 | 默认 |
| --- | --- | --- | --- | --- | --- |
| `externalId` | `external_id` | — | String | **必** | — |
| `en` | `en` | `en` | String | **必** | — |
| `zh` | `zh` | `zh` | String | — | `""` |
| `chunksJson` | `chunks_json` | `chunks` | `string[]` | — | `[]` |
| `accentWordsJson` | `accent_words_json` | `accentWords` | `number[]` | — | `[]` |
| `startTime` | `start_time` | `startTime` | Float（**秒**） | — | null | 练习句在课次整段音频中的开始时间。**注意单位是秒**，LRC 毫秒时间戳需自行换算 |
| `endTime` | `end_time` | `endTime` | Float（**秒**） | — | null | 练习句在课次整段音频中的结束时间（秒） |
| `sourceJson` | `source_json` | `source` | `{level, year, type, paper}` | — | null | 例句出处（真题级别/年份/题型/卷次），均可空 |
| `audioAssetId` | `audio_asset_id` | — | String | — | null |
| `audioFileId` | `audio_file_id` | `audioFileId` | String | — | `""` |
| `sortOrder` | `sort_order` | `sortOrder` | Int ≥0 | — | `0` |

`chunksJson` 是语块拆分序列，`accentWordsJson` 是需重读的语块下标数组（对应客户端 typed chunk 数据）。

---

## 5. 枚举值（传错会被 `IsEnum` 拒绝）

| 枚举 | 允许值 | 用在 |
| --- | --- | --- |
| `CoursePackType` | `words` / `reading` / `speaking` / `listening` / `phonics` / `dictionary` / `general` | `type` |
| `CourseVisibility` | `public` / `private` / `vipOnly` / `assigned` | `visibility` |
| `LessonItemKind` | `word` / `phrase` / `sentence` / `passage` | 词条 `kind` |
| `CourseStatus` | `draft` / `prepublish` / `publish` / `failed` / `offline` | **服务端状态机，导入不可传** |
| `StagingAssetKind` | `audio` / `image` / `video` | 素材上传 `?kind=` |

---

## 6. JSON 字段的结构与一个已知口径差异

| 字段 | 实际结构 | 示例 |
| --- | --- | --- |
| `tagsJson` | `Record<string, string>`（组名 → 单个选项） | `{"难度": "中级", "场景": "职场"}` |
| `chunksJson` | `string[]` | `["I", "like", "apple", "."]` |
| `accentWordsJson` | `number[]` | `[2]` |
| `assignedPhonesJson` | `string[]` | `["13800000000"]` |
| `course_categories.filter_groups_json` | `{name, options: string[]}[]` | `[{"name":"难度","options":["初级","中级"]}]` |

⚠️ **口径差异**：`IngestCourseDto.tagsJson` 的类型声明写成了 `Record<string, string[]>`，但后台 `CoursePackService.validateCategoryAndTags()` 按 `Record<string, string>` 校验（组名 → 选项字符串，且选项必须存在于该分类的筛选标签组）。ingest 服务**不做标签校验，直接原样入库**，所以传 `string[]` 能通过导入，但之后在后台编辑课程时该标签会被静默丢弃。**脚本请按 `Record<string, string>` 传**，并保证 `categoryId` 对应的分类已有同名筛选组与选项。

`visibility=assigned` 时发布完整性校验要求 `assignedPhonesJson` 非空；但 ingest 未暴露该字段，所以导入的定向课程需由后台补齐名单后才能发布。

### 6.1 `extraJson`（词条扩展信息，2026-12 新增）

对应 dict 词书源数据的长尾字段，全部可空、按需提供，发布时打包进 proto `WordExtra`：

| 键 | 类型 | 对应 dict 源 | 说明 |
| --- | --- | --- | --- |
| `phrases` | `{en, zh}[]` | `phrase.phrases[].pContent/pCn` | 短语 |
| `synos` | `{pos, tran, words: string[]}[]` | `syno.synos[].{pos, tran, hwds[].w}` | 同近义词（源键名是 `hwds[].w`） |
| `rels` | `{pos, words: {word, tran}[]}[]` | `relWord.rels[].{pos, words[].hwd}` | 同根词（源键名是 `hwd`） |
| `antos` | `string[]` | `antos.anto[].hwd` | 反义词 |
| `remMethod` | `string` | `remMethod.val` | 词根记忆法 |
| `picture` | `string` | `picture` | 词条配图 URL（客户端展示需自行处理） |
| `usspeech` / `ukspeech` | `string` | 同名 | 美音/英音发音参数（如 `cancel&type=2`；调用发音需额外对接，ingest 只存参数） |
| `wordRank` | `int` | 词条顶层 `wordRank` | 词频序号（源里不在 `content.word.content` 里） |
| `star` | `int` | `star` | 星级 |
| `exams` | `{question, choices: {index, choice}[], rightIndex, explain, examType}[]` | `exam[].{question, answer.{rightIndex, explain}, examType, choices[].choiceIndex}` | 真题选择题（源答案嵌在 `answer` 里、选项键是 `choiceIndex`） |

`sensesJson` 对应 dict 源 `trans[].{pos, tranCn, tranOther}`（`tranOther` 即英文释义 `meaningEn`）。

---

## 7. 可直接复用的完整示例

```bash
export INGEST_API_KEY='<你的明文 Key>'

curl -s -X POST http://localhost:3000/api/v1/ingest/courses/upsert \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $INGEST_API_KEY" \
  -d @course.json
```

`course.json`：

```json
{
  "externalId": "cet4_core_500",
  "title": "四级核心词 500",
  "type": "words",
  "intro": "外部系统导入示例课程",
  "level": "B1",
  "visibility": "public",
  "chapters": [
    {
      "externalId": "cet4_core_500/ch1",
      "name": "Unit 1 基础词汇",
      "intro": "高频名词",
      "sortOrder": 0,
      "vipOnly": false,
      "lessons": [
        {
          "externalId": "cet4_core_500/ch1/l1",
          "title": "Lesson 1 Food",
          "audioAssetId": "clx_asset_audio_123",
          "sortOrder": 0,
          "words": [
            {
              "externalId": "cet4_core_500/ch1/l1/w1",
              "word": "apple",
              "kind": "word",
              "phonetic": "/ˈæpl/",
              "pos": "n.",
              "meaning": "苹果",
              "sortOrder": 0
            },
            {
              "externalId": "cet4_core_500/ch1/l1/w2",
              "word": "a piece of cake",
              "kind": "phrase",
              "meaning": "小菜一碟",
              "sortOrder": 1
            }
          ],
          "lines": [
            {
              "externalId": "cet4_core_500/ch1/l1/s1",
              "en": "I like apple.",
              "zh": "我喜欢苹果。",
              "chunksJson": ["I", "like", "apple", "."],
              "accentWordsJson": [2],
              "startTime": 2.71,
              "endTime": 5.61,
              "sourceJson": {"level": "CET4", "year": "2017.12", "type": "阅读理解", "paper": "第一套"},
              "sortOrder": 0
            }
          ]
        }
      ]
    }
  ]
}
```

成功响应：

```json
{"code":0,"message":"success","data":{"success":true,"coursePackId":"<cuid2>","action":"created","chapters":1,"lessons":1,"words":2,"lines":1,"elapsedMs":54}}
```

`coursePackId` 是后续发布/校验要用的后台主键。重复调用同一 `externalId` 会返回 `"action":"updated"` 且各层级计数归零（未传 `chapters` 时不改动子节点）。

补词条的独立调用：

```bash
curl -s -X POST http://localhost:3000/api/v1/ingest/words/batch \
  -H "Content-Type: application/json" -H "X-API-Key: $INGEST_API_KEY" \
  -d '{"words":[{"externalId":"cet4_core_500/ch1/l1/w3","lessonExternalId":"cet4_core_500/ch1/l1","word":"banana","meaning":"香蕉","sortOrder":2}]}'
```

`words/batch` 是**逐条容错**的：单条失败不影响整批，返回 `failedCount` 与 `errors[]`（常见错误：`未找到关联的课次 externalId`）。

---

## 8. 音频 / 图片怎么挂进去

导入接口**不接受文件本身**，只接受素材 ID：

1. `POST /api/v1/ingest/assets/upload?kind=audio`，`multipart/form-data`，字段名 `file`，上限 50 MB → 返回 `data.id`（例如 `"clx_asset_audio_123"`）。
2. 把该 `id` 填到对应的挂载点：
   - **课次级音频与 LRC**：课次的 `lessons[i].audioAssetId` 与 `lessons[i].lrcAssetId`
   - **单词/短语发音**：词条的 `words[i].audioAssetId`
   - **单句发音**：练习句的 `lines[i].audioAssetId`
   - **课程包封面**：课程包顶层 `coverAssetId`（ingest 已暴露，图片用 `?kind=image` 上传；发布时服务端自动上传云端并回填课程包 `cover_file_id`）
3. 对于课次长音频，练习句中可通过 `startTime` / `endTime`（秒，浮点数）记录 LRC 歌词字幕时间戳，实现单句精听与歌词同步跟读。
4. 发布时 `publishAssets()` 自动将本地暂存素材转存云端（CloudBase）并回写 `staging_assets.cloud_file_id`，`ChapterPackerService` 再将其序列化写入 `.bin` 的 `audioFileId` 与 `lrcFileId` 中。
5. **现成数据源的封面来源**：dict 词书为目录元数据 `cover` URL（81 本全有，`--upload-assets` 自动下载上传）；iReader 资源目录自带封面文件——译林（3A~6B）与英音（`85/NCE*`）为 `cover.{png,jpeg,jpg}`，美音（`NCE1~4`）为 `{目录名}.jpg`（如 `NCE1/NCE1.jpg`），`--upload-assets` 随音频一起上传。

---

### 8.1 课次（Lesson）双轨挂载：整课音频 (MP3) 与 LRC 字幕文件的完整两步法操作指南

在听力、精读或新概念英语课程中，每个课次（Lesson）往往需要独立挂载**一个朗读音频文件 (`.mp3` / `.m4a`)** 和 **一个 LRC 时间轴字幕文件 (`.lrc`)**。由于二进制文件不适合塞在 JSON 或 Header 中，必须采用标准的**两步法**入库：

#### 第一步：分别上传音频和 LRC 文件
调用素材上传接口，分别上传 MP3 与 LRC 文件，拿到两个独立的本地资产 ID（`staging_assets.id`）：

1. **上传音频文件**：
   ```bash
   curl -s -X POST http://localhost:3000/api/v1/ingest/assets/upload?kind=audio \
     -H "X-API-Key: $INGEST_API_KEY" \
     -F "file=@lesson01.mp3"
   ```
   *响应返回*：`{"code":0, "data": {"id": "asset_audio_001", ...}}`

2. **上传 LRC 字幕文件**：
   ```bash
   curl -s -X POST http://localhost:3000/api/v1/ingest/assets/upload?kind=audio \
     -H "X-API-Key: $INGEST_API_KEY" \
     -F "file=@lesson01.lrc"
   ```
   *响应返回*：`{"code":0, "data": {"id": "asset_lrc_001", ...}}`

#### 第二步：在 `courses/upsert` 中带入 `audioAssetId` 与 `lrcAssetId`
将第一步拿到的两个 ID 分别填入课次的 `audioAssetId` 与 `lrcAssetId` 字段中：

```json
{
  "externalId": "nce_book2",
  "title": "新概念英语第二册",
  "chapters": [
    {
      "externalId": "nce_book2/ch1",
      "name": "Lesson 1 A private conversation",
      "lessons": [
        {
          "externalId": "nce_book2/ch1/l1",
          "title": "Lesson 1 Text & Audio",
          "audioAssetId": "asset_audio_001",
          "lrcAssetId": "asset_lrc_001",
          "lines": [
            {
              "externalId": "nce_book2/ch1/l1/s1",
              "en": "Last week I went to the theatre.",
              "zh": "上星期我去看戏了。",
              "startTime": 4.12,
              "endTime": 7.85
            }
          ]
        }
      ]
    }
  ]
}
```

* **发布转存机制**：当课程在后台通过审核并点击“发布上线”时，系统发布流水线（`StoragePublisher`）会自动将这两个本地资产转存至 CloudBase 云存储，并回写 `audioFileId` 与 `lrcFileId` 写入离线 `.bin` 产物中供客户端双轨同步播放。

---

## 9. 导入后：校验与发布（不由 ingest 完成）

导入只产出 `status=draft`。要让课程真正上线，需另走后台接口：

```
GET  /api/v1/admin/review-publish/validate/:id        完整性校验，返回 issues[]
POST /api/v1/admin/review-publish/:id/transition      {"action":"prepublish"|"publish"|"offline"}
GET  /api/v1/admin/review-publish/history             发布历史
```

完整性校验的硬性规则（`PublishValidatorService`）：

- `title` 非空；至少 1 个章节；每个章节至少 1 个课次；每个课次至少 1 个词条或练习句。
- 章节 `name`、课次 `title`、词条 `word`、练习句 `en` 均非空。
- 被引用的素材记录存在、状态非 `cleaned`、磁盘文件存在。
- `visibility=assigned` 时必须有定向名单。

校验不通过时执行 `publish`/`prepublish` 会把 `status` 置为 `failed` 并抛出 issues，需修数据后重试。

---

## 10. 常见错误速查

| 现象 | 原因 / 处理 |
| --- | --- |
| `code:4001 缺少外部入库凭证` | 未带 `X-API-Key` |
| `code:4001 无效的 API Key 或凭证已被禁用` | `api_keys.key_hash` 无匹配 / `is_active=false` / 已过 `expires_at` |
| `code:4003`（HTTP 403）缺少 Scope | Key 的 `scopes_json` 不含对应 scope，也不含 `*` |
| `code:4000 categoryId [xxx] 不存在` | 分类未创建；ingest 只查存在性 |
| `code:4000 词条已归属其他课程包，禁止跨课程包移动` | `externalId` 在 `words` 表已被另一课程包占用；换 ID |
| `code:4000` + DTO 校验信息 | 枚举值错误、`sortOrder` 非非负整数、数组超 500、缺 `MinLength(1)` 必填项（实测 `type must be one of the following values: ...`） |
| `words/batch` 返回 `failedCount>0` | `lessonExternalId` 不存在或 source 不一致 |
| 发布时提示「至少需要一个章节 / 课次必须包含至少一个词条或练习句」 | 整树只传了空壳，见 §9 |

---

## 11. 若坚持直写数据库

不推荐，但如需排查或做数据迁移，务必遵守：

- 五张树表主键均为 `cuid(2)` 字符串；`course_pack_categories` 是复合主键；`api_keys` / `ingest_jobs` 是自增 Int。
- 底层列名是复数蛇形（`external_id`、`sort_order`…），Prisma 用 `@map` 映射。
- 每张树表都要写 `source` 与 `external_id`，且 `UNIQUE(source, external_id)`；`source` 必须与调用方 Key 的 source 一致，否则后续 API 导入会另建一份数据。
- 删除链是 Cascade：`course_packs → course_chapters → course_lessons → words / practice_lines`，以及 `course_pack_categories`。删课程包会连带清空整棵树。
- `updated_at` 由 Prisma `@updatedAt` 在应用层维护，**数据库没有默认值**：用裸 SQL INSERT 必须显式写 `updated_at = NOW()`，否则报 not-null 约束错误。
- 不要手工写 `status` / `version` / `published_*` / `cloud_file_id`，这些由发布流水线维护；手工改会破坏 manifest 与产物一致性。
- `jsonb` 字段（`tags_json`、`chunks_json`、`accent_words_json`、`assigned_phones_json`）写入时保持本文 §6 的结构。

---

## 12. 关于长音频 (MP3) 与 LRC 字幕时间戳（针对新概念 NCE 等语料，已实现）

1. **章节 / 课次层音频**：`course_lessons` 已有 `audio_asset_id` / `audio_file_id` 与 `lrc_asset_id` / `lrc_file_id`，整课 MP3 与 LRC 字幕走双轨挂载（见 §8.1）。
2. **练习句时间戳**：`practice_lines.start_time` / `end_time` 已落地，**单位为秒（Float）**，如 `18.26` 与 `21.44`；DTO 字段为 `startTime` / `endTime`，proto 字段同名 double。脚本从 LRC（毫秒）换算时需除以 1000。

---

## 13. 基于 `CoursePackType` 的 CloudBase 云开发与 CDN 差异化发布策略

在课程发布流水线（如 `PublishValidatorService` / `ChapterPackerService`）将课程数据打包并同步至腾讯云 CloudBase（静态托管与对象存储）时，可根据 `course_packs.type`（`CoursePackType`）执行**差异化对待与打包策略**：

1. **`words`（词汇闪卡类，如 CET4/6 词书）**：
   - **特点**：结构化文本为主，包体极小（几十 KB），音频主要依赖在线直链或轻量级单词发音。
   - **CloudBase 策略**：全量打包为轻量级 JSON / `.bin`，推荐缓存在客户端本地（IndexedDB / 本地 SQLite），实现零延迟秒开。
2. **`speaking` / `listening`（听力与口语跟读类，如新概念 NCE）**：
   - **特点**：包含章节级的大体积 MP3 音频文件和高精度 LRC 时间轴字幕。
   - **CloudBase 策略**：
     - 将音频与 LRC 字幕推送到 CloudBase CDN 边缘节点，并配置长效缓存（Long-term Caching）。
     - 客户端采用**按需懒加载（Lazy Loading）**或分章节下载策略，避免首屏包体过大。
3. **`reading`（文章精读与分级阅读类）**：
   - **特点**：长文段落（`content` 字段）丰富，图文混排。
   - **CloudBase 策略**：优化文本段落与配图的 CDN 分发，支持断点续读。
4. **`dictionary`（全局底层大词典类，如 ECDICT 权威大词典）**：
   - **特点**：几十万词条的庞大底座数据库，作为全局查词引擎。
   - **CloudBase 策略**：独立打包为离线搜索词典文件或分片索引 JSON，供客户端本地检索。

---

## 14. 特殊语料清洗与标识命名规范

在实际数据抽取与转换流水线中，针对特殊语料库遵循以下清洗与命名规范：

1. **`externalId` 简短可识别原则**：
   - 全项目所有课程包的 `externalId` 在保持唯一性与标识性的同时，尽量简短。例如：
     - 新概念美音：`nce1`, `nce2`…
     - 新概念英音：`nce85_1`, `nce85_2`…
     - 译林小学英语：`yl_3a`, `yl_4b`…
     - 四级词书：`dict_cet43`（词书统一为 `dict_{book_id 小写去下划线}`，81 本内唯一）
     - 牛津/柯林斯阶梯课：`oxf_basic`, `col_basic`…
2. **译林版小学英语 (`3A`~`6B`) 结构化清洗**：
   - 包含 Cartoon Time、Story Time、Word Lists 三部分。
   - **单词表（Word Lists）强制排在 Lesson 1**。
   - 课次标题从 LRC 头部大标题解析并格式化为 `Unit X Title【Word】`、`Unit X Title【Cartoon】`、`Unit X Title【Story】`。
3. **新概念英语 (NCE) 口音规范**：
   - 默认 NCE1~4 为美音，标题格式为 `新概念英语第一册美音`（不加括号）。
   - `85/` 目录下的 NCE1~4 为英音，标题格式为 `新概念英语第一册英音`（`externalId: nce85_1`）。
4. **底层大词典 (ECDICT) 独立数据库解耦**：
   - 不作为 5 层树课程上架，而是由 `dictionary_db_builder` 离线构建为 `ecdict_master.db`（77万词）与 `ecdict_core.db`（8,669 词）供 CloudBase CDN 托管与客户端离线检索。
