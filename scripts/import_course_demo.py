#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - Course Mall & Chapter Demo Import Script
演示如何将课程包、多维筛选标签、章节以及词句关联完整导入 SQLite 数据库
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "db", "ezword.db")

def import_demo_course_data():
    if not os.path.exists(DB_PATH):
        print("[Error] 数据库文件不存在，请先运行 import_dictionary.py 初始化数据库。")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    print("[Info] 开始导入课程商城与章节示例数据...")

    try:
        # 1. 插入一级大类
        cursor.execute("INSERT OR IGNORE INTO course_categories (code, name, sort_order) VALUES ('textbook', '教材同步', 1)")
        cursor.execute("INSERT OR IGNORE INTO course_categories (code, name, sort_order) VALUES ('exam', '考试备考', 2)")

        # 2. 插入多维筛选标签
        cursor.executemany("INSERT OR IGNORE INTO tags (group_code, name, code, sort_order) VALUES (?, ?, ?, ?)", [
            ('grade', '一年级', 'grade_1', 1),
            ('publisher', '人教PEP', 'pep', 1),
            ('exam', '四六级', 'cet4_6', 1)
        ])

        # 获取标签 ID
        cursor.execute("SELECT id FROM tags WHERE code = 'grade_1'")
        grade_tag_id = cursor.fetchone()[0]

        cursor.execute("SELECT id FROM tags WHERE code = 'pep'")
        pub_tag_id = cursor.fetchone()[0]

        cursor.execute("SELECT id FROM course_categories WHERE code = 'textbook'")
        cat_id = cursor.fetchone()[0]

        # 3. 创建课程包
        cursor.execute("""
            INSERT INTO courses (title, cover_url, description, category_id, content_type, source, recommend_score)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            '[人教版] 一年级上册英语同步课',
            '/covers/grade1_up.jpg',
            '紧跟人教版教材，同步校内课本单词与情景对话练习。',
            cat_id,
            '教材单词与句型',
            '人教社官方教材',
            100
        ))
        course_id = cursor.lastrowid
        print(f"[Success] 创建课程成功，Course ID: {course_id}")

        # 4. 关联课程标签
        cursor.executemany("INSERT OR IGNORE INTO course_tags (course_id, tag_id) VALUES (?, ?)", [
            (course_id, grade_tag_id),
            (course_id, pub_tag_id)
        ])

        # 5. 创建章节 (Unit 1, Unit 2)
        cursor.execute("INSERT INTO chapters (course_id, title, sort_order) VALUES (?, ?, ?)", (course_id, 'Unit 1 Hello!', 1))
        unit1_id = cursor.lastrowid

        cursor.execute("INSERT INTO chapters (course_id, title, sort_order) VALUES (?, ?, ?)", (course_id, 'Unit 2 Colors', 2))
        unit2_id = cursor.lastrowid
        print(f"[Success] 创建章节成功: Unit 1 (ID: {unit1_id}), Unit 2 (ID: {unit2_id})")

        # 6. 将数据库中已有的单词绑定到 Unit 1
        cursor.execute("SELECT id FROM words LIMIT 3")
        word_rows = cursor.fetchall()
        for idx, row in enumerate(word_rows):
            word_id = row[0]
            cursor.execute("""
                INSERT OR IGNORE INTO chapter_words (chapter_id, word_id, sort_order)
                VALUES (?, ?, ?)
            """, (unit1_id, word_id, idx + 1))
        print(f"[Success] 已将 {len(word_rows)} 个单词绑定到 Unit 1")

        # 7. 将数据库中已有的句子绑定到 Unit 1
        cursor.execute("SELECT id FROM sentences LIMIT 2")
        sentence_rows = cursor.fetchall()
        for idx, row in enumerate(sentence_rows):
            sentence_id = row[0]
            cursor.execute("""
                INSERT OR IGNORE INTO chapter_sentences (chapter_id, sentence_id, sort_order)
                VALUES (?, ?, ?)
            """, (unit1_id, sentence_id, idx + 1))
        print(f"[Success] 已将 {len(sentence_rows)} 个句子绑定到 Unit 1")

        conn.commit()
        print("[Success] 课程商城示例数据导入并关联全部完成！")

    except Exception as e:
        conn.rollback()
        print(f"[Error] 导入课程数据失败: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    import_demo_course_data()
