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
    example: str = "",
    example_zh: str = "",
    audio_asset_id: Optional[str] = None,
    sort_order: int = 0,
    kind: str = "word"
) -> Dict[str, Any]:
    """构建单条词条逻辑"""
    item = {
        "externalId": external_id,
        "word": word,
        "kind": kind if " " not in word else "phrase",
        "phonetic": phonetic,
        "pos": pos,
        "meaning": meaning,
        "sortOrder": sort_order
    }
    if example:
        item["example"] = example
    if example_zh:
        item["exampleZh"] = example_zh
    if audio_asset_id:
        item["audioAssetId"] = audio_asset_id
    return item

def build_practice_line(
    external_id: str,
    en: str,
    zh: str = "",
    chunks: Any = None,
    accent_words: Any = None,
    start_time_ms: Optional[int] = None,
    end_time_ms: Optional[int] = None,
    audio_asset_id: Optional[str] = None,
    sort_order: int = 0
) -> Dict[str, Any]:
    """构建单条练习句逻辑"""
    line = {
        "externalId": external_id,
        "en": en,
        "zh": zh,
        "accentWordsJson": accent_words or [],
        "sortOrder": sort_order
    }
    if chunks is not None and len(chunks) > 0:
        line["chunksJson"] = chunks
    if start_time_ms is not None:
        line["startTimeMs"] = start_time_ms
    if end_time_ms is not None:
        line["endTimeMs"] = end_time_ms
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
    chapters: Any = None
) -> Dict[str, Any]:
    """构建整棵五层树课程包逻辑"""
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
    return pack
