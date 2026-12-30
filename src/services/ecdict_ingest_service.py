#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - ECDICT Ingestion Service
针对 ECDICT 权威大词典 (sources/ECDICT) 的全球词库大纲导入服务。
对齐《docs/ezword-课程结构与导入字段说明.md》五层树契约，通过 Ingest API 执行幂等数据入库。
"""

import os
import csv
import json
import logging
from typing import Dict, Any, List

from src.config import SOURCES_DIR, INGEST_API_URL, INGEST_API_KEY
from src.transformers.ezword_builder import (
    build_course_pack,
    build_chapter,
    build_lesson,
    build_word_item
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

def build_ecdict_course_tree(
    course_ext_id: str = "ecdict_master_vocab",
    course_title: str = "ECDICT 权威词汇大纲",
    max_words: int = 50,
    words_per_lesson: int = 25
) -> Dict[str, Any]:
    """解析 sources/ECDICT/ecdict.csv 并转换为标准 5 层树 JSON"""
    ecdict_dir = os.path.join(SOURCES_DIR, "ECDICT")
    csv_file = None
    if os.path.exists(ecdict_dir):
        for f in os.listdir(ecdict_dir):
            if f.endswith('.csv'):
                csv_file = os.path.join(ecdict_dir, f)
                break

    raw_words = []
    if csv_file and os.path.exists(csv_file):
        logging.info(f"正在从本地 ECDICT 文件加载词条: {csv_file}")
        with open(csv_file, 'r', encoding='utf-8', errors='ignore') as f:
            reader = csv.DictReader(f)
            for row in reader:
                w = (row.get('word') or '').strip().lower()
                if w:
                    raw_words.append({
                        "word": w,
                        "phonetic": (row.get('phonetic') or '').strip(),
                        "pos": (row.get('pos') or '').strip(),
                        "meaning": (row.get('translation') or '').strip()
                    })
                if len(raw_words) >= max_words:
                    break
    else:
        logging.warning("未找到本地 ecdict.csv，使用内置高频词示例。")
        raw_words = [
            {"word": "ability", "phonetic": "ə'bɪləti", "pos": "n.", "meaning": "n. 能力；本领；才能"},
            {"word": "abroad", "phonetic": "ə'brɔːd", "pos": "adv.", "meaning": "adv. 到国外；在国外"},
            {"word": "absence", "phonetic": "'æbsəns", "pos": "n.", "meaning": "n. 不在；缺席；缺乏"}
        ]

    chapters = []
    total_words = len(raw_words)
    lessons_per_chapter = 1
    words_per_chapter = words_per_lesson * lessons_per_chapter
    chapter_count = (total_words + words_per_chapter - 1) // words_per_chapter

    logging.info(f"开始构建 ECDICT 课程树，共加载 {total_words} 个词条，构建 {chapter_count} 个章节...")

    for ch_idx in range(chapter_count):
        ch_ext_id = f"{course_ext_id}/ch_{ch_idx + 1}"
        ch_words = raw_words[ch_idx * words_per_chapter : (ch_idx + 1) * words_per_chapter]

        lessons = []
        lesson_count = (len(ch_words) + words_per_lesson - 1) // words_per_lesson

        for l_idx in range(lesson_count):
            l_ext_id = f"{ch_ext_id}/l_{l_idx + 1}"
            l_words_raw = ch_words[l_idx * words_per_lesson : (l_idx + 1) * words_per_lesson]

            ez_words = []
            for w_idx, item in enumerate(l_words_raw):
                w_ext_id = f"{l_ext_id}/item_{w_idx + 1}/w"
                ez_words.append(build_word_item(
                    external_id=w_ext_id,
                    word=item["word"],
                    phonetic=f"/{item['phonetic']}/" if item["phonetic"] else "",
                    pos=item["pos"],
                    meaning=item["meaning"],
                    sort_order=w_idx
                ))

            lessons.append(build_lesson(
                external_id=l_ext_id,
                title=f"Lesson {l_idx + 1} 基础词汇",
                sort_order=l_idx,
                words=ez_words,
                lines=[]
            ))

        chapters.append(build_chapter(
            external_id=ch_ext_id,
            name=f"Unit {ch_idx + 1} 核心大纲",
            intro=f"{course_title} 第 {ch_idx + 1} 单元",
            sort_order=ch_idx,
            lessons=lessons
        ))

    course_pack = build_course_pack(
        external_id=course_ext_id,
        title=course_title,
        course_type="words",
        intro="收录海量词条与国际音标、详细中释的大容量权威词库大纲",
        level="B2",
        visibility="public",
        chapters=chapters
    )

    return course_pack

def ingest_ecdict_course(
    api_url: str = INGEST_API_URL,
    api_key: str = INGEST_API_KEY
) -> Dict[str, Any]:
    """一键构建并在线提交 ECDICT 词库至 Ingest API"""
    course_tree = build_ecdict_course_tree()

    if not api_key:
        logging.warning("未配置 INGEST_API_KEY，跳过在线提交。")
        return {"success": False, "message": "No API Key"}

    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("缺少依赖 requests，请先执行: pip install -r requirements.txt") from exc

    logging.info(f"正在向 Ingest API 提交 ECDICT 权威词库: {api_url} ...")
    headers = {
        "Content-Type": "application/json",
        "X-API-Key": api_key
    }

    resp = requests.post(api_url, json=course_tree, headers=headers, timeout=60)
    logging.info(f"Ingest API 响应 Status: {resp.status_code}, Body: {resp.text}")
    return resp.json()

if __name__ == "__main__":
    ingest_ecdict_course()
