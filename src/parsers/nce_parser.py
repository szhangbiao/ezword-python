#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - NCE (New Concept English) Parser
解析 sources/iReader/resources/NCE1 (MP3 + LRC + book.json) 数据并转换为 5 层树契约 JSON
"""

import os
import re
import json
from typing import Dict, Any, List

from src.config import SOURCES_DIR, EXAMPLES_DIR
from src.transformers.ezword_builder import (
    build_course_pack,
    build_chapter,
    build_lesson,
    build_practice_line
)

def parse_lrc_timestamp_to_ms(time_str: str) -> int:
    """将 [00:18.26] 格式解析为毫秒数 18260"""
    m = re.match(r"(\d+):(\d+)\.(\d+)", time_str)
    if not m:
        return 0
    minutes = int(m.group(1))
    seconds = int(m.group(2))
    hundredths = int(m.group(3))
    # 处理 2 位或 3 位百分毫秒
    ms = hundredths * 10 if hundredths < 100 else hundredths
    return (minutes * 60 + seconds) * 1000 + ms

def parse_lrc_file(lrc_path: str) -> List[Dict[str, Any]]:
    """解析单个 LRC 文件，返回带毫秒起止时间戳的双语句子列表"""
    if not os.path.exists(lrc_path):
        return []

    lines_raw = []
    with open(lrc_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            line = line.strip()
            # 匹配 [00:18.26]Text | 中文
            m = re.match(r"\[(\d+:\d+\.\d+)\](.*)", line)
            if m:
                time_str = m.group(1)
                content_str = m.group(2).strip()
                if not content_str or content_str.startswith("Lesson") or content_str.startswith("Listen"):
                    continue

                # 拆分英中文 (用 | 分隔)
                parts = content_str.split('|')
                en = parts[0].strip()
                zh = parts[1].strip() if len(parts) > 1 else ""

                if en:
                    start_ms = parse_lrc_timestamp_to_ms(time_str)
                    lines_raw.append({
                        "start_ms": start_ms,
                        "en": en,
                        "zh": zh
                    })

    # 计算 endTimeMs (下一句的开始时间作为上一句的结束时间)
    parsed_lines = []
    for i in range(len(lines_raw)):
        curr = lines_raw[i]
        start_ms = curr["start_ms"]
        end_ms = lines_raw[i + 1]["start_ms"] if i + 1 < len(lines_raw) else start_ms + 3000

        parsed_lines.append({
            "en": curr["en"],
            "zh": curr["zh"],
            "start_time_ms": start_ms,
            "end_time_ms": end_ms
        })

    return parsed_lines

def generate_nce1_example_json(sample_limit_units: int = 3) -> str:
    """解析 NCE1 前几个 Unit 并导出样本 JSON"""
    nce1_dir = os.path.join(SOURCES_DIR, "iReader", "resources", "NCE1")
    book_json_path = os.path.join(nce1_dir, "book.json")

    if not os.path.exists(book_json_path):
        raise FileNotFoundError(f"未找到 NCE1 配置文件: {book_json_path}")

    with open(book_json_path, 'r', encoding='utf-8') as f:
        book_meta = json.load(f)

    course_ext_id = "nce_book_1"
    chapters = []

    units = book_meta.get("units", [])[:sample_limit_units]

    for ch_idx, unit in enumerate(units):
        title = unit.get("title", "")
        filename = unit.get("filename", "")
        ch_ext_id = f"{course_ext_id}/ch_{ch_idx + 1}"

        # 剥离编号前缀如 "001&002."，只保留纯英文标题
        clean_title = re.sub(r"^\d+(?:&\d+)?\.\s*", "", title).strip()

        lrc_path = os.path.join(nce1_dir, f"{filename}.lrc")
        mp3_path = os.path.join(nce1_dir, f"{filename}.mp3")

        # 解析 LRC 获取练习句与时间戳
        parsed_lines = parse_lrc_file(lrc_path)

        ez_lines = []
        for l_idx, pl in enumerate(parsed_lines):
            line_ext_id = f"{ch_ext_id}/l_1/s_{l_idx + 1}"
            ez_lines.append(build_practice_line(
                external_id=line_ext_id,
                en=pl["en"],
                zh=pl["zh"],
                start_time_ms=pl["start_time_ms"],
                end_time_ms=pl["end_time_ms"],
                sort_order=l_idx
            ))

        # 课次（仅保留纯英文标题，去除“课文朗读”后缀）
        ez_lesson = build_lesson(
            external_id=f"{ch_ext_id}/l_1",
            title=clean_title,
            sort_order=0,
            audio_asset_id=f"asset_audio_{os.path.basename(mp3_path)}_placeholder",
            words=[],
            lines=ez_lines
        )

        # 章节（去除编号，只保留纯英文标题）
        ez_chapter = build_chapter(
            external_id=ch_ext_id,
            name=clean_title,
            intro=f"新概念英语第一册 {clean_title}",
            sort_order=ch_idx,
            lessons=[ez_lesson]
        )

        chapters.append(ez_chapter)

    course_pack = build_course_pack(
        external_id=course_ext_id,
        title="新概念英语第一册",
        course_type="speaking",
        intro="新概念英语第一册 (First Things First)。经典英音名著教材，全套情景对话与 Lrc 毫秒级时间戳点句朗读跟读",
        level="A1",
        visibility="public",
        chapters=chapters
    )

    os.makedirs(EXAMPLES_DIR, exist_ok=True)
    output_file = os.path.join(EXAMPLES_DIR, "example_nce1.json")
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(course_pack, f, ensure_ascii=False, indent=2)

    return output_file

if __name__ == "__main__":
    out_path = generate_nce1_example_json()
    print(f"[Success] NCE1 示例 JSON 生成成功: {out_path}")
