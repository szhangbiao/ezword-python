#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - Static JSON Export Script
适用于“弱后端/纯静态资源”架构：将 SQLite 数据库中的课程、章节、词句导出为结构化 JSON 文件，
供前端 (Next.js / 微信小程序) 直接通过 CDN 或静态托管加载。
"""

import sqlite3
import json
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "db", "ezword.db")
EXPORT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "export")

def export_sqlite_to_static_json():
    if not os.path.exists(DB_PATH):
        print("[Error] 数据库文件不存在，请先运行数据导入脚本。")
        return

    os.makedirs(EXPORT_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    print("[Info] 开始将 SQLite 数据导出为静态 JSON 资源...")

    try:
        # 1. 导出课程列表及分类/标签（用于商城首页与筛选）
        cursor.execute("""
            SELECT c.id, c.title, c.cover_url, c.description, cc.name as category_name
            FROM courses c
            JOIN course_categories cc ON c.category_id = cc.id
            ORDER BY c.recommend_score DESC
        """)
        courses = []
        for row in cursor.fetchall():
            course_id, title, cover_url, description, category_name = row

            # 获取该课程的标签
            cursor.execute("""
                SELECT t.name FROM tags t
                JOIN course_tags ct ON t.id = ct.tag_id
                WHERE ct.course_id = ?
            """, (course_id,))
            tags = [t[0] for t in cursor.fetchall()]

            courses.append({
                "id": course_id,
                "title": title,
                "cover_url": cover_url,
                "description": description,
                "category": category_name,
                "tags": tags
            })

        courses_json_path = os.path.join(EXPORT_DIR, "courses.json")
        with open(courses_json_path, 'w', encoding='utf-8') as f:
            json.dump(courses, f, ensure_ascii=False, indent=2)
        print(f"[Success] 导出课程列表: {courses_json_path} ({len(courses)} 门课程)")

        # 2. 导出每个课程的详细章节及词句数据（用于学习详情页）
        cursor.execute("SELECT id, title FROM courses")
        all_courses = cursor.fetchall()

        for course_id, course_title in all_courses:
            cursor.execute("SELECT id, title, sort_order FROM chapters WHERE course_id = ? ORDER BY sort_order ASC", (course_id,))
            chapters = []
            for ch_row in cursor.fetchall():
                ch_id, ch_title, ch_sort = ch_row

                # 获取该章节下的单词
                cursor.execute("""
                    SELECT w.word, w.phonetic, w.definition, w.pos, w.audio_uk, w.audio_us
                    FROM words w
                    JOIN chapter_words cw ON w.id = cw.word_id
                    WHERE cw.chapter_id = ?
                    ORDER BY cw.sort_order ASC
                """, (ch_id,))
                words = [{
                    "word": r[0], "phonetic": r[1], "definition": r[2],
                    "pos": r[3], "audio_uk": r[4], "audio_us": r[5]
                } for r in cursor.fetchall()]

                # 获取该章节下的句子
                cursor.execute("""
                    SELECT s.content, s.translation, s.source, s.audio_url
                    FROM sentences s
                    JOIN chapter_sentences cs ON s.id = cs.sentence_id
                    WHERE cs.chapter_id = ?
                    ORDER BY cs.sort_order ASC
                """, (ch_id,))
                sentences = [{
                    "content": r[0], "translation": r[1], "source": r[2], "audio_url": r[3]
                } for r in cursor.fetchall()]

                chapters.append({
                    "chapter_id": ch_id,
                    "title": ch_title,
                    "sort_order": ch_sort,
                    "words": words,
                    "sentences": sentences
                })

            course_detail = {
                "course_id": course_id,
                "title": course_title,
                "chapters": chapters
            }

            detail_json_path = os.path.join(EXPORT_DIR, f"course_{course_id}_detail.json")
            with open(detail_json_path, 'w', encoding='utf-8') as f:
                json.dump(course_detail, f, ensure_ascii=False, indent=2)
            print(f"[Success] 导出课程详情: {detail_json_path}")

        print("[Success] 所有静态 JSON 资源导出完毕！可直接托管至 CDN 或前端项目 public 目录。")

    except Exception as e:
        print(f"[Error] 导出静态 JSON 失败: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    export_sqlite_to_static_json()
