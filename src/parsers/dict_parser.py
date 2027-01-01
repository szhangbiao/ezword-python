#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - dict (kajweb/dict) Wordbook Parser
解析 sources/dict/book 中的词书 ZIP 数据（如 CET4/6, 雅思等）并转换为 5 层树契约 JSON 样例
"""

import os
import re
import zipfile
import json
import logging
from typing import Dict, Any, List

from src.config import SOURCES_DIR, EXAMPLES_DIR

BOOK_LISTS_FILE = os.path.join(SOURCES_DIR, "dict", "bookLists.txt")
BOOK_DIR = os.path.join(SOURCES_DIR, "dict", "book")

_SEMI_SPACE = re.compile(r"[;；]\s*")
_COMMA_SPACE = re.compile(r"[,，]\s*")


def clean_meaning(text: str) -> str:
    """清洗中文释义：去首尾空白、收敛连续空白、分隔符统一为全角

    源数据形如 " 取消， 撤销； 删去"，存在前导空格、全角/半角分隔符混用。
    """
    if not text:
        return ""
    t = re.sub(r"\s+", " ", str(text).strip())
    t = _SEMI_SPACE.sub("；", t)
    t = _COMMA_SPACE.sub("，", t)
    return t.strip()


def clean_text(text: str) -> str:
    """清洗通用文本（英文释义等）：只去空白，不动标点"""
    if not text:
        return ""
    return re.sub(r"\s+", " ", str(text).strip())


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
            "cover": b.get('cover', ''),
            "zip_name": zip_name,
            "zip_path": os.path.join(BOOK_DIR, zip_name)
        })
    return result_catalog

def extract_word_extra(data: dict, inner_c: dict):
    """从词条源数据提取扩展信息（extra）与真题例句列表

    返回 (extra: dict, real_exam_sentences: list)。
    源结构易踩坑处：
    - syno.synos[].hwds[].w（同近词列表）
    - relWord.rels[].words[].hwd（同根词，键名是 hwd 不是 word）
    - antos.anto[].hwd（反义词）
    - exam[].answer.{rightIndex, explain}（答案嵌在 answer 里）、choices[].choiceIndex
    - realExamSentence.sentences[].sourceInfo.{level, year, type, paper}，无中文翻译
    - wordRank 在词条顶层 data.wordRank，不在 content.word.content 里
    """
    extra = {}

    phrases = []
    phr_node = inner_c.get('phrase', {})
    for p in (phr_node.get('phrases', []) if isinstance(phr_node, dict) else []):
        en = clean_text(p.get('pContent', ''))
        zh = clean_meaning(p.get('pCn', ''))
        if en:
            phrases.append({"en": en, "zh": zh})
    if phrases:
        extra["phrases"] = phrases

    synos = []
    syno_node = inner_c.get('syno', {})
    for s in (syno_node.get('synos', []) if isinstance(syno_node, dict) else []):
        if not isinstance(s, dict):
            continue
        words = [clean_text(w.get('w', '')) for w in (s.get('hwds', []) or []) if isinstance(w, dict)]
        words = [w for w in words if w]
        if words:
            synos.append({
                "pos": clean_text(s.get('pos', '')),
                "tran": clean_meaning(s.get('tran', '')),
                "words": words,
            })
    if synos:
        extra["synos"] = synos

    rels = []
    rel_node = inner_c.get('relWord', {})
    for r in (rel_node.get('rels', []) if isinstance(rel_node, dict) else []):
        if not isinstance(r, dict):
            continue
        words = [
            {"word": clean_text(w.get('hwd', '')), "tran": clean_meaning(w.get('tran', ''))}
            for w in (r.get('words', []) or []) if isinstance(w, dict)
        ]
        words = [w for w in words if w["word"]]
        if words:
            rels.append({"pos": clean_text(r.get('pos', '')), "words": words})
    if rels:
        extra["rels"] = rels

    antos = []
    anto_node = inner_c.get('antos', {})
    for a in (anto_node.get('anto', []) if isinstance(anto_node, dict) else []):
        if isinstance(a, dict):
            hwd = clean_text(a.get('hwd', ''))
            if hwd:
                antos.append(hwd)
        elif isinstance(a, str) and a.strip():
            antos.append(clean_text(a))
    if antos:
        extra["antos"] = antos

    rem_node = inner_c.get('remMethod', {})
    if isinstance(rem_node, dict):
        val = clean_meaning(rem_node.get('val', ''))
        if val:
            extra["remMethod"] = val

    pic = inner_c.get('picture', '')
    if isinstance(pic, str) and pic.strip():
        extra["picture"] = pic.strip()

    for key in ('usspeech', 'ukspeech'):
        v = inner_c.get(key, '')
        if isinstance(v, str) and v.strip():
            extra[key] = v.strip()

    rank = data.get('wordRank')
    if isinstance(rank, (int, float)):
        extra["wordRank"] = int(rank)

    star = inner_c.get('star')
    if isinstance(star, (int, float)):
        extra["star"] = int(star)

    exams = []
    for e in (inner_c.get('exam', []) or []):
        if not isinstance(e, dict):
            continue
        choices = []
        for c in (e.get('choices', []) or []):
            if not isinstance(c, dict):
                continue
            choice_text = clean_text(c.get('choice', ''))
            if choice_text:
                choices.append({"index": c.get('choiceIndex'), "choice": choice_text})
        answer = e.get('answer') if isinstance(e.get('answer'), dict) else {}
        question = clean_text(e.get('question', ''))
        if not question and not choices:
            continue
        exam_item = {"question": question, "choices": choices}
        if answer.get('rightIndex') is not None:
            exam_item["rightIndex"] = answer.get('rightIndex')
        explain = clean_meaning(answer.get('explain', ''))
        if explain:
            exam_item["explain"] = explain
        if e.get('examType') is not None:
            exam_item["examType"] = e.get('examType')
        exams.append(exam_item)
    if exams:
        extra["exams"] = exams

    real_sentences = []
    res_node = inner_c.get('realExamSentence', {})
    for s in (res_node.get('sentences', []) if isinstance(res_node, dict) else []):
        if not isinstance(s, dict):
            continue
        content = clean_text(s.get('sContent', ''))
        if not content:
            continue
        src_info = s.get('sourceInfo') if isinstance(s.get('sourceInfo'), dict) else {}
        real_sentences.append({
            "en": content,
            "zh": clean_meaning(s.get('sCn', '')),  # 源数据通常无中文翻译
            "source": {
                "level": clean_text(src_info.get('level', '')),
                "year": clean_text(src_info.get('year', '')),
                "type": clean_text(src_info.get('type', '')),
                "paper": clean_text(src_info.get('paper', '')),
            },
        })

    return extra, real_sentences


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
                    senses = []
                    sentences = []
                    extra = {}
                    real_exam_sentences = []

                    content_node = data.get('content', {})
                    if isinstance(content_node, dict):
                        w_inner = content_node.get('word', {})
                        if isinstance(w_inner, dict):
                            inner_c = w_inner.get('content', {})
                            usphone = inner_c.get('usphone', '')
                            ukphone = inner_c.get('ukphone', '')

                            # 保留全部词性条目，pos 与释义一一对应，杜绝词性错配
                            for t in inner_c.get('trans', []):
                                tran_cn = clean_meaning(t.get('tranCn', ''))
                                if tran_cn:
                                    senses.append({
                                        "pos": clean_text(t.get('pos', '')),
                                        "meaning": tran_cn,
                                        "meaningEn": clean_text(t.get('tranOther', '')),
                                    })

                            sent_node = inner_c.get('sentence', {})
                            if isinstance(sent_node, dict):
                                for s in sent_node.get('sentences', []):
                                    s_content = clean_text(s.get('sContent', ''))
                                    s_cn = clean_meaning(s.get('sCn', ''))
                                    if s_content:
                                        sentences.append((s_content, s_cn))

                    phonetic = f"/{ukphone or usphone}/" if (ukphone or usphone) else ""

                    if isinstance(content_node, dict) and isinstance(content_node.get('word', {}), dict):
                        extra, real_exam_sentences = extract_word_extra(data, inner_c)

                    # 顶层 pos/meaning 由 senses 同源派生：
                    # 单词性直接取；多词性拼成 "adj. xxx；n. xxx"，保证词性与释义一致
                    if len(senses) == 1:
                        pos_str = senses[0]["pos"]
                        meaning_str = senses[0]["meaning"]
                    elif senses:
                        pos_str = senses[0]["pos"]
                        meaning_str = "；".join(
                            f"{s['pos']}. {s['meaning']}" if s["pos"] else s["meaning"]
                            for s in senses
                        )
                    else:
                        pos_str = ""
                        meaning_str = "暂无释义"

                    raw_items.append({
                        "word": head_word,
                        "phonetic": phonetic,
                        "pos": pos_str,
                        "meaning": meaning_str,
                        "senses": senses,
                        "extra": extra,
                        "sentences": sentences,
                        "real_exam_sentences": real_exam_sentences
                    })

                    if max_words is not None and max_words > 0 and len(raw_items) >= max_words:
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
