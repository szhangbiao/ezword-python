#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - Dictionary Data Import and Processing Script
阶段一：基础词典数据解析与 SQLite 入库脚本
"""

import sqlite3
import csv
import os
from typing import List, Dict, Any

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "db", "ezword.db")

def init_db(db_path: str = DB_PATH) -> None:
    """初始化 SQLite 数据库及基础单词表 (words)"""
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS words (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        word TEXT UNIQUE NOT NULL,
        phonetic TEXT,
        definition TEXT,
        pos TEXT,
        audio_uk TEXT,
        audio_us TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 为后续扩展短语/句子预留表结构
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sentences (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        content TEXT NOT NULL,
        translation TEXT,
        source TEXT,
        audio_url TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS word_sentences (
        word_id INTEGER,
        sentence_id INTEGER,
        FOREIGN KEY(word_id) REFERENCES words(id),
        FOREIGN KEY(sentence_id) REFERENCES sentences(id),
        PRIMARY KEY(word_id, sentence_id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS word_categories (
        word_id INTEGER,
        category_id INTEGER,
        FOREIGN KEY(word_id) REFERENCES words(id),
        FOREIGN KEY(category_id) REFERENCES categories(id),
        PRIMARY KEY(word_id, category_id)
    )
    """)

    # 课程商城与三层教材结构表
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS course_categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        sort_order INTEGER DEFAULT 0
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tags (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_code TEXT NOT NULL,
        name TEXT NOT NULL,
        code TEXT NOT NULL,
        sort_order INTEGER DEFAULT 0
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS courses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        cover_url TEXT,
        description TEXT,
        category_id INTEGER,
        content_type TEXT,
        source TEXT,
        recommend_score INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(category_id) REFERENCES course_categories(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS course_tags (
        course_id INTEGER,
        tag_id INTEGER,
        FOREIGN KEY(course_id) REFERENCES courses(id),
        FOREIGN KEY(tag_id) REFERENCES tags(id),
        PRIMARY KEY(course_id, tag_id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS chapters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        sort_order INTEGER DEFAULT 0,
        FOREIGN KEY(course_id) REFERENCES courses(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS chapter_words (
        chapter_id INTEGER,
        word_id INTEGER,
        sort_order INTEGER DEFAULT 0,
        FOREIGN KEY(chapter_id) REFERENCES chapters(id),
        FOREIGN KEY(word_id) REFERENCES words(id),
        PRIMARY KEY(chapter_id, word_id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS chapter_sentences (
        chapter_id INTEGER,
        sentence_id INTEGER,
        sort_order INTEGER DEFAULT 0,
        FOREIGN KEY(chapter_id) REFERENCES chapters(id),
        FOREIGN KEY(sentence_id) REFERENCES sentences(id),
        PRIMARY KEY(chapter_id, sentence_id)
    )
    """)

    conn.commit()
    conn.close()
    print(f"[Info] 数据库初始化成功: {db_path}")

def generate_audio_urls(word: str) -> tuple:
    """生成有道发音接口 URL (type=1 英音, type=2 美音)"""
    audio_uk = f"https://dict.youdao.com/dictvoice?audio={word}&type=1"
    audio_us = f"https://dict.youdao.com/dictvoice?audio={word}&type=2"
    return audio_uk, audio_us

def import_words_from_csv(csv_file_path: str, db_path: str = DB_PATH) -> None:
    """从 CSV 文件导入单词数据到 SQLite 数据库"""
    if not os.path.exists(csv_file_path):
        print(f"[Error] 找不到指定的词库 CSV 文件: {csv_file_path}")
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    count = 0
    batch_data = []

    print(f"[Info] 开始导入词库文件: {csv_file_path}")

    try:
        with open(csv_file_path, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # 兼容不同词库的字段名（如 ECDICT 或自定义 CSV）
                word = row.get('word') or row.get('Word')
                if not word:
                    continue

                phonetic = row.get('phonetic') or row.get('Phonetic') or ''
                definition = row.get('definition') or row.get('Definition') or ''
                pos = row.get('pos') or row.get('Pos') or ''

                audio_uk, audio_us = generate_audio_urls(word)

                batch_data.append((word, phonetic, definition, pos, audio_uk, audio_us))
                count += 1

                # 每 1000 条批量提交一次
                if len(batch_data) >= 1000:
                    cursor.executemany("""
                    INSERT OR IGNORE INTO words (word, phonetic, definition, pos, audio_uk, audio_us)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """, batch_data)
                    conn.commit()
                    batch_data.clear()
                    print(f"[Progress] 已成功导入 {count} 条词条...")

        # 提交剩余数据
        if batch_data:
            cursor.executemany("""
            INSERT OR IGNORE INTO words (word, phonetic, definition, pos, audio_uk, audio_us)
            VALUES (?, ?, ?, ?, ?, ?)
            """, batch_data)
            conn.commit()

        print(f"[Success] 词库导入完成！共处理词条数: {count}")

    except Exception as e:
        conn.rollback()
        print(f"[Error] 导入过程中发生错误: {e}")
    finally:
        conn.close()

def import_sentences_from_csv(csv_file_path: str, db_path: str = DB_PATH) -> None:
    """从 CSV 文件导入句子/短语数据到 SQLite 数据库"""
    if not os.path.exists(csv_file_path):
        print(f"[Error] 找不到指定的句子 CSV 文件: {csv_file_path}")
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    count = 0
    batch_data = []

    print(f"[Info] 开始导入句子文件: {csv_file_path}")

    try:
        with open(csv_file_path, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                content = row.get('content')
                if not content:
                    continue

                translation = row.get('translation', '')
                source = row.get('source', '')
                audio_url = f"/assets/audio/sentence_{hash(content)}.mp3"

                batch_data.append((content, translation, source, audio_url))
                count += 1

        if batch_data:
            cursor.executemany("""
            INSERT OR IGNORE INTO sentences (content, translation, source, audio_url)
            VALUES (?, ?, ?, ?)
            """, batch_data)
            conn.commit()

        print(f"[Success] 句子导入完成！共处理句子数: {count}")

    except Exception as e:
        conn.rollback()
        print(f"[Error] 导入句子过程中发生错误: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    init_db()

    # 导入示例词库
    sample_csv = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "sample_words.csv")
    if os.path.exists(sample_csv):
        print(f"[Info] 正在导入内置示例词库: {sample_csv}")
        import_words_from_csv(sample_csv)

    # 导入示例句子
    sample_sentences_csv = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "sample_sentences.csv")
    if os.path.exists(sample_sentences_csv):
        print(f"[Info] 正在导入内置示例句子: {sample_sentences_csv}")
        import_sentences_from_csv(sample_sentences_csv)
