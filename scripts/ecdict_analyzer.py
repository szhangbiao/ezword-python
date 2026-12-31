#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - ECDICT Analyzer and Course Builder
将 ecdict.csv 导入 SQLite 数据库，执行 SQL 统计分析，并根据高频/考试标签自动生成定制课程包。
"""

import sqlite3
import csv
import os
import json

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "db", "ezword.db")
ECDICT_CSV = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources", "ECDICT", "ecdict.csv")
EXAMPLES_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "examples")

def init_ecdict_table(cursor):
    """初始化 ecdict 原始数据表"""
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS ecdict_raw (
        word TEXT PRIMARY KEY,
        phonetic TEXT,
        definition TEXT,
        translation TEXT,
        pos TEXT,
        collins TEXT,
        oxford TEXT,
        tag TEXT,
        bnc TEXT,
        frq TEXT,
        exchange TEXT
    )
    """)

def import_ecdict_to_sqlite():
    """将 66MB 的 ecdict.csv 高效导入 SQLite"""
    if not os.path.exists(ECDICT_CSV):
        print(f"[Error] 未找到 ecdict.csv: {ECDICT_CSV}")
        return

    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    init_ecdict_table(cursor)

    # 检查是否已经导入过
    cursor.execute("SELECT COUNT(*) FROM ecdict_raw")
    count = cursor.fetchone()[0]
    if count > 0:
        print(f"[Info] ecdict_raw 表中已有 {count} 条数据，跳过重复导入。")
        conn.close()
        return

    print(f"[Info] 开始将 ecdict.csv 导入 SQLite 数据库...")
    batch_data = []
    total = 0

    with open(ECDICT_CSV, 'r', encoding='utf-8', errors='ignore') as f:
        reader = csv.DictReader(f)
        for row in reader:
            w = (row.get('word') or '').strip().lower()
            if not w:
                continue
            batch_data.append((
                w,
                row.get('phonetic', ''),
                row.get('definition', ''),
                row.get('translation', ''),
                row.get('pos', ''),
                row.get('collins', ''),
                row.get('oxford', ''),
                row.get('tag', ''),
                row.get('bnc', ''),
                row.get('frq', ''),
                row.get('exchange', '')
            ))
            total += 1
            if len(batch_data) >= 2000:
                cursor.executemany("""
                    INSERT OR IGNORE INTO ecdict_raw (word, phonetic, definition, translation, pos, collins, oxford, tag, bnc, frq, exchange)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, batch_data)
                conn.commit()
                batch_data.clear()
                print(f"[Progress] 已导入 {total} 条词条...")

    if batch_data:
        cursor.executemany("""
            INSERT OR IGNORE INTO ecdict_raw (word, phonetic, definition, translation, pos, collins, oxford, tag, bnc, frq, exchange)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, batch_data)
        conn.commit()

    print(f"[Success] ECDICT 导入 SQLite 完成！总计词条数: {total}")
    conn.close()

def run_statistics():
    """执行 SQL 统计分析"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    print("\n================ ECDICT 数据统计报告 ================")

    # 1. 总词条数
    cursor.execute("SELECT COUNT(*) FROM ecdict_raw")
    print(f"总词条数: {cursor.fetchone()[0]:,}")

    # 2. 按柯林斯星级统计
    print("\n--- 柯林斯星级分布 (Collins Stars) ---")
    cursor.execute("SELECT collins, COUNT(*) FROM ecdict_raw GROUP BY collins ORDER BY collins DESC")
    for row in cursor.fetchall():
        print(f"  Collins 星级 [{row[0] or '无'}]: {row[1]:,} 词")

    # 3. 按考试标签统计 (如 cet4, cet6, ielts, toefl, gk)
    print("\n--- 常见考试标签词汇统计 ---")
    tags_to_check = ['cet4', 'cet6', 'gk', 'zk', 'ielts', 'toefl', 'gre', 'oxford3000']
    for t in tags_to_check:
        cursor.execute("SELECT COUNT(*) FROM ecdict_raw WHERE tag LIKE ?", (f"%{t}%",))
        print(f"  包含标签 [{t}]: {cursor.fetchone()[0]:,} 词")

    print("==================================================\n")
    conn.close()

def generate_high_frequency_course():
    """通过 SQL 查询高频词（Collins >= 3 或包含 cet4 标签），自动生成五层树课程包 JSON"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # 查询柯林斯星级 >= 3 或包含 cet4 标签的高频词，取前 60 个作为示例
    cursor.execute("""
        SELECT word, phonetic, translation, pos, collins, tag
        FROM ecdict_raw
        WHERE collins >= '3' OR tag LIKE '%cet4%'
        ORDER BY frq DESC
        LIMIT 60
    """)
    rows = cursor.fetchall()
    conn.close()

    if not rows:
        print("[Warning] 未查询到高频词数据。")
        return

    course_ext_id = "ecdict_hf"
    words_per_lesson = 20
    lessons_per_chapter = 1

    chapters = []
    total_words = len(rows)
    words_per_chapter = words_per_lesson * lessons_per_chapter
    chapter_count = (total_words + words_per_chapter - 1) // words_per_chapter

    for ch_idx in range(chapter_count):
        ch_ext_id = f"{course_ext_id}/ch_{ch_idx + 1}"
        ch_rows = rows[ch_idx * words_per_chapter : (ch_idx + 1) * words_per_chapter]

        lessons = []
        lesson_count = (len(ch_rows) + words_per_lesson - 1) // words_per_lesson

        for l_idx in range(lesson_count):
            l_ext_id = f"{ch_ext_id}/l_{l_idx + 1}"
            l_words_raw = ch_rows[l_idx * words_per_lesson : (l_idx + 1) * words_per_lesson]

            ez_words = []
            for w_idx, r in enumerate(l_words_raw):
                word, phonetic, translation, pos, collins, tag = r
                w_ext_id = f"{l_ext_id}/item_{w_idx + 1}/w"

                # 组合释义
                meaning = f"[Collins {collins}星] {translation}".strip() if collins else translation

                ez_words.append({
                    "externalId": w_ext_id,
                    "word": word,
                    "kind": "word",
                    "phonetic": f"/{phonetic}/" if phonetic else "",
                    "pos": pos,
                    "meaning": meaning,
                    "sortOrder": w_idx
                })

            lessons.append({
                "externalId": l_ext_id,
                "title": f"Lesson {l_idx + 1} 高频核心词",
                "sortOrder": l_idx,
                "words": ez_words,
                "lines": []
            })

        chapters.append({
            "externalId": ch_ext_id,
            "name": f"Unit {ch_idx + 1} 经典高频词汇",
            "intro": f"基于 ECDICT 词频与柯林斯星级自动筛选的高频核心词汇",
            "sortOrder": ch_idx,
            "vipOnly": False,
            "lessons": lessons
        })

    course_pack = {
        "externalId": course_ext_id,
        "title": "ECDICT 英语高频核心词精选课",
        "type": "words",
        "intro": "基于权威 ECDICT 大词典语料库，通过词频与星级智能筛选的高频核心词汇精选课程",
        "level": "B1",
        "visibility": "public",
        "chapters": chapters
    }

    os.makedirs(EXAMPLES_DIR, exist_ok=True)
    output_file = os.path.join(EXAMPLES_DIR, "example_ecdict_high_freq.json")
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(course_pack, f, ensure_ascii=False, indent=2)

    print(f"[Success] 高频词课程包 JSON 生成成功: {output_file}")

if __name__ == "__main__":
    import_ecdict_to_sqlite()
    run_statistics()
    generate_high_frequency_course()
