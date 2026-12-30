#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - xingrong-courses (星荣英语笔记) Parser
直接读取 sources/xingrong-courses/data/courses/*.json 结构化数据，转换为 5 层树契约 JSON
"""

import os
import json
from typing import Dict, Any, List

from src.config import SOURCES_DIR, EXAMPLES_DIR
from src.transformers.ezword_builder import (
    build_course_pack,
    build_chapter,
    build_lesson,
    build_practice_line
)

def generate_xingrong_example_json(sample_limit_courses: int = 2) -> str:
    """直接读取真实的 sources/xingrong-courses/data/courses/*.json 并导出 5 层树样例 JSON"""
    courses_dir = os.path.join(SOURCES_DIR, "xingrong-courses", "data", "courses")
    if not os.path.exists(courses_dir):
        raise FileNotFoundError(f"未找到星荣英语课程目录: {courses_dir}")

    json_files = sorted([f for f in os.listdir(courses_dir) if f.endswith('.json')])[:sample_limit_courses]

    course_ext_id = "course_xingrong_speaking"
    chapters = []

    for ch_idx, json_file in enumerate(json_files):
        course_no = os.path.splitext(json_file)[0]
        json_path = os.path.join(courses_dir, json_file)

        with open(json_path, 'r', encoding='utf-8') as f:
            statements = json.load(f)

        ch_ext_id = f"{course_ext_id}/ch_{ch_idx + 1}"

        # 将每个 JSON 里的语句转为 practice_lines (选取前 15 句作为示意)
        ez_lines = []
        for l_idx, stmt in enumerate(statements[:15]):
            line_ext_id = f"{ch_ext_id}/l_1/s_{l_idx + 1}"
            en = stmt.get("english", "").strip()
            zh = stmt.get("chinese", "").strip()

            if en:
                ez_lines.append(build_practice_line(
                    external_id=line_ext_id,
                    en=en,
                    zh=zh,
                    sort_order=l_idx
                ))

        ez_lesson = build_lesson(
            external_id=f"{ch_ext_id}/l_1",
            title=f"第 {course_no} 课 精选造句与表达练习",
            sort_order=0,
            words=[],
            lines=ez_lines
        )

        ez_chapter = build_chapter(
            external_id=ch_ext_id,
            name=f"第 {course_no} 课 基础语块与造句",
            intro=f"星荣零基础英语 第 {course_no} 课",
            sort_order=ch_idx,
            lessons=[ez_lesson]
        )

        chapters.append(ez_chapter)

    course_pack = build_course_pack(
        external_id=course_ext_id,
        title="星荣零基础口语表达课",
        course_type="speaking",
        intro="适合零基础入门的地道英语口语与场景造句打字表达课",
        level="A1",
        visibility="public",
        chapters=chapters
    )

    os.makedirs(EXAMPLES_DIR, exist_ok=True)
    output_file = os.path.join(EXAMPLES_DIR, "example_xingrong.json")
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(course_pack, f, ensure_ascii=False, indent=2)

    return output_file

if __name__ == "__main__":
    out_path = generate_xingrong_example_json()
    print(f"[Success] 星荣英语真实 JSON 样例生成成功: {out_path}")
