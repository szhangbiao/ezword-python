#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - Dictionary Database Builder (Core & Master SQLite)
通过 src/parsers/ecdict_parser.py 流式解析 ecdict.csv，独立构建为高性能的 SQLite 数据库文件（ecdict_core.db 和 ecdict_master.db），
用于直接托管至 CloudBase 或供客户端离线查词。
"""

import sqlite3
import os
import logging

from src.config import BASE_DIR
from src.parsers.ecdict_parser import parse_ecdict_csv

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

OUTPUT_DB_DIR = os.path.join(BASE_DIR, "db")

def build_standalone_dictionaries():
    """使用 ecdict_parser 流式解析 ecdict.csv，直接构建 Core 版与 Master 版查词专用 SQLite 数据库"""
    os.makedirs(OUTPUT_DB_DIR, exist_ok=True)

    master_db_path = os.path.join(OUTPUT_DB_DIR, "ecdict_master.db")
    core_db_path = os.path.join(OUTPUT_DB_DIR, "ecdict_core.db")

    if os.path.exists(master_db_path):
        os.remove(master_db_path)
    if os.path.exists(core_db_path):
        os.remove(core_db_path)

    master_conn = sqlite3.connect(master_db_path)
    master_cursor = master_conn.cursor()
    master_cursor.execute("""
    CREATE TABLE IF NOT EXISTS dictionary (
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

    core_conn = sqlite3.connect(core_db_path)
    core_cursor = core_conn.cursor()
    core_cursor.execute("""
    CREATE TABLE IF NOT EXISTS dictionary (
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

    logging.info("开始流式解析 ecdict.csv 并写入 Master 与 Core 数据库...")
    master_batch = []
    core_batch = []
    total_count = 0
    core_count = 0

    try:
        for row in parse_ecdict_csv():
            total_count += 1
            w = row["word"]
            phonetic = row["phonetic"]
            definition = row["definition"]
            translation = row["translation"]
            pos = row["pos"]
            collins = row["collins"]
            oxford = row["oxford"]
            tag = row["tag"]
            bnc = row["bnc"]
            frq = row["frq"]
            exchange = row["exchange"]

            record = (w, phonetic, definition, translation, pos, collins, oxford, tag, bnc, frq, exchange)
            master_batch.append(record)

            # 筛选核心词写入 core 库：Collins >= 2 或 Oxford = 1 或 包含 cet4/cet6/gk
            is_core = (
                (collins and collins.isdigit() and int(collins) >= 2) or
                oxford == "1" or
                "cet4" in tag or
                "cet6" in tag or
                "gk" in tag
            )
            if is_core:
                core_batch.append(record)
                core_count += 1

            if len(master_batch) >= 2000:
                master_cursor.executemany("""
                    INSERT OR IGNORE INTO dictionary (word, phonetic, definition, translation, pos, collins, oxford, tag, bnc, frq, exchange)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, master_batch)
                master_conn.commit()
                master_batch.clear()

            if len(core_batch) >= 2000:
                core_cursor.executemany("""
                    INSERT OR IGNORE INTO dictionary (word, phonetic, definition, translation, pos, collins, oxford, tag, bnc, frq, exchange)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, core_batch)
                core_conn.commit()
                core_batch.clear()

            if total_count % 50000 == 0:
                logging.info(f"已流式处理 {total_count:,} 个词条...")

        if master_batch:
            master_cursor.executemany("""
                INSERT OR IGNORE INTO dictionary (word, phonetic, definition, translation, pos, collins, oxford, tag, bnc, frq, exchange)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, master_batch)
            master_conn.commit()

        if core_batch:
            core_cursor.executemany("""
                INSERT OR IGNORE INTO dictionary (word, phonetic, definition, translation, pos, collins, oxford, tag, bnc, frq, exchange)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, core_batch)
            core_conn.commit()

        logging.info("正在为数据库创建索引...")
        master_cursor.execute("CREATE INDEX IF NOT EXISTS idx_word ON dictionary(word)")
        master_conn.commit()

        core_cursor.execute("CREATE INDEX IF NOT EXISTS idx_word ON dictionary(word)")
        core_conn.commit()

        logging.info(f"[Success] 全量大词典库构建完成: {master_db_path} (共 {total_count:,} 词)")
        logging.info(f"[Success] 精简核心词典库构建完成: {core_db_path} (共 {core_count:,} 词)")
        print("[Success] 独立查词数据库（Master & Core）全部构建完毕，可直接手动上传至 CloudBase！")

    except Exception as e:
        logging.error(f"构建独立词典数据库发生异常: {e}")
    finally:
        master_conn.close()
        core_conn.close()

if __name__ == "__main__":
    build_standalone_dictionaries()
