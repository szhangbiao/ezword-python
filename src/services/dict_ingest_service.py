#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - dict (kajweb/dict) Wordbook Ingestion Service
自动解析 sources/dict/bookLists.txt 目录与 sources/dict/book/ 下的 81 本离线词书 ZIP 文件，
支持单本词书或全量 81 本词书自动化构建与 Ingest API 幂等提交。
"""

import os
import logging
from typing import Dict, Any, List, Optional

from src.config import INGEST_API_URL, INGEST_API_KEY
from src.parsers.dict_parser import (
    BOOK_DIR,
    BOOK_LISTS_FILE,
    get_dict_book_catalog,
    parse_dict_zip_file,
)
from src.services.ingest_client import post_course_tree
from src.transformers.ezword_builder import (
    build_course_pack,
    build_chapter,
    build_lesson,
    build_word_item,
    build_practice_line
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

__all__ = [
    "BOOK_DIR",
    "BOOK_LISTS_FILE",
    "get_dict_book_catalog",
    "build_dict_wordbook_tree",
    "build_all_dict_wordbook_trees",
    "ingest_dict_course",
    "ingest_all_dict_wordbooks",
]

def build_dict_wordbook_tree(
    book_zip_name: Optional[str] = None,
    book_id: Optional[str] = None,
    course_title: Optional[str] = None,
    course_ext_id: Optional[str] = None,
    max_words: int = 40,
    words_per_lesson: int = 20
) -> Dict[str, Any]:
    """根据指定 ZIP 文件名或 book_id，构建单本词书的标准 5 层树 JSON 字典

    显式指定 book_zip_name / book_id 却找不到时抛出 ValueError（不再静默回退到目录第 1 本），
    ZIP 文件缺失抛 FileNotFoundError，解析结果为空抛 ValueError。
    """
    cat_list = get_dict_book_catalog()
    target_meta = None

    if book_id:
        for item in cat_list:
            if item["id"] == book_id or item["external_id"] == book_id:
                target_meta = item
                break
    elif book_zip_name:
        for item in cat_list:
            if item["zip_name"] == book_zip_name:
                target_meta = item
                break

    if not target_meta:
        if book_id or book_zip_name:
            wanted = f"book_id={book_id}" if book_id else f"book_zip_name={book_zip_name}"
            if not cat_list:
                raise FileNotFoundError(f"词书目录为空或缺失: {BOOK_LISTS_FILE}，无法定位 {wanted}")
            sample = ", ".join(item["zip_name"] for item in cat_list[:5])
            raise ValueError(
                f"在词书目录中未找到 {wanted}；目录共 {len(cat_list)} 本，ZIP 文件名形如: {sample} ..."
            )
        # 未显式指定时才回退到目录第 1 本
        if not cat_list:
            raise FileNotFoundError(f"词书目录为空或缺失: {BOOK_LISTS_FILE}")
        target_meta = cat_list[0]

    final_title = course_title or target_meta["title"]
    final_ext_id = course_ext_id or target_meta["external_id"]
    zip_path = target_meta["zip_path"]

    if not os.path.exists(zip_path):
        raise FileNotFoundError(f"词书 ZIP 文件不存在: {zip_path}")

    raw_words = parse_dict_zip_file(zip_path, max_words=max_words)
    if not raw_words:
        raise ValueError(f"词书 ZIP 解析结果为空（无可用词条）: {zip_path}")

    chapters = []
    total_words = len(raw_words)
    lessons_per_chapter = 1
    words_per_chapter = words_per_lesson * lessons_per_chapter
    chapter_count = (total_words + words_per_chapter - 1) // words_per_chapter

    logging.info(f"开始解析词书 [{final_title}] ({os.path.basename(zip_path)})，抽样 {total_words} 词，构建 {chapter_count} 个章节...")

    for ch_idx in range(chapter_count):
        ch_ext_id = f"{final_ext_id}/ch_{ch_idx + 1}"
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
                item_sentences = item.get("sentences", [])
            for w_idx, item in enumerate(l_words_raw):
                w_ext_id = f"{l_ext_id}/item_{w_idx + 1}/w"
                item_sentences = item.get("sentences", [])
                # 词条不再携带 example/exampleZh，例句全部进练习句
                ez_words.append(build_word_item(
                    external_id=w_ext_id,
                    word=item["word"],
                    phonetic=item["phonetic"],
                    pos=item["pos"],
                    meaning=item["meaning"],
                    senses=item.get("senses"),
                    extra=item.get("extra"),
                    sort_order=w_idx
                ))

                for s_idx, s in enumerate(item_sentences):
                    s_ext_id = f"{l_ext_id}/item_{w_idx + 1}/s_{s_idx + 1}"
                    ez_lines.append(build_practice_line(
                        external_id=s_ext_id,
                        en=s[0],
                        zh=s[1],
                        sort_order=len(ez_lines)
                    ))

                # 真题例句进练习句，并携带出处（级别/年份/题型/卷次）
                for re_idx, re_s in enumerate(item.get("real_exam_sentences", [])):
                    re_ext_id = f"{l_ext_id}/item_{w_idx + 1}/r_{re_idx + 1}"
                    ez_lines.append(build_practice_line(
                        external_id=re_ext_id,
                        en=re_s["en"],
                        zh=re_s["zh"],
                        source=re_s["source"],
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
            intro=f"{final_title} - 第 {ch_idx + 1} 单元",
            sort_order=ch_idx,
            lessons=lessons
        ))

    course_pack = build_course_pack(
        external_id=final_ext_id,
        title=final_title,
        course_type="words",
        intro=f"{final_title} - 包含高频核心词汇与经典真题双语例句",
        level="B1",
        visibility="public",
        chapters=chapters
    )

    return course_pack

def build_all_dict_wordbook_trees(
    max_words: int = 40,
    limit: Optional[int] = None
) -> List[Dict[str, Any]]:
    """批量构建目录中的词书课程树（默认全量 81 本）

    单本失败不中断整批，返回每本的结果供调用方决定落盘 / 提交：
    `[{"meta": 目录项, "tree": 五层树或 None, "error": 错误信息或 None}]`
    """
    cat_list = get_dict_book_catalog()
    if not cat_list:
        raise FileNotFoundError(f"词书目录为空或缺失: {BOOK_LISTS_FILE}")
    if limit is not None:
        cat_list = cat_list[:limit]

    logging.info(f"=== 开始批量构建词书课程树 (共 {len(cat_list)} 本) ===")
    results = []
    for idx, item in enumerate(cat_list, start=1):
        logging.info(f"[{idx}/{len(cat_list)}] {item['title']} ({item['zip_name']})")
        try:
            tree = build_dict_wordbook_tree(book_zip_name=item['zip_name'], max_words=max_words)
            results.append({"meta": item, "tree": tree, "error": None})
        except Exception as exc:  # 单本失败不影响其余词书
            logging.error(f"词书构建失败 [{item['zip_name']}]: {exc}")
            results.append({"meta": item, "tree": None, "error": str(exc)})
    return results

def ingest_dict_course(
    book_zip_name: Optional[str] = None,
    book_id: Optional[str] = None,
    max_words: int = 40,
    api_url: str = INGEST_API_URL,
    api_key: str = INGEST_API_KEY
) -> Dict[str, Any]:
    """一键构建并提交指定的单本词书至 Ingest API 通道"""
    course_tree = build_dict_wordbook_tree(
        book_zip_name=book_zip_name,
        book_id=book_id,
        max_words=max_words
    )

    if not api_key:
        logging.warning("未配置 INGEST_API_KEY，跳过在线提交。")
        return {"success": False, "message": "No API Key"}

    logging.info(f"正在向 Ingest API 提交词书课程 [{course_tree['title']}]: {api_url} ...")
    payload = post_course_tree(course_tree, api_url=api_url, api_key=api_key)
    logging.info("Ingest API 响应: %s", payload)
    return payload

def ingest_all_dict_wordbooks(
    max_words_per_book: int = 40,
    limit: Optional[int] = None,
    api_url: str = INGEST_API_URL,
    api_key: str = INGEST_API_KEY
) -> List[Dict[str, Any]]:
    """批处理依次将所有 81 本词书构建并提交入库"""
    cat_list = get_dict_book_catalog()
    if limit is not None:
        cat_list = cat_list[:limit]

    results = []
    logging.info(f"=== 开始全量入库 81 本词书 (处理数量: {len(cat_list)}) ===")
    for idx, item in enumerate(cat_list):
        logging.info(f"[{idx + 1}/{len(cat_list)}] 正在处理词书: {item['title']} ({item['zip_name']})...")
        res = ingest_dict_course(
            book_zip_name=item['zip_name'],
            max_words=max_words_per_book,
            api_url=api_url,
            api_key=api_key
        )
        results.append({"book": item['title'], "result": res})

    return results

if __name__ == "__main__":
    catalog = get_dict_book_catalog()
    print(f"成功读取到 {len(catalog)} 本词书目录！第一本为: {catalog[0]['title']}")
