#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - xingrong-courses Ingestion Service
针对星荣零基础英语表达课 (sources/xingrong-courses) 的口语/场景造句课程导入服务。
对齐《docs/ezword-课程结构与导入字段说明.md》五层树契约，通过 Ingest API 执行幂等数据入库。
"""

import os
import json
import logging
from typing import Dict, Any, Optional

from src.config import SOURCES_DIR, INGEST_API_URL, INGEST_API_KEY, MAX_ITEMS_PER_LESSON
from src.services.ingest_client import post_course_tree
from src.transformers.ezword_builder import (
    build_course_pack,
    build_chapter,
    build_lesson,
    build_practice_line
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

def build_xingrong_course_tree(
    course_ext_id: str = "xingrong_speak",
    course_title: str = "星荣零基础口语表达课",
    sample_limit_courses: Optional[int] = None
) -> Dict[str, Any]:
    """读取 sources/xingrong-courses/data/courses/*.json 并转换为标准 5 层树 JSON"""
    courses_dir = os.path.join(SOURCES_DIR, "xingrong-courses", "data", "courses")
    if not os.path.exists(courses_dir):
        raise FileNotFoundError(f"未找到星荣英语课程目录: {courses_dir}")

    json_files = sorted([f for f in os.listdir(courses_dir) if f.endswith('.json')])
    if sample_limit_courses is not None:
        json_files = json_files[:sample_limit_courses]

    chapters = []
    total_lines = 0

    logging.info(f"开始解析星荣表达课，读取前 {len(json_files)} 课数据...")

    for ch_idx, json_file in enumerate(json_files):
        course_no = os.path.splitext(json_file)[0]
        json_path = os.path.join(courses_dir, json_file)

        with open(json_path, 'r', encoding='utf-8') as f:
            statements = json.load(f)

        ch_ext_id = f"{course_ext_id}/ch_{ch_idx + 1}"

        # 先过滤出有效练习句，再按契约上限切分课次（单课 lines ≤ MAX_ITEMS_PER_LESSON）
        valid_lines = [
            (stmt.get("english", "").strip(), stmt.get("chinese", "").strip())
            for stmt in statements
        ]
        valid_lines = [(en, zh) for en, zh in valid_lines if en]

        chunks = [
            valid_lines[i:i + MAX_ITEMS_PER_LESSON]
            for i in range(0, len(valid_lines), MAX_ITEMS_PER_LESSON)
        ] or [[]]

        lessons = []
        for l_idx, chunk in enumerate(chunks):
            ez_lines = [
                build_practice_line(
                    external_id=f"{ch_ext_id}/l_{l_idx + 1}/s_{s_idx + 1}",
                    en=en,
                    zh=zh,
                    sort_order=s_idx
                )
                for s_idx, (en, zh) in enumerate(chunk)
            ]
            total_lines += len(ez_lines)

            lesson_title = f"第 {course_no} 课 精选造句与表达练习"
            if len(chunks) > 1:
                lesson_title += f"（{l_idx + 1}/{len(chunks)}）"

            lessons.append(build_lesson(
                external_id=f"{ch_ext_id}/l_{l_idx + 1}",
                title=lesson_title,
                sort_order=l_idx,
                words=[],
                lines=ez_lines
            ))

        ez_chapter = build_chapter(
            external_id=ch_ext_id,
            name=f"第 {course_no} 课 基础语块与造句",
            intro=f"星荣零基础英语 第 {course_no} 课",
            sort_order=ch_idx,
            lessons=lessons
        )

        chapters.append(ez_chapter)

    course_pack = build_course_pack(
        external_id=course_ext_id,
        title=course_title,
        course_type="speaking",
        intro="适合零基础入门的地道英语口语与场景造句打字表达课",
        level="A1",
        visibility="public",
        chapters=chapters
    )

    logging.info(f"构建星荣口语课程树完成，包含 {len(chapters)} 个章节，共 {total_lines} 条练习句")
    return course_pack

def ingest_xingrong_course(
    api_url: str = INGEST_API_URL,
    api_key: str = INGEST_API_KEY
) -> Dict[str, Any]:
    """一键构建并在线提交星荣口语表达课至 Ingest API"""
    course_tree = build_xingrong_course_tree()

    if not api_key:
        logging.warning("未配置 INGEST_API_KEY，跳过在线提交。")
        return {"success": False, "message": "No API Key"}

    logging.info(f"正在向 Ingest API 提交星荣口语表达课: {api_url} ...")
    payload = post_course_tree(course_tree, api_url=api_url, api_key=api_key)
    logging.info("Ingest API 响应: %s", payload)
    return payload

if __name__ == "__main__":
    # 直接运行本模块只做离线构建，避免误向 Ingest API 发 POST（现在 .env 里通常配有 Key）
    tree = build_xingrong_course_tree()
    print(
        f"[Success] 星荣口语表达课离线构建完成: externalId={tree['externalId']} "
        f"章节={len(tree['chapters'])} "
        f"练习句={sum(len(l['lines']) for c in tree['chapters'] for l in c['lessons'])}"
    )
