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

def parse_ecdict_csv(max_rows: Optional[int] = None) -> Generator[Dict[str, Any], None, None]:
    """流式解析 ECDICT CSV 词典文件，逐行返回清洗后的词条字典"""
    ecdict_dir = os.path.join(SOURCES_DIR, "ECDICT")
    csv_file = None
    if os.path.exists(ecdict_dir):
        for f in os.listdir(ecdict_dir):
            if f.endswith('.csv'):
                csv_file = os.path.join(ecdict_dir, f)
                break

    if not csv_file or not os.path.exists(csv_file):
        raise FileNotFoundError(f"未找到 ECDICT CSV 文件: {csv_file}")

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
