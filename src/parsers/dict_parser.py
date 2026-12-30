#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - dict (kajweb/dict) Wordbook Parser
解析 sources/dict/book 中的词书 ZIP 数据（如 CET4/6, 雅思等）并转换为 5 层树契约 JSON 样例
"""

import os
import zipfile
import json
from typing import Dict, Any, List

from src.config import SOURCES_DIR, EXAMPLES_DIR
from src.transformers.ezword_builder import (
    build_course_pack,
    build_chapter,
    build_lesson,
    build_word_item,
    build_practice_line
)

def parse_dict_zip_file(zip_path: str, max_words: int = 100) -> List[Dict[str, Any]]:
    """从 ZIP 文件中解析出归一化的词条及例句结构"""
    raw_items = []
    if not os.path.exists(zip_path):
        return raw_items

    with zipfile.ZipFile(zip_path, 'r') as z:
        json_files = [name for name in z.namelist() if name.endswith('.json')]
        for json_name in json_files:
            with z.open(json_name) as jf:
                for line in jf:
                    line_str = line.decode('utf-8').strip()
                    if not line_str:
                        continue
                    try:
                        data = json.loads(line_str)
                    except json.JSONDecodeError:
                        continue

                    head_word = data.get('headWord') or data.get('word')
                    if not head_word:
                        content_obj = data.get('content', {})
                        if isinstance(content_obj, dict):
                            word_node = content_obj.get('word', {})
                            head_word = word_node.get('wordHead')

                    if not head_word:
                        continue

                    head_word = head_word.strip().lower()

                    usphone, ukphone = "", ""
                    trans_list = []
                    sentences = []

                    content_node = data.get('content', {})
                    if isinstance(content_node, dict):
                        w_inner = content_node.get('word', {})
                        if isinstance(w_inner, dict):
                            inner_c = w_inner.get('content', {})
                            usphone = inner_c.get('usphone', '')
                            ukphone = inner_c.get('ukphone', '')

                            trans_nodes = inner_c.get('trans', [])
                            for t in trans_nodes:
                                pos = t.get('pos', '')
                                tran_cn = t.get('tranCn', '')
                                if tran_cn:
                                    trans_list.append((pos, tran_cn))

                            sent_node = inner_c.get('sentence', {})
                            if isinstance(sent_node, dict):
                                for s in sent_node.get('sentences', []):
                                    s_content = s.get('sContent', '')
                                    s_cn = s.get('sCn', '')
                                    if s_content:
                                        sentences.append((s_content, s_cn))

                    phonetic = f"/{ukphone or usphone}/" if (ukphone or usphone) else ""
                    pos_str = trans_list[0][0] if trans_list else ""
                    meaning_str = "; ".join([t[1] for t in trans_list]) if trans_list else "暂无释义"

                    raw_items.append({
                        "word": head_word,
                        "phonetic": phonetic,
                        "pos": pos_str,
                        "meaning": meaning_str,
                        "sentences": sentences
                    })

                    if len(raw_items) >= max_words:
                        return raw_items

    return raw_items

def generate_dict_example_json(book_zip_name: str = "1521164643060_CET4_3.zip") -> str:
    """生成词书（如 CET4）的 5 层树 JSON 样例"""
    zip_path = os.path.join(SOURCES_DIR, "dict", "book", book_zip_name)
    raw_words = parse_dict_zip_file(zip_path, max_words=60)

    course_ext_id = "dict_cet4_core"
    words_per_lesson = 20
    lessons_per_chapter = 1

    chapters = []
    total_words = len(raw_words)
    words_per_chapter = words_per_lesson * lessons_per_chapter
    chapter_count = (total_words + words_per_chapter - 1) // words_per_chapter

    for ch_idx in range(chapter_count):
        ch_ext_id = f"{course_ext_id}/ch_{ch_idx + 1}"
        ch_words = raw_words[ch_idx * words_per_chapter : (ch_idx + 1) * words_per_chapter]

        lessons = []
        lesson_count = (len(ch_words) + words_per_lesson - 1) // words_per_lesson

        for l_idx in range(lesson_count):
            l_ext_id = f"{ch_ext_id}/l_{l_idx + 1}"
            l_words_raw = ch_words[l_idx * words_per_lesson : (l_idx + 1) * words_per_lesson]

            ez_words = []
            ez_lines = []

            for w_idx, item in enumerate(l_words_raw):
                w_ext_id = f"{l_ext_id}/item_{w_idx + 1}/w"

                ez_words.append(build_word_item(
                    external_id=w_ext_id,
                    word=item["word"],
                    phonetic=item["phonetic"],
                    pos=item["pos"],
                    meaning=item["meaning"],
                    sort_order=w_idx
                ))

                # 将词书自带的例句作为练习句存入 lines（无 chunksJson）
                for s_idx, (s_en, s_zh) in enumerate(item["sentences"]):
                    s_ext_id = f"{l_ext_id}/item_{w_idx + 1}/s_{s_idx + 1}"
                    ez_lines.append(build_practice_line(
                        external_id=s_ext_id,
                        en=s_en,
                        zh=s_zh,
                        sort_order=len(ez_lines)
                    ))

            lessons.append(build_lesson(
                external_id=l_ext_id,
                title=f"Lesson {l_idx + 1}",
                sort_order=l_idx,
                words=ez_words,
                lines=ez_lines
            ))

        chapters.append(build_chapter(
            external_id=ch_ext_id,
            name=f"Unit {ch_idx + 1} 核心词汇",
            intro=f"包含四级高频核心词",
            sort_order=ch_idx,
            lessons=lessons
        ))

    course_pack = build_course_pack(
        external_id=course_ext_id,
        title="新东方四级核心词汇",
        course_type="words",
        intro="包含四级考试高频核心词汇与经典真题双语例句",
        level="B1",
        visibility="public",
        chapters=chapters
    )

    os.makedirs(EXAMPLES_DIR, exist_ok=True)
    output_file = os.path.join(EXAMPLES_DIR, "example_dict_cet4.json")
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(course_pack, f, ensure_ascii=False, indent=2)

    return output_file

if __name__ == "__main__":
    out_path = generate_dict_example_json()
    print(f"[Success] CET4 词书示例 JSON 生成成功: {out_path}")
