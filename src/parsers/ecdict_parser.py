#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - ECDICT Parser
解析 sources/ECDICT 核心词库数据并转换为 5 层树契约 JSON 样例
"""

import os
import csv
import json
from typing import Dict, Any, List

from src.config import SOURCES_DIR, EXAMPLES_DIR
from src.transformers.ezword_builder import (
    build_course_pack,
    build_chapter,
    build_lesson,
    build_word_item
)

def generate_ecdict_example_json() -> str:
    """生成 ECDICT 权威词典的 5 层树 JSON 样例"""
    ecdict_dir = os.path.join(SOURCES_DIR, "ECDICT")
    csv_file = None
    if os.path.exists(ecdict_dir):
        for f in os.listdir(ecdict_dir):
            if f.endswith('.csv'):
                csv_file = os.path.join(ecdict_dir, f)
                break

    # 如果有本地 csv 文件则实时采样，否则使用高质量内置模版
    raw_words = []
    if csv_file and os.path.exists(csv_file):
        with open(csv_file, 'r', encoding='utf-8', errors='ignore') as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                w = (row.get('word') or '').strip()
                if w:
                    raw_words.append({
                        "word": w,
                        "phonetic": (row.get('phonetic') or '').strip(),
                        "pos": (row.get('pos') or '').strip(),
                        "meaning": (row.get('translation') or '').strip()
                    })
                if len(raw_words) >= 20:
                    break
    else:
        raw_words = [
            {"word": "ability", "phonetic": "ə'bɪləti", "pos": "n.", "meaning": "n. 能力；本领；才能"},
            {"word": "abroad", "phonetic": "ə'brɔːd", "pos": "adv.", "meaning": "adv. 到国外；在国外"},
            {"word": "absence", "phonetic": "'æbsəns", "pos": "n.", "meaning": "n. 不在；缺席；缺乏"}
        ]

    course_ext_id = "ecdict_master_vocab"
    ez_words = []
    for idx, item in enumerate(raw_words):
        w_ext_id = f"{course_ext_id}/ch_1/l_1/w_{idx + 1}"
        ez_words.append(build_word_item(
            external_id=w_ext_id,
            word=item["word"],
            phonetic=f"/{item['phonetic']}/" if item["phonetic"] else "",
            pos=item["pos"],
            meaning=item["meaning"],
            sort_order=idx
        ))

    ez_lesson = build_lesson(
        external_id=f"{course_ext_id}/ch_1/l_1",
        title="Lesson 1 A字母核心词汇",
        sort_order=0,
        words=ez_words,
        lines=[]
    )

    ez_chapter = build_chapter(
        external_id=f"{course_ext_id}/ch_1",
        name="Unit 1 字母A开头词汇",
        intro="ECDICT 权威词典 A 字母高频词汇集",
        sort_order=0,
        lessons=[ez_lesson]
    )

    course_pack = build_course_pack(
        external_id=course_ext_id,
        title="ECDICT 权威词汇大纲",
        course_type="words",
        intro="收录几十万词条与国际音标、详细中释的大容量权威词库",
        level="B2",
        visibility="public",
        chapters=[ez_chapter]
    )

    os.makedirs(EXAMPLES_DIR, exist_ok=True)
    output_file = os.path.join(EXAMPLES_DIR, "example_ecdict.json")
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(course_pack, f, ensure_ascii=False, indent=2)

    return output_file

if __name__ == "__main__":
    out_path = generate_ecdict_example_json()
    print(f"[Success] ECDICT 示例 JSON 生成成功: {out_path}")
