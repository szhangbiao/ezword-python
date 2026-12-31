#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - Five-Tier Tree Builder
按照《ezword-课程结构与导入字段说明.md》契约构建标准 5 层树 JSON 字典对象
"""

import re
from typing import List, Dict, Any, Optional

def text_to_chunks(text: str) -> List[str]:
    """将英文句子切分为带标点的语块数组 chunksJson"""
    if not text:
        return []
    return re.findall(r"\w+(?:'\w+)?|[^\w\s]", text)

def build_word_item(
    external_id: str,
    word: str,
    phonetic: str = "",
    pos: str = "",
    meaning: str = "",
    audio_asset_id: Optional[str] = None,
    sort_order: int = 0,
    kind: str = "word",
    senses: Any = None,
    extra: Any = None,
    content: str = ""
) -> Dict[str, Any]:
    """构建单条词条逻辑

    词条不再携带 example/exampleZh（2026-12-31 起移除）：例句统一放练习句
    practice_lines，由 externalId 的 `item_N/s_M` 后缀隐含归属关系。
    senses: 多词性释义列表 [{pos, meaning, meaningEn}]，对应 JSON key `sensesJson`
    extra:  扩展信息 {phrases/synos/rels/antos/remMethod/picture/usspeech/ukspeech/
            wordRank/star/exams}，对应 JSON key `extraJson`
    content: 扩展正文文本，对应 JSON key `content`
    仅在非空时写入对应 key，避免给无扩展信息的源塞空对象。
    """
    item = {
        "externalId": external_id,
        "word": word,
        "kind": kind if " " not in word else "phrase",
        "phonetic": phonetic,
        "pos": pos,
        "meaning": meaning,
        "sortOrder": sort_order
    }
    if audio_asset_id:
        item["audioAssetId"] = audio_asset_id
    if senses:
        item["sensesJson"] = senses
    if extra:
        cleaned_extra = {k: v for k, v in extra.items() if v not in (None, "", [], {})}
        if cleaned_extra:
            item["extraJson"] = cleaned_extra
    if content:
        item["content"] = content
    return item

def build_practice_line(
    external_id: str,
    en: str,
    zh: str = "",
    chunks: Any = None,
    accent_words: Any = None,
    start_time: Optional[float] = None,
    end_time: Optional[float] = None,
    source: Optional[Dict[str, Any]] = None,
    audio_asset_id: Optional[str] = None,
    sort_order: int = 0
) -> Dict[str, Any]:
    """构建单条练习句逻辑

    start_time / end_time 为该句在课次整段音频中的起止时间，单位为**秒**（服务端
    prisma Float / proto double / 后台 DTO 均为秒），对应 JSON key `startTime`/`endTime`。
    source 为例句出处（真题级别/年份/题型/卷次），对应 JSON key `sourceJson`。
    """
    line = {
        "externalId": external_id,
        "en": en,
        "zh": zh,
        "accentWordsJson": accent_words or [],
        "sortOrder": sort_order
    }
    if chunks is not None and len(chunks) > 0:
        line["chunksJson"] = chunks
    if start_time is not None:
        line["startTime"] = round(float(start_time), 3)
    if end_time is not None:
        line["endTime"] = round(float(end_time), 3)
    if source:
        cleaned_source = {k: v for k, v in source.items() if v}
        if cleaned_source:
            line["sourceJson"] = cleaned_source
    if audio_asset_id:
        line["audioAssetId"] = audio_asset_id
    return line

def build_lesson(
    external_id: str,
    title: str,
    sort_order: int = 0,
    audio_asset_id: Optional[str] = None,
    lrc_asset_id: Optional[str] = None,
    words: Any = None,
    lines: Any = None
) -> Dict[str, Any]:
    """构建单条课次逻辑"""
    lesson = {
        "externalId": external_id,
        "title": title,
        "sortOrder": sort_order,
        "words": words or [],
        "lines": lines or []
    }
    if audio_asset_id:
        lesson["audioAssetId"] = audio_asset_id
    if lrc_asset_id:
        lesson["lrcAssetId"] = lrc_asset_id
    return lesson

def build_chapter(
    external_id: str,
    name: str,
    intro: str = "",
    sort_order: int = 0,
    vip_only: bool = False,
    lessons: Any = None
) -> Dict[str, Any]:
    """构建单条章节逻辑"""
    return {
        "externalId": external_id,
        "name": name,
        "intro": intro,
        "sortOrder": sort_order,
        "vipOnly": vip_only,
        "lessons": lessons or []
    }

def build_course_pack(
    external_id: str,
    title: str,
    course_type: str = "words",
    intro: str = "",
    level: str = "B1",
    category_id: Optional[str] = None,
    tags_json: Any = None,
    visibility: str = "public",
    chapters: Any = None,
    cover_asset_id: Optional[str] = None
) -> Dict[str, Any]:
    """构建整棵五层树课程包逻辑

    cover_asset_id: 封面素材 ID（staging_assets.id），对应 JSON key `coverAssetId`；
    由调用方先通过 ingest 素材上传接口上传图片获得，发布时服务端自动转云并回填 coverFileId。
    """
    pack = {
        "externalId": external_id,
        "title": title,
        "type": course_type,
        "intro": intro,
        "level": level,
        "visibility": visibility,
        "chapters": chapters or []
    }
    if category_id:
        pack["categoryId"] = category_id
    if tags_json:
        pack["tagsJson"] = tags_json
    if cover_asset_id:
        pack["coverAssetId"] = cover_asset_id
    return pack
