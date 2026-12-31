#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - iReader Resources Parser
针对 iReader 旗下资源（新概念 NCE1~4、英音新概念 '85/'、译林课本 '3A'~'6A' 等）的纯净解析模块。
支持译林课本的多部分 Unit 结构（Cartoon Time, Story Time, Word Lists）以及从 LRC 头部提取单元与课次标题。
"""

import os
import re
import json
from typing import Dict, Any, List

from src.config import SOURCES_DIR

def parse_lrc_timestamp_to_ms(time_str: str) -> int:
    """将 [00:18.26] 格式解析为毫秒数 18260"""
    m = re.match(r"(\d+):(\d+)\.(\d+)", time_str)
    if not m:
        return 0
    minutes = int(m.group(1))
    seconds = int(m.group(2))
    hundredths = int(m.group(3))
    ms = hundredths * 10 if hundredths < 100 else hundredths
    return (minutes * 60 + seconds) * 1000 + ms

def parse_lrc_file(lrc_path: str) -> Dict[str, Any]:
    """解析单个 LRC 文件：提取标题元数据及双语时间轴句子列表"""
    if not os.path.exists(lrc_path):
        return {"unit_title": "", "lesson_title": "", "lines": []}

    unit_title = ""
    lesson_title = ""
    lines_raw = []

    with open(lrc_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            line = line.strip()
            # 匹配 [ti:...] 或 [al:...]
            m_meta = re.match(r"\[(ti|al):(.*)\]", line)
            if m_meta:
                key = m_meta.group(1)
                val = m_meta.group(2).strip()
                if key == "ti" and not unit_title:
                    unit_title = val
                continue

            m = re.match(r"\[(\d+:\d+\.\d+)\](.*)", line)
            if m:
                time_str = m.group(1)
                content_str = m.group(2).strip()
                if not content_str:
                    continue

                # 检查是否为标题行（通常在 00:00.00 或 00:02.46 附近）
                start_ms = parse_lrc_timestamp_to_ms(time_str)
                if start_ms < 5000:
                    if "Unit" in content_str and not unit_title:
                        unit_title = content_str
                        continue
                    elif ("time" in content_str.lower() or "lists" in content_str.lower() or "story" in content_str.lower() or "cartoon" in content_str.lower()) and not lesson_title:
                        lesson_title = content_str
                        continue

                parts = content_str.split('|')
                en = parts[0].strip()
                zh = parts[1].strip() if len(parts) > 1 else ""

                if en and not en.startswith("Lesson") and not en.startswith("Listen"):
                    lines_raw.append({"start_ms": start_ms, "en": en, "zh": zh})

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

    return {
        "unit_title": unit_title,
        "lesson_title": lesson_title,
        "lines": parsed_lines
    }

def parse_ireader_book(resource_subpath: str = "NCE1") -> List[Dict[str, Any]]:
    """解析指定 iReader 资源目录下的 book.json 及所有关联的 .lrc 与 .mp3 文件"""
    res_dir = os.path.join(SOURCES_DIR, "iReader", "resources", resource_subpath)
    book_json_path = os.path.join(res_dir, "book.json")

    if not os.path.exists(book_json_path):
        raise FileNotFoundError(f"未找到资源配置文件: {book_json_path}")

    with open(book_json_path, 'r', encoding='utf-8') as f:
        book_meta = json.load(f)

    units_meta = book_meta.get("units", [])
    is_yilin = any("3A" in resource_subpath or "4A" in resource_subpath or "Cartoon Time" in u.get("title", "") for u in units_meta)

    if is_yilin:
        # 译林课本结构：按 Unit 分组（每个 Unit 包含 Cartoon Time, Story Time, Word Lists 三部分）
        unit_groups = {}
        for unit in units_meta:
            title_raw = unit.get("title", "")
            filename = unit.get("filename", "")
            # 提取 Unit 编号，如 "Unit 1 Cartoon Time" -> "Unit 1"
            m_unit = re.match(r"(Unit\s+\d+)", title_raw, re.IGNORECASE)
            unit_key = m_unit.group(1) if m_unit else "Unit 1"

            if unit_key not in unit_groups:
                unit_groups[unit_key] = []

            lrc_path = os.path.join(res_dir, f"{filename}.lrc")
            mp3_path = os.path.join(res_dir, f"{filename}.mp3")
            lrc_data = parse_lrc_file(lrc_path)

            unit_groups[unit_key].append({
                "part_title": title_raw,
                "filename": filename,
                "mp3_path": mp3_path if os.path.exists(mp3_path) else "",
                "lrc_path": lrc_path if os.path.exists(lrc_path) else "",
                "unit_title_from_lrc": lrc_data["unit_title"],
                "lesson_title_from_lrc": lrc_data["lesson_title"],
                "lines": lrc_data["lines"]
            })

        structured_chapters = []
        for u_key, parts in sorted(unit_groups.items()):
            # 尝试从第一部分获取单元大标题
            chapter_name = u_key
            for p in parts:
                if p["unit_title_from_lrc"]:
                    chapter_name = p["unit_title_from_lrc"].split('|')[0].strip()
                    break

            # 单词 (Word) 排在最前面，其次是 Cartoon 与 Story
            def part_sort_key(p):
                pt = p["part_title"].lower()
                if "word" in pt:
                    return 0
                if "cartoon" in pt:
                    return 1
                if "story" in pt:
                    return 2
                return 3

            sorted_parts = sorted(parts, key=part_sort_key)

            lessons = []
            for part in sorted_parts:
                pt_lower = part["part_title"].lower()
                if "word" in pt_lower:
                    lesson_title = f"{chapter_name}【Word】"
                elif "cartoon" in pt_lower:
                    lesson_title = f"{chapter_name}【Cartoon】"
                elif "story" in pt_lower:
                    lesson_title = f"{chapter_name}【Story】"
                else:
                    lesson_title = f"{chapter_name}【Other】"

                lessons.append({
                    "lesson_title": lesson_title,
                    "mp3_path": part["mp3_path"],
                    "lrc_path": part["lrc_path"],
                    "lines": part["lines"]
                })

            structured_chapters.append({
                "chapter_name": chapter_name,
                "lessons": lessons
            })

        return structured_chapters
    else:
        # 标准 NCE 结构：1 Unit = 1 Chapter = 1 Lesson
        chapters = []
        for unit in units_meta:
            title_raw = unit.get("title", "")
            filename = unit.get("filename", "")
            clean_title = re.sub(r"^\d+(?:&\d+)?\.\s*", "", title_raw).strip()

            lrc_path = os.path.join(res_dir, f"{filename}.lrc")
            mp3_path = os.path.join(res_dir, f"{filename}.mp3")
            lrc_data = parse_lrc_file(lrc_path)

            chapters.append({
                "chapter_name": clean_title,
                "lessons": [{
                    "lesson_title": clean_title,
                    "mp3_path": mp3_path if os.path.exists(mp3_path) else "",
                    "lrc_path": lrc_path if os.path.exists(lrc_path) else "",
                    "lines": lrc_data["lines"]
                }]
            })
        return chapters
