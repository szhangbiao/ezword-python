#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - ECDICT Course Ingestion & Generation Service
基于本地 ECDICT 查词库（db/ecdict_master.db，由 `main.py --source ecdict-db` 构建），
统一生成各类专有课程包（如牛津阶梯课、柯林斯阶梯课及后续扩展课程）。
"""

import sqlite3
import os
import json
import logging
from typing import Dict, Any, List, Optional

from src.config import ECDICT_MASTER_DB_PATH, EXAMPLES_DIR
from src.transformers.ezword_builder import (
    build_course_pack,
    build_chapter,
    build_lesson,
    build_word_item
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

def query_words_by_sql(sql: str, params: tuple = ()) -> List[dict]:
    """执行 SQL 查询并返回结构化词条列表"""
    if not os.path.exists(ECDICT_MASTER_DB_PATH):
        raise FileNotFoundError(
            f"未找到 ECDICT 查词库: {ECDICT_MASTER_DB_PATH}；"
            "该库是程序产物，请先执行: python main.py --source ecdict-db"
        )

    conn = sqlite3.connect(ECDICT_MASTER_DB_PATH)
    cursor = conn.cursor()
    cursor.execute(sql, params)
    rows = cursor.fetchall()
    conn.close()

    result = []
    for r in rows:
        word, phonetic, translation, pos, collins, oxford, frq = r
        # 库内少数词条的 phonetic 自带斜杠（如 /ˈɪnvəntri/），直接包斜杠会产出 //…//
        raw_phonetic = (phonetic or "").strip().strip("/").strip()
        result.append({
            "word": word,
            "phonetic": f"/{raw_phonetic}/" if raw_phonetic else "",
            "pos": pos,
            "meaning": translation,
            "collins": collins,
            "oxford": oxford,
            "frq": frq
        })
    return result

def build_subdivided_course(
    course_ext_id: str,
    course_title: str,
    course_intro: str,
    raw_words: List[dict],
    words_per_lesson: int = 20,
    words_per_chapter: int = 100
) -> Dict[str, Any]:
    """将词汇列表科学拆分为 Chapter (单元) -> Lesson (课次) 的五层树结构"""
    chapters = []
    total_words = len(raw_words)
    chapter_count = (total_words + words_per_chapter - 1) // words_per_chapter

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
                meaning = item["meaning"]

                ez_words.append(build_word_item(
                    external_id=w_ext_id,
                    word=item["word"],
                    phonetic=item["phonetic"],
                    pos=item["pos"],
                    meaning=meaning,
                    sort_order=w_idx
                ))

            lessons.append(build_lesson(
                external_id=l_ext_id,
                title=f"Lesson {l_idx + 1}",
                sort_order=l_idx,
                words=ez_words,
                lines=[]
            ))

        chapters.append(build_chapter(
            external_id=ch_ext_id,
            name=f"Unit {ch_idx + 1} 核心词汇精讲",
            intro=f"{course_title} - 第 {ch_idx + 1} 单元",
            sort_order=ch_idx,
            lessons=lessons
        ))

    course_pack = build_course_pack(
        external_id=course_ext_id,
        title=course_title,
        course_type="words",
        intro=course_intro,
        level="B1",
        visibility="public",
        chapters=chapters
    )

    return course_pack

def build_progressive_course_trees(max_words: Optional[int] = None) -> List[Dict[str, Any]]:
    """基于 ECDICT 查词库构建 Oxford 与 Collins 基础、进阶、高阶三级系列课程树

    max_words 为每个维度（牛津 / 柯林斯）的词条采样上限，None 表示全量。
    """
    trees: List[Dict[str, Any]] = []

    limit_clause = ""
    params: tuple = ()
    if max_words is not None:
        limit_clause = " LIMIT ?"
        params = (max_words,)

    # 1. 查询全部牛津核心词 (Oxford 3000)
    oxford_words = query_words_by_sql("""
        SELECT word, phonetic, translation, pos, collins, oxford, frq
        FROM dictionary
        WHERE oxford = '1'
        ORDER BY CAST(frq AS INTEGER) DESC
    """ + limit_clause, params)
    if oxford_words:
        third = len(oxford_words) // 3
        oxford_tiers = [
            ("oxf_basic", "牛津核心 3000 词 - 基础篇", "牛津核心词基础阶梯，适合零基础与入门巩固", oxford_words[:third]),
            ("oxf_inter", "牛津核心 3000 词 - 进阶篇", "牛津核心词进阶阶梯，攻克核心日常词汇", oxford_words[third:third*2]),
            ("oxf_adv", "牛津核心 3000 词 - 高阶篇", "牛津核心词高阶阶梯，完美掌握核心高级词汇", oxford_words[third*2:])
        ]
        for ext_id, title, intro, words in oxford_tiers:
            if words:
                trees.append(build_subdivided_course(ext_id, title, intro, words))

    # 2. 查询全部柯林斯高频词 (Collins >= 3 星)
    # 用 CAST 做数值比较：collins 是 TEXT 列，文本比较在出现两位数星级时会出错
    collins_words = query_words_by_sql("""
        SELECT word, phonetic, translation, pos, collins, oxford, frq
        FROM dictionary
        WHERE CAST(collins AS INTEGER) >= 3
        ORDER BY CAST(collins AS INTEGER) DESC, CAST(frq AS INTEGER) DESC
    """ + limit_clause, params)
    if collins_words:
        third = len(collins_words) // 3
        collins_tiers = [
            ("col_basic", "柯林斯高频词 - 基础篇", "柯林斯 3~5 星高频基础词，覆盖最常用场景", collins_words[:third]),
            ("col_inter", "柯林斯高频词 - 进阶篇", "柯林斯 3~5 星高频进阶词，稳步提升词汇量", collins_words[third:third*2]),
            ("col_adv", "柯林斯高频词 - 高阶篇", "柯林斯 3~5 星高频高阶词，攻克全场景高频表达", collins_words[third*2:])
        ]
        for ext_id, title, intro, words in collins_tiers:
            if words:
                trees.append(build_subdivided_course(ext_id, title, intro, words))

    if not trees:
        raise RuntimeError(
            "未从 ECDICT 查词库查询到任何牛津/柯林斯词条，无法生成课程；"
            f"请确认 {ECDICT_MASTER_DB_PATH} 内容完整（可重新执行: python main.py --source ecdict-db）"
        )

    return trees


def save_progressive_courses(trees: List[Dict[str, Any]], output_dir: str = EXAMPLES_DIR) -> List[str]:
    """将课程树逐个写入 output_dir/{externalId}.json，返回文件路径列表"""
    os.makedirs(output_dir, exist_ok=True)
    generated_files = []
    for tree in trees:
        out_path = os.path.join(output_dir, f"{tree['externalId']}.json")
        with open(out_path, 'w', encoding='utf-8') as f:
            json.dump(tree, f, ensure_ascii=False, indent=2)
        generated_files.append(out_path)
        word_count = sum(len(l["words"]) for c in tree["chapters"] for l in c["lessons"])
        logging.info(f"课程生成成功: {out_path} (共 {word_count} 词)")
    return generated_files


def generate_progressive_courses(
    max_words: Optional[int] = None,
    output_dir: str = EXAMPLES_DIR
) -> List[str]:
    """构建并落盘牛津与柯林斯三级阶梯课程 JSON，返回生成的文件路径列表"""
    trees = build_progressive_course_trees(max_words=max_words)
    return save_progressive_courses(trees, output_dir=output_dir)

if __name__ == "__main__":
    generate_progressive_courses()
