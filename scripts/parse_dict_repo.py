#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - kajweb/dict Repository Parser & Importer
解析 @dict 仓库中下载的各专业词书 ZIP / JSON (JSON Lines格式) 文件，并自动导入 SQLite 数据库构建课程与词句体系。
"""

import os
import zipfile
import json
import sqlite3

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "db", "ezword.db")
BOOK_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "dict", "book")

def parse_and_import_books():
    if not os.path.exists(BOOK_DIR):
        print(f"[Error] 未找到 dict/book 目录: {BOOK_DIR}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    print(f"[Info] 开始扫描 dict/book 目录下的词书 ZIP 文件...")
    zip_files = [f for f in os.listdir(BOOK_DIR) if f.endswith('.zip')]

    if not zip_files:
        print("[Warning] 未在 dict/book 下找到任何 .zip 词书文件。")
        conn.close()
        return

    # 创建一个默认课程分类
    cursor.execute("INSERT OR IGNORE INTO course_categories (code, name, sort_order) VALUES ('imported_books', '开源词书与教材', 1)")
    cursor.execute("SELECT id FROM course_categories WHERE code = 'imported_books'")
    cat_id = cursor.fetchone()[0]

    for zip_name in zip_files:  # 处理全部词书压缩包
        zip_path = os.path.join(BOOK_DIR, zip_name)
        book_id_str = os.path.splitext(zip_name)[0]
        print(f"\n[Processing] 正在解析词书压缩包: {zip_name}")

        try:
            with zipfile.ZipFile(zip_path, 'r') as z:
                json_files = [name for name in z.namelist() if name.endswith('.json')]
                if not json_files:
                    continue

                # 创建对应的课程包
                cursor.execute("""
                    INSERT INTO courses (title, description, category_id, source)
                    VALUES (?, ?, ?, ?)
                """, (f"开源词书: {book_id_str}", f"从 kajweb/dict 导入的专业词书 {zip_name}", cat_id, "kajweb/dict"))
                course_id = cursor.lastrowid

                # 创建一个默认章节
                cursor.execute("INSERT INTO chapters (course_id, title, sort_order) VALUES (?, ?, ?)", (course_id, f"{book_id_str} 核心词表", 1))
                chapter_id = cursor.lastrowid

                word_count = 0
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

                            # 解析 JSON 结构 (兼容 kajweb/dict 格式)
                            head_word = data.get('headWord') or data.get('word')
                            if not head_word:
                                content_obj = data.get('content', {})
                                if isinstance(content_obj, dict):
                                    word_node = content_obj.get('word', {})
                                    head_word = word_node.get('wordHead')

                            if not head_word:
                                continue

                            head_word = head_word.strip().lower()

                            usphone = ""
                            ukphone = ""
                            trans_list = []
                            sentences = []

                            content_node = data.get('content', {})
                            if isinstance(content_node, dict):
                                w_inner = content_node.get('word', {})
                                if isinstance(w_inner, dict):
                                    inner_c = w_inner.get('content', {})
                                    usphone = inner_c.get('usphone', '')
                                    ukphone = inner_c.get('ukphone', '')

                                    # 提取翻译
                                    trans_nodes = inner_c.get('trans', [])
                                    for t in trans_nodes:
                                        pos = t.get('pos', '')
                                        tran_cn = t.get('tranCn', '')
                                        if tran_cn:
                                            trans_nodes_str = f"[{pos}] {tran_cn}" if pos else tran_cn
                                            trans_list.append(trans_nodes_str)

                                    # 提取例句
                                    sent_node = inner_c.get('sentence', {})
                                    if isinstance(sent_node, dict):
                                        for s in sent_node.get('sentences', []):
                                            s_content = s.get('sContent', '')
                                            s_cn = s.get('sCn', '')
                                            if s_content:
                                                sentences.append((s_content, s_cn))

                            definition = "; ".join(trans_list) if trans_list else "暂无释义"
                            phonetic = f"US: [{usphone}] / UK: [{ukphone}]" if (usphone or ukphone) else ""
                            audio_uk = f"https://dict.youdao.com/dictvoice?audio={head_word}&type=1"
                            audio_us = f"https://dict.youdao.com/dictvoice?audio={head_word}&type=2"

                            # 1. 插入单词表
                            cursor.execute("""
                                INSERT OR IGNORE INTO words (word, phonetic, definition, audio_uk, audio_us)
                                VALUES (?, ?, ?, ?, ?)
                            """, (head_word, phonetic, definition, audio_uk, audio_us))

                            # 获取 word_id 并关联到章节
                            cursor.execute("SELECT id FROM words WHERE word = ?", (head_word,))
                            w_res = cursor.fetchone()
                            if w_res:
                                w_id = w_res[0]
                                cursor.execute("INSERT OR IGNORE INTO chapter_words (chapter_id, word_id, sort_order) VALUES (?, ?, ?)", (chapter_id, w_id, word_count + 1))

                            # 2. 插入例句并关联到章节
                            for s_content, s_cn in sentences:
                                cursor.execute("""
                                    INSERT OR IGNORE INTO sentences (content, translation, source)
                                    VALUES (?, ?, ?)
                                """, (s_content, s_cn, book_id_str))

                                cursor.execute("SELECT id FROM sentences WHERE content = ?", (s_content,))
                                s_res = cursor.fetchone()
                                if s_res:
                                    s_id = s_res[0]
                                    cursor.execute("INSERT OR IGNORE INTO chapter_sentences (chapter_id, sentence_id) VALUES (?, ?)", (chapter_id, s_id))

                            word_count += 1

                print(f"[Success] 词书 {zip_name} 导入成功，共处理词条数: {word_count}")

        except Exception as e:
            print(f"[Error] 解析压缩包 {zip_name} 失败: {e}")

    conn.commit()
    conn.close()
    print("[Success] 所有选定开源词书解析与入库完成！")

if __name__ == "__main__":
    parse_and_import_books()
