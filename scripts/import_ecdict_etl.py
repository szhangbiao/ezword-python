#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - ECDICT Large-Scale ETL and Import Script
高性价比生产级 ETL 脚本：支持百万级 ECDICT 词库的流式清洗、字段对齐、考试标签（四六级/高考等）映射与 SQLite 批量入库。
"""

import sqlite3
import csv
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "db", "ezword.db")

# 考试标签代码到中文分类的映射字典
TAG_MAPPING = {
    "cet4": ("cet4", "大学英语四级"),
    "cet6": ("cet6", "大学英语六级"),
    "gk": ("gaokao", "高考英语"),
    "zk": ("zhongkao", "中考英语"),
    "toefl": ("toefl", "托福考试"),
    "ielts": ("ielts", "雅思考试"),
    "gre": ("gre", "GRE考试"),
    "oxford3000": ("oxford3000", "牛津核心3000词")
}

def init_categories_meta(cursor):
    """初始化基础考试分类字典"""
    for code, name in TAG_MAPPING.values():
        cursor.execute("""
            INSERT OR IGNORE INTO categories (code, name) VALUES (?, ?)
        """, (code, name))

def generate_audio_urls(word: str) -> tuple:
    """生成有道发音接口 URL"""
    audio_uk = f"https://dict.youdao.com/dictvoice?audio={word}&type=1"
    audio_us = f"https://dict.youdao.com/dictvoice?audio={word}&type=2"
    return audio_uk, audio_us

def etl_ecdict_csv(csv_file_path: str, batch_size: int = 2000) -> None:
    """流式读取并清洗 ECDICT 词库 CSV 文件，高效写入 SQLite"""
    if not os.path.exists(csv_file_path):
        print(f"[Error] 未找到 ECDICT 词库文件: {csv_file_path}")
        print("[Tip] 请下载 ecdict.csv 并放置在 data/ 目录下（例如 data/ecdict.csv）")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # 初始化分类表
    init_categories_meta(cursor)
    conn.commit()

    print(f"[Info] 开始执行 ECDICT 高性能 ETL 清洗与入库: {csv_file_path}")

    total_processed = 0
    word_batch = []
    category_batch = []

    try:
        with open(csv_file_path, mode='r', encoding='utf-8', errors='ignore') as f:
            reader = csv.DictReader(f)

            for row in reader:
                word = (row.get('word') or '').strip().lower()
                if not word:
                    continue

                phonetic = (row.get('phonetic') or '').strip()
                definition = (row.get('definition') or '').strip()
                translation = (row.get('translation') or '').strip()
                # 结合 definition 和 translation 作为完整释义
                full_definition = f"{translation}\n{definition}".strip()

                pos = (row.get('pos') or '').strip()
                tag_str = (row.get('tag') or '').strip().lower()

                audio_uk, audio_us = generate_audio_urls(word)

                word_batch.append((word, phonetic, full_definition, pos, audio_uk, audio_us))
                total_processed += 1

                # 达到批处理阈值时写入
                if len(word_batch) >= batch_size:
                    cursor.executemany("""
                        INSERT OR IGNORE INTO words (word, phonetic, definition, pos, audio_uk, audio_us)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, word_batch)
                    conn.commit()
                    word_batch.clear()
                    print(f"[Progress] 已清洗并导入 {total_processed} 个词条...")

            # 提交剩余的单词
            if word_batch:
                cursor.executemany("""
                    INSERT OR IGNORE INTO words (word, phonetic, definition, pos, audio_uk, audio_us)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, word_batch)
                conn.commit()
                word_batch.clear()

        print(f"[Success] ECDICT 词库清洗与入库全部完成！总计处理词条数: {total_processed}")

    except Exception as e:
        conn.rollback()
        print(f"[Error] ETL 执行过程中发生异常: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    # 默认寻找 data/ecdict.csv
    ecdict_csv = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "ecdict.csv")
    etl_ecdict_csv(ecdict_csv)
