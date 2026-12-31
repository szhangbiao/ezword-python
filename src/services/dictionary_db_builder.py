#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - Dictionary Database Builder (Core & Master SQLite)
通过 src/parsers/ecdict_parser.py 流式解析 ecdict.csv，独立构建为高性能的 SQLite 数据库文件（ecdict_core.db 和 ecdict_master.db），
用于直接托管至 CloudBase 或供客户端离线查词。

构建策略：先写入同目录下的临时库，全部成功后再原子替换正式产物。
任何环节失败都会丢弃临时库并抛出异常，既有产物保持不变（避免「先删后建 + 吞异常」把 107MB 的库换成空壳）。
"""

import sqlite3
import os
import logging

from src.config import DB_DIR, ECDICT_CORE_DB_PATH, ECDICT_MASTER_DB_PATH
from src.parsers.ecdict_parser import parse_ecdict_csv, resolve_ecdict_csv

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

CREATE_TABLE_SQL = """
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
"""

INSERT_SQL = """
INSERT OR IGNORE INTO dictionary (word, phonetic, definition, translation, pos, collins, oxford, tag, bnc, frq, exchange)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

BATCH_SIZE = 2000


def _is_core_word(collins: str, oxford: str, tag: str) -> bool:
    """核心词筛选：Collins >= 2 星，或牛津核心词，或命中 cet4/cet6/gk 标签"""
    return (
        (collins and collins.isdigit() and int(collins) >= 2) or
        oxford == "1" or
        "cet4" in tag or
        "cet6" in tag or
        "gk" in tag
    )


def build_standalone_dictionaries():
    """使用 ecdict_parser 流式解析 ecdict.csv，构建 Core 版与 Master 版查词专用 SQLite 数据库

    失败时抛出 RuntimeError，调用方（main.py）据此返回非 0 退出码。
    """
    os.makedirs(DB_DIR, exist_ok=True)

    # 先确认数据源存在，避免动产物之后才发现无源可读
    csv_path = resolve_ecdict_csv()

    master_db_path = ECDICT_MASTER_DB_PATH
    core_db_path = ECDICT_CORE_DB_PATH
    master_tmp = master_db_path + ".building"
    core_tmp = core_db_path + ".building"

    for stale in (master_tmp, core_tmp):
        if os.path.exists(stale):
            os.remove(stale)

    master_conn = sqlite3.connect(master_tmp)
    core_conn = sqlite3.connect(core_tmp)
    try:
        master_cursor = master_conn.cursor()
        core_cursor = core_conn.cursor()
        master_cursor.execute(CREATE_TABLE_SQL)
        core_cursor.execute(CREATE_TABLE_SQL)

        logging.info("开始流式解析 %s 并写入 Master 与 Core 临时数据库...", os.path.basename(csv_path))
        master_batch = []
        core_batch = []
        total_count = 0
        core_count = 0

        for row in parse_ecdict_csv():
            total_count += 1
            record = (
                row["word"], row["phonetic"], row["definition"], row["translation"],
                row["pos"], row["collins"], row["oxford"], row["tag"],
                row["bnc"], row["frq"], row["exchange"],
            )
            master_batch.append(record)

            if _is_core_word(row["collins"], row["oxford"], row["tag"]):
                core_batch.append(record)
                core_count += 1

            if len(master_batch) >= BATCH_SIZE:
                master_cursor.executemany(INSERT_SQL, master_batch)
                master_conn.commit()
                master_batch.clear()

            if len(core_batch) >= BATCH_SIZE:
                core_cursor.executemany(INSERT_SQL, core_batch)
                core_conn.commit()
                core_batch.clear()

            if total_count % 50000 == 0:
                logging.info(f"已流式处理 {total_count:,} 个词条...")

        if master_batch:
            master_cursor.executemany(INSERT_SQL, master_batch)
            master_conn.commit()

        if core_batch:
            core_cursor.executemany(INSERT_SQL, core_batch)
            core_conn.commit()

        if total_count == 0:
            raise RuntimeError(f"解析 {csv_path} 未得到任何词条，已放弃替换现有查词库")

        logging.info("正在为数据库创建索引...")
        master_cursor.execute("CREATE INDEX IF NOT EXISTS idx_word ON dictionary(word)")
        master_conn.commit()
        core_cursor.execute("CREATE INDEX IF NOT EXISTS idx_word ON dictionary(word)")
        core_conn.commit()
    except Exception as exc:
        master_conn.close()
        core_conn.close()
        for stale in (master_tmp, core_tmp):
            if os.path.exists(stale):
                os.remove(stale)
        logging.error("构建独立词典数据库失败，已保留原有产物: %s", exc)
        raise RuntimeError(f"构建独立词典数据库失败: {exc}") from exc
    else:
        master_conn.close()
        core_conn.close()

    # 全部成功后再原子替换正式产物
    os.replace(master_tmp, master_db_path)
    os.replace(core_tmp, core_db_path)

    logging.info(f"[Success] 全量大词典库构建完成: {master_db_path} (共 {total_count:,} 词)")
    logging.info(f"[Success] 精简核心词典库构建完成: {core_db_path} (共 {core_count:,} 词)")
    print("[Success] 独立查词数据库（Master & Core）全部构建完毕，可直接手动上传至 CloudBase！")


if __name__ == "__main__":
    build_standalone_dictionaries()
