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
from typing import Dict, Any, List, Optional

from src.config import SOURCES_DIR

# 单元标题行：时间轴中以 "Unit <数字>" 开头的行（如 "Unit 1 Good Habits — Cartoon Time."）
_UNIT_TITLE_RE = re.compile(r"^\s*Unit\s*\d+\b", re.IGNORECASE)
# 单元标题尾部的 part 名后缀，提取单元名时需剥离（如 "— Cartoon Time."、"- Word List"、" Story time"）
_PART_SUFFIX_RE = re.compile(
    r"\s*(?:[—–\-:：]\s*)?(?:Cartoon|Story|Word)\s*(?:Time|Lists?)\s*\.?\s*$",
    re.IGNORECASE,
)
# part 副标题行：如 "Cartoon time: Hi, I'm Bobby"、"Story time: My favorite subject"
_PART_TITLE_RE = re.compile(r"^\s*(?:Cartoon|Story|Word)\s*(?:Time|Lists?)\b", re.IGNORECASE)
# part 副标题只可能出现在音频开头，超出该时长的同名行属于正文（如单词表里的 "word /wɜːd/"）
_PART_TITLE_MAX_MS = 8000


def clean_unit_title(raw: str) -> str:
    """从原始时间轴行中提取单元标题：取英文部分并剥离尾部的 part 名后缀"""
    en = raw.split('|')[0].strip()
    return _PART_SUFFIX_RE.sub("", en).strip()


def has_real_unit_title(title: str) -> bool:
    """判断标题是否含真实单元名，而非仅有 "Unit N"（源数据缺失单元名时的兜底形态）"""
    return bool(re.match(r"^\s*Unit\s*\d+\s*[:：—\-]?\s*\S", title, re.IGNORECASE))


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
    """解析单个 LRC 文件：提取标题元数据及双语时间轴句子列表

    标题行（单元标题、part 副标题）只用于提取元数据，不会进入 lines。
    单元标题优先取自时间轴首行；`[ti:]` 在部分册次（4B/5A/5B/6A）里写的是 part 名
    （如 `Unit 1 Cartoon Time`），因此仅作为时间轴缺失时的兜底。
    """
    if not os.path.exists(lrc_path):
        return {"unit_title": "", "lesson_title": "", "lines": []}

    ti_title = ""
    unit_title = ""
    lesson_title = ""
    lines_raw = []

    with open(lrc_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            line = line.strip()
            # 匹配 [ti:...] 或 [al:...]
            m_meta = re.match(r"\[(ti|al):(.*)\]", line)
            if m_meta:
                if m_meta.group(1) == "ti" and not ti_title:
                    ti_title = m_meta.group(2).strip()
                continue

            m = re.match(r"\[(\d+:\d+\.\d+)\](.*)", line)
            if not m:
                continue

            time_str = m.group(1)
            content_str = m.group(2).strip()
            if not content_str:
                continue

            start_ms = parse_lrc_timestamp_to_ms(time_str)
            en_head = content_str.split('|')[0].strip()

            # 单元标题行：以 "Unit N" 开头，提取标题后不进入练习句
            if _UNIT_TITLE_RE.match(en_head):
                candidate = clean_unit_title(content_str)
                # 已有标题时，仅当新候选含真实单元名才覆盖（避免 "Unit 1" 覆盖 "Unit 1 Cinderella"）
                if candidate and (not unit_title or has_real_unit_title(candidate)):
                    unit_title = candidate
                continue

            # part 副标题行：仅可能出现在音频开头，提取后不进入练习句
            if start_ms < _PART_TITLE_MAX_MS and _PART_TITLE_RE.match(en_head):
                if not lesson_title:
                    lesson_title = content_str
                continue

            parts = content_str.split('|')
            en = parts[0].strip()
            zh = parts[1].strip() if len(parts) > 1 else ""

            if en and not en.startswith("Lesson") and not en.startswith("Listen"):
                lines_raw.append({"start_ms": start_ms, "en": en, "zh": zh})

    # [ti:] 兜底：仅当时间轴未给出单元标题、且 ti 本身含真实单元名时才采用
    if not unit_title and ti_title and _UNIT_TITLE_RE.match(ti_title):
        candidate = clean_unit_title(ti_title)
        if candidate:
            unit_title = candidate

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

def resolve_ireader_cover_path(resource_subpath: str = "NCE1") -> Optional[str]:
    """定位 iReader 资源目录下的课程封面图，返回本地路径；不存在时返回 None

    命名规则：译林（3A~6B）与英音（85/NCE*）为 `cover.{png,jpeg,jpg}`；
    美音（NCE1~4）为 `{资源目录名}.jpg`（如 `NCE1/NCE1.jpg`）。
    """
    res_dir = os.path.join(SOURCES_DIR, "iReader", "resources", resource_subpath)
    for name in ("cover.png", "cover.jpeg", "cover.jpg"):
        path = os.path.join(res_dir, name)
        if os.path.exists(path):
            return path
    base = os.path.basename(resource_subpath.rstrip("/\\"))
    for name in (f"{base}.jpg", f"{base}.jpeg", f"{base}.png"):
        path = os.path.join(res_dir, name)
        if os.path.exists(path):
            return path
    return None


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
            # 单元大标题：遍历所有 part，优先取含真实单元名的那个
            # （部分册次 Cartoon part 的 LRC 首行只有 "Unit 1 Cartoon Time"，真实单元名在 Story part 里）
            chapter_name = u_key
            for p in parts:
                candidate = p["unit_title_from_lrc"]
                if not candidate:
                    continue
                if not chapter_name or chapter_name == u_key or (
                    has_real_unit_title(candidate) and not has_real_unit_title(chapter_name)
                ):
                    chapter_name = candidate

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
