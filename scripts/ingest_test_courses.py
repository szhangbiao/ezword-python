#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - 课程数据调试与入库测试脚本 (placed in scripts/)

用于测试与执行 CET4 (词汇书)、NCE1 (新概念美音第一册) 及 85/NCE1 (新概念英音第一册)
的全量课程数据入库与离线 JSON 生成。

使用示例：
    # 1. 离线导出全量 5 层树 JSON（默认，用于调试数据结构）
    python scripts/ingest_test_courses.py

    # 2. 指定输出目录
    python scripts/ingest_test_courses.py --target json --output-dir data/export/

    # 3. 仅测试指定课程（如 cet4 / nce1 / nce85_1）
    python scripts/ingest_test_courses.py --course cet4

    # 4. 在线向 Ingest API 幂等入库（需在 .env 配置 INGEST_API_KEY 或传入 --api-key）
    python scripts/ingest_test_courses.py --target api

    # 5. 在线入库并自动上传素材文件（音频、LRC、封面图）
    python scripts/ingest_test_courses.py --target api --upload-assets
"""

import argparse
import json
import logging
import os
import sys
from typing import Any, Dict, List, Optional

# 将项目根目录加入 sys.path，确保能导入 src
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.config import EXPORT_DIR, INGEST_API_KEY, INGEST_API_URL
from src.services import dict_ingest_service, ireader_ingest_service
from src.services.ingest_client import post_course_tree, save_tree_offline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("ezword.ingest_test")

TEST_COURSES = {
    "cet4": {
        "title": "新东方四级词汇 (CET4)",
        "source": "dict",
        "zip_name": "1521164643060_CET4_3.zip",
        "ext_id": "dict_cet43",
    },
    "nce1": {
        "title": "新概念英语第一册 (美音)",
        "source": "nce",
        "code": "NCE1",
        "ext_id": "nce1",
        "type": "speaking",
    },
    "nce85_1": {
        "title": "新概念英语第一册 (英音 85)",
        "source": "nce",
        "code": "85/NCE1",
        "ext_id": "nce85_1",
        "type": "speaking",
    },
}


def build_parser() -> argparse.ArgumentParser:
    """构建命令行参数解析器"""
    parser = argparse.ArgumentParser(
        prog="ingest_test_courses.py",
        description="ezword-python 课程数据调试与入库测试脚本",
    )
    parser.add_argument(
        "--target",
        "-t",
        choices=("json", "api"),
        default="json",
        help="输出方式：json 离线生成 JSON 文件（默认）；api 提交至 Ingest API",
    )
    parser.add_argument(
        "--course",
        "-c",
        choices=("all", "cet4", "nce1", "nce85_1"),
        default="all",
        help="选定的测试课程：all (全部，默认)、cet4、nce1、nce85_1",
    )
    parser.add_argument(
        "--upload-assets",
        "-u",
        action="store_true",
        help="提交 API 时同时上传封面及 MP3/LRC 素材（仅 --target api 时生效）",
    )
    parser.add_argument(
        "--max-words",
        type=int,
        help="词条采样上限（dict 词书，默认全量无限制）",
    )
    parser.add_argument(
        "--max-units",
        type=int,
        help="单元采样上限（NCE 课程，默认全量无限制）",
    )
    parser.add_argument(
        "--output-dir",
        "-o",
        default=EXPORT_DIR,
        help=f"离线 JSON 输出目录（默认 {EXPORT_DIR}）",
    )
    parser.add_argument(
        "--api-url",
        default=INGEST_API_URL,
        help="Ingest courses/upsert 地址",
    )
    parser.add_argument(
        "--api-key",
        default=INGEST_API_KEY,
        help="Ingest API Key（默认读取 INGEST_API_KEY 环境变量或 .env）",
    )
    return parser


def process_cet4(
    meta: Dict[str, Any],
    target: str,
    output_dir: str,
    api_url: str,
    api_key: str,
    upload_assets: bool,
    max_words: Optional[int] = None,
) -> Dict[str, Any]:
    """处理 CET4 词书数据入库/导出（复用 dict_ingest_service 服务层方法）"""
    logger.info(">>> 开始处理 [%s] (zip: %s)...", meta["title"], meta["zip_name"])

    if target == "api":
        res = dict_ingest_service.ingest_dict_course(
            book_zip_name=meta["zip_name"],
            max_words=max_words,
            api_url=api_url,
            api_key=api_key,
            upload_cover=upload_assets,
        )
        return {"course": meta["ext_id"], "mode": "api", "status": "success", "response": res}

    tree = dict_ingest_service.build_dict_wordbook_tree(
        book_zip_name=meta["zip_name"],
        max_words=max_words,
    )

    ch_count = len(tree.get("chapters", []))
    word_count = sum(
        len(le.get("words", []))
        for ch in tree.get("chapters", [])
        for le in ch.get("lessons", [])
    )
    logger.info("  └─ 离线课程树构建完成: %d 章节 / %d 词条", ch_count, word_count)

    os.makedirs(output_dir, exist_ok=True)
    out_path = os.path.join(output_dir, f"{meta['ext_id']}.json")
    saved = save_tree_offline(tree, out_path)
    return {"course": meta["ext_id"], "mode": "json", "status": "success", "file": saved}


def process_nce(
    meta: Dict[str, Any],
    target: str,
    output_dir: str,
    api_url: str,
    api_key: str,
    upload_assets: bool,
    max_units: Optional[int] = None,
) -> Dict[str, Any]:
    """处理 NCE 新概念课程 (NCE1 / 85/NCE1) 数据入库/导出"""
    logger.info(">>> 开始处理 [%s] (code: %s)...", meta["title"], meta["code"])

    if target == "api":
        res = ireader_ingest_service.ingest_ireader_course(
            resource_subpath=meta["code"],
            course_title=meta["title"],
            course_ext_id=meta["ext_id"],
            course_type=meta["type"],
            max_units=max_units,
            api_url=api_url,
            api_key=api_key,
            upload_assets=upload_assets,
        )
        return {"course": meta["ext_id"], "mode": "api", "status": "success", "response": res}

    api_base = api_url.rsplit("/api/", 1)[0] if "/api/" in api_url else "http://localhost:3000"
    tree = ireader_ingest_service.build_ireader_course_tree(
        resource_subpath=meta["code"],
        course_title=meta["title"],
        course_ext_id=meta["ext_id"],
        course_type=meta["type"],
        max_units=max_units,
        upload_assets=False,
        api_base_url=api_base,
        api_key=api_key,
    )

    ch_count = len(tree.get("chapters", []))
    lesson_count = sum(len(ch.get("lessons", [])) for ch in tree.get("chapters", []))
    logger.info("  └─ 课程树构建完成: %d 单元 / %d 课", ch_count, lesson_count)

    os.makedirs(output_dir, exist_ok=True)
    out_path = os.path.join(output_dir, f"{meta['ext_id']}.json")
    saved = save_tree_offline(tree, out_path)
    return {"course": meta["ext_id"], "mode": "json", "status": "success", "file": saved}


def main(argv: Any = None) -> int:
    """CLI 主函数"""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.target == "api" and not args.api_key:
        logger.error("向 Ingest API 提交需要凭证：请在 .env 中设置 INGEST_API_KEY 或传入 --api-key")
        return 2

    keys_to_process = (
        list(TEST_COURSES.keys()) if args.course == "all" else [args.course]
    )

    logger.info("==================================================")
    logger.info(" ezword-python 课程数据测试脚本")
    logger.info(" Target: %s", args.target.upper())
    logger.info(" Courses: %s", ", ".join(keys_to_process))
    if args.target == "api":
        logger.info(" API URL: %s", args.api_url)
        logger.info(" Upload Assets: %s", args.upload_assets)
    else:
        logger.info(" Output Dir: %s", args.output_dir)
    logger.info("==================================================")

    results = []
    failures = []

    for key in keys_to_process:
        meta = TEST_COURSES[key]
        try:
            if meta["source"] == "dict":
                res = process_cet4(
                    meta,
                    target=args.target,
                    output_dir=args.output_dir,
                    api_url=args.api_url,
                    api_key=args.api_key,
                    upload_assets=args.upload_assets,
                    max_words=args.max_words,
                )
            else:
                res = process_nce(
                    meta,
                    target=args.target,
                    output_dir=args.output_dir,
                    api_url=args.api_url,
                    api_key=args.api_key,
                    upload_assets=args.upload_assets,
                    max_units=args.max_units,
                )
            results.append(res)
        except Exception as exc:
            logger.error("处理课程 [%s] 失败: %s", key, exc, exc_info=True)
            failures.append(f"{key}: {exc}")

    logger.info("==================================================")
    logger.info(" 测试结果汇总: 成功 %d / %d", len(results), len(keys_to_process))
    for r in results:
        detail = r.get("file") or r.get("response")
        logger.info("  - [%s] SUCCESS -> %s", r["course"], detail)
    if failures:
        logger.error(" 失败列表:")
        for f in failures:
            logger.error("  - FAIL: %s", f)
        logger.info("==================================================")
        return 1

    logger.info("==================================================")
    return 0


if __name__ == "__main__":
    sys.exit(main())
