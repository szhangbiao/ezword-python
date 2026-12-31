#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - dict (kajweb/dict) Wordbook Parser
解析 sources/dict/book 中的词书 ZIP 数据（如 CET4/6, 雅思等）并转换为 5 层树契约 JSON 样例
"""

import os
import zipfile
import json
import logging
from typing import Dict, Any, List

from src.config import SOURCES_DIR, EXAMPLES_DIR

BOOK_LISTS_FILE = os.path.join(SOURCES_DIR, "dict", "bookLists.txt")
BOOK_DIR = os.path.join(SOURCES_DIR, "dict", "book")


def get_dict_book_catalog() -> List[Dict[str, Any]]:
    """读取 bookLists.txt 返回全量 81 本词书的目录元数据列表

    externalId 统一由 book_id 派生：`dict_{book_id 小写且去掉下划线}`。
    该规则在 81 本内唯一（去掉尾部 `_N` 会让 CET4_1/2/3 之类撞成 32/81，不可采用）。
    """
    if not os.path.exists(BOOK_LISTS_FILE):
        logging.error(f"未找到词书目录文件: {BOOK_LISTS_FILE}")
        return []

    with open(BOOK_LISTS_FILE, 'r', encoding='utf-8') as f:
        data = json.load(f)

    raw_books = data.get('data', {}).get('normalBooksInfo', [])
    result_catalog = []
    for b in raw_books:
        url = b.get('offlinedata', '')
        zip_name = url.split('/')[-1] if url else ''
        book_id = b.get('id', '')

        # 简化 externalId，例如 CET4luan_1 -> dict_cet4luan1
        clean_ext_id = book_id.lower().replace('_', '')

        result_catalog.append({
            "id": book_id,
            "title": b.get('title', '未命名词书'),
            "external_id": f"dict_{clean_ext_id}",
            "word_num": b.get('wordNum', 0),
            "zip_name": zip_name,
            "zip_path": os.path.join(BOOK_DIR, zip_name)
        })
    return result_catalog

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

def generate_dict_example_json(
    book_zip_name: str = "1521164643060_CET4_3.zip",
    max_words: int = 60
) -> str:
    """生成词书（如 CET4）的 5 层树 JSON 样例

    委托给 dict_ingest_service.build_dict_wordbook_tree，保证与 CLI 走同一套
    externalId 规则（目录派生）与同一份树构建逻辑，不再各自维护一份。
    """
    # 局部导入：dict_ingest_service 顶层依赖本模块，直接顶层导入会形成循环依赖
    from src.services.dict_ingest_service import build_dict_wordbook_tree

    course_pack = build_dict_wordbook_tree(book_zip_name=book_zip_name, max_words=max_words)

    os.makedirs(EXAMPLES_DIR, exist_ok=True)
    output_file = os.path.join(EXAMPLES_DIR, f"{course_pack['externalId']}.json")
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(course_pack, f, ensure_ascii=False, indent=2)

    return output_file

if __name__ == "__main__":
    out_path = generate_dict_example_json()
    print(f"[Success] CET4 词书示例 JSON 生成成功: {out_path}")
