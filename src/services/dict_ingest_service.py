#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - dict Wordbook Ingestion Service
针对开源词书与同步教材 (sources/dict) 的导入服务。
对齐《docs/ezword-课程结构与导入字段说明.md》五层树契约，通过 Ingest API 执行幂等数据入库。
"""

import os
import json
import logging
from typing import Dict, Any, List, Optional

from src.config import SOURCES_DIR, INGEST_API_URL, INGEST_API_KEY
from src.parsers.dict_parser import parse_dict_zip_file
from src.transformers.ezword_builder import (
    build_course_pack,
    build_chapter,
    build_lesson,
    build_word_item,
    build_practice_line
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

def build_dict_wordbook_tree(
    book_zip_name: str = "1521164643060_CET4_3.zip",
    course_title: str = "新东方四级核心词汇",
    course_ext_id: str = "dict_cet4_core",
    max_words: int = 40,
    words_per_lesson: int = 20
) -> Dict[str, Any]:
    """将 dict/book/ 下的词书 ZIP 转换为标准 5 层树 JSON 字典"""
    zip_path = os.path.join(SOURCES_DIR, "dict", "book", book_zip_name)
    raw_words = parse_dict_zip_file(zip_path, max_words=max_words)

    chapters = []
    total_words = len(raw_words)
    lessons_per_chapter = 1
    words_per_chapter = words_per_lesson * lessons_per_chapter
    chapter_count = (total_words + words_per_chapter - 1) // words_per_chapter

    logging.info(f"开始解析词书 {book_zip_name}，共抽取 {total_words} 个词条，构建 {chapter_count} 个章节...")

    for ch_idx in range(chapter_count):
        ch_ext_id = f"{course_ext_id}/ch_{ch_idx + 1}"
        ch_words = raw_words[ch_idx * words_per_chapter : (ch_idx + 1) * words_per_chapter]

        lessons = []
        lesson_count = (len(ch_words) + words_per_lesson - 1) // words_per_lesson

        for l_idx in range(lesson_count):
            l_ext_id = f"{ch_ext_id}/l_{l_idx + 1}"
            l_words_raw = ch_words[l_idx * words_per_lesson : (l_idx + 1) * words_per_lesson]

            ez_words = []
            ez_lines = []

            for w_idx, item in enumerate(l_words_raw):
                w_ext_id = f"{l_ext_id}/item_{w_idx + 1}/w"
                ez_words.append(build_word_item(
                    external_id=w_ext_id,
                    word=item["word"],
                    phonetic=item["phonetic"],
                    pos=item["pos"],
                    meaning=item["meaning"],
                    sort_order=w_idx
                ))

                for s_idx, (s_en, s_zh) in enumerate(item["sentences"]):
                    s_ext_id = f"{l_ext_id}/item_{w_idx + 1}/s_{s_idx + 1}"
                    ez_lines.append(build_practice_line(
                        external_id=s_ext_id,
                        en=s_en,
                        zh=s_zh,
                        sort_order=len(ez_lines)
                    ))

            lessons.append(build_lesson(
                external_id=l_ext_id,
                title=f"Lesson {l_idx + 1}",
                sort_order=l_idx,
                words=ez_words,
                lines=ez_lines
            ))

        chapters.append(build_chapter(
            external_id=ch_ext_id,
            name=f"Unit {ch_idx + 1} 核心词汇",
            intro=f"{course_title} 第 {ch_idx + 1} 单元",
            sort_order=ch_idx,
            lessons=lessons
        ))

    course_pack = build_course_pack(
        external_id=course_ext_id,
        title=course_title,
        course_type="words",
        intro=f"{course_title} - 包含高频核心词汇与经典真题双语例句",
        level="B1",
        visibility="public",
        chapters=chapters
    )

    return course_pack

def ingest_dict_wordbook(
    book_zip_name: str = "1521164643060_CET4_3.zip",
    course_title: str = "新东方四级核心词汇",
    course_ext_id: str = "dict_cet4_core",
    api_url: str = INGEST_API_URL,
    api_key: str = INGEST_API_KEY
) -> Dict[str, Any]:
    """一键构建并在线提交词书给 Ingest API"""
    course_tree = build_dict_wordbook_tree(
        book_zip_name=book_zip_name,
        course_title=course_title,
        course_ext_id=course_ext_id
    )

    if not api_key:
        logging.warning("未配置 INGEST_API_KEY，跳过在线提交。")
        return {"success": False, "message": "No API Key"}

    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("缺少依赖 requests，请先执行: pip install -r requirements.txt") from exc

    logging.info(f"正在向 Ingest API 提交词书课程 [{course_title}]: {api_url} ...")
    headers = {
        "Content-Type": "application/json",
        "X-API-Key": api_key
    }

    resp = requests.post(api_url, json=course_tree, headers=headers, timeout=60)
    logging.info(f"Ingest API 响应 Status: {resp.status_code}, Body: {resp.text}")
    return resp.json()

if __name__ == "__main__":
    # 上传测试四级核心词汇包
    ingest_dict_wordbook()
