#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - Query Demo Script
演示如何按前端筛选条件查询课程包，并获取指定章节下的单词与句子
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "db", "ezword.db")

def query_courses_by_filter(category_code: str, tag_codes: list):
    """根据一级分类和多个标签筛选课程"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # 动态构建 SQL 筛选查询
    query = """
        SELECT DISTINCT c.id, c.title, c.description, cc.name as category_name
        FROM courses c
        JOIN course_categories cc ON c.category_id = cc.id
        JOIN course_tags ct ON c.id = ct.course_id
        JOIN tags t ON ct.tag_id = t.id
        WHERE cc.code = ?
    """
    params = [category_code]

    if tag_codes:
        placeholders = ','.join(['?'] * len(tag_codes))
        query += f" AND t.code IN ({placeholders})"
        params.extend(tag_codes)
        query += f" GROUP BY c.id HAVING COUNT(DISTINCT t.code) = {len(tag_codes)}"

    cursor.execute(query, params)
    courses = cursor.fetchall()
    conn.close()
    return courses

def get_chapter_details(chapter_id: int):
    """获取指定章节下的所有单词和句子"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # 查询章节标题与课程
    cursor.execute("""
        SELECT ch.title as chapter_title, co.title as course_title
        FROM chapters ch
        JOIN courses co ON ch.course_id = co.id
        WHERE ch.id = ?
    """, (chapter_id,))
    chapter_info = cursor.fetchone()

    # 查询该章节的单词
    cursor.execute("""
        SELECT w.word, w.phonetic, w.definition, w.audio_uk
        FROM words w
        JOIN chapter_words cw ON w.id = cw.word_id
        WHERE cw.chapter_id = ?
        ORDER BY cw.sort_order ASC
    """, (chapter_id,))
    words = cursor.fetchall()

    # 查询该章节的句子
    cursor.execute("""
        SELECT s.content, s.translation, s.audio_url
        FROM sentences s
        JOIN chapter_sentences cs ON s.id = cs.sentence_id
        WHERE cs.chapter_id = ?
        ORDER BY cs.sort_order ASC
    """, (chapter_id,))
    sentences = cursor.fetchall()

    conn.close()
    return chapter_info, words, sentences

if __name__ == "__main__":
    print("=== 1. 测试商城筛选：查询 '教材同步' 且标签包含 '一年级' 和 '人教PEP' 的课程 ===")
    matched_courses = query_courses_by_filter('textbook', ['grade_1', 'pep'])
    for c in matched_courses:
        print(f"找到课程: ID={c[0]}, 标题={c[1]}, 大类={c[3]}")
        print(f"简介: {c[2]}")

    print("\n=== 2. 测试章节内容获取：获取 Chapter ID = 1 (Unit 1 Hello!) 下的词句 ===")
    chapter_info, words, sentences = get_chapter_details(1)
    if chapter_info:
        print(f"课程: {chapter_info[1]} -> 章节: {chapter_info[0]}")
        print("【单词列表】:")
        for w in words:
            print(f"  - {w[0]} ({w[1]}): {w[2]} [英音: {w[3]}]")
        print("【句子列表】:")
        for s in sentences:
            print(f"  - {s[0]} ({s[1]})")
    else:
        print("未找到该章节")
