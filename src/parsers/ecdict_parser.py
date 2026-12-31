#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - ECDICT Parser
针对 ECDICT 权威大词典 (sources/ECDICT/ecdict.csv) 的流式解析与清洗模块。
"""

import os
import csv
from typing import Dict, Any, Generator, Optional

from src.config import SOURCES_DIR

# 显式指定全量词典文件名。sources/ECDICT 下同时存在 ecdict.csv（全量）与 ecdict.mini.csv（样例），
# 早期实现用 os.listdir 取「第一个 .csv」，选中哪个取决于文件系统顺序——一旦选中 mini 版，
# ecdict_master.db 会静默缩水，牛津/柯林斯 6 门课程随之缺词。
ECDICT_DIR = os.path.join(SOURCES_DIR, "ECDICT")
ECDICT_CSV_NAME = "ecdict.csv"


def resolve_ecdict_csv(csv_name: str = ECDICT_CSV_NAME) -> str:
    """返回 ECDICT CSV 的绝对路径；文件不存在时抛出 FileNotFoundError 并列出可用 CSV"""
    csv_file = os.path.join(ECDICT_DIR, csv_name)
    if not os.path.isfile(csv_file):
        available = []
        if os.path.isdir(ECDICT_DIR):
            available = sorted(f for f in os.listdir(ECDICT_DIR) if f.endswith(".csv"))
        hint = f"；目录下现有 CSV: {available}" if available else f"；目录不存在或无 CSV: {ECDICT_DIR}"
        raise FileNotFoundError(f"未找到 ECDICT CSV 文件: {csv_file}{hint}")
    return csv_file


def parse_ecdict_csv(
    max_rows: Optional[int] = None,
    csv_name: str = ECDICT_CSV_NAME
) -> Generator[Dict[str, Any], None, None]:
    """流式解析 ECDICT CSV 词典文件，逐行返回清洗后的词条字典"""
    csv_file = resolve_ecdict_csv(csv_name)

    count = 0
    with open(csv_file, 'r', encoding='utf-8', errors='ignore') as f:
        reader = csv.DictReader(f)
        for row in reader:
            word = (row.get('word') or '').strip().lower()
            if not word:
                continue

            phonetic = (row.get('phonetic') or '').strip()
            translation = (row.get('translation') or '').strip()
            definition = (row.get('definition') or '').strip()
            pos = (row.get('pos') or '').strip()
            collins = (row.get('collins') or '').strip()
            oxford = (row.get('oxford') or '').strip()
            tag = (row.get('tag') or '').strip()
            bnc = (row.get('bnc') or '').strip()
            frq = (row.get('frq') or '').strip()
            exchange = (row.get('exchange') or '').strip()

            yield {
                "word": word,
                "phonetic": phonetic,
                "translation": translation,
                "definition": definition,
                "pos": pos,
                "collins": collins,
                "oxford": oxford,
                "tag": tag,
                "bnc": bnc,
                "frq": frq,
                "exchange": exchange
            }

            count += 1
            if max_rows is not None and count >= max_rows:
                break
