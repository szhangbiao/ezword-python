#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python 统一命令行入口 (CLI Orchestrator)

离线生成五层树 JSON：
    python main.py --source dict --target json
    python main.py --source nce --nce-code NCE1 --max-units 3
    python main.py --source ecdict        # 生成牛津与柯林斯阶梯课程 JSON（需先有 ecdict_master.db）
    python main.py --source ecdict --output some/dir   # --output 为输出目录，默认 data/examples
    python main.py --source ecdict --max-words 300     # 牛津/柯林斯各维度采样上限
    python main.py --source ecdict-db     # 构建独立查词 SQLite 数据库 (ecdict_core.db & ecdict_master.db)

通过官方 Ingest API 幂等入库（凭证与地址从项目根目录 .env 或进程环境变量读取）：
    # .env 内容示例：
    #   INGEST_API_URL=http://localhost:3000/api/v1/ingest/courses/upsert
    #   INGEST_API_KEY=<你的明文 Key>
    python main.py --source dict --target api --max-words 40
    python main.py --source dict --target api --upload-assets --max-words 40  # 连封面一起上传
    python main.py --source nce --target api --upload-assets --max-units 5
"""

import argparse
import logging
import os
import re
import sys
from typing import Any, Dict, Optional

from src.config import EXPORT_DIR, EXAMPLES_DIR, INGEST_API_KEY, INGEST_API_URL
from src.services import (
    dict_ingest_service,
    ireader_ingest_service,
    xingrong_ingest_service,
    ecdict_ingest_service,
    dictionary_db_builder,
)
from src.services.ingest_client import post_course_tree, save_tree_offline

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("ezword")

SUPPORTED_SOURCES = ("dict", "nce", "xingrong", "ecdict", "ecdict-db", "all")

# dict 源未显式指定 --book-zip 时使用的默认词书（新东方四级词汇，book_id=CET4_3）
DEFAULT_BOOK_ZIP = "1521164643060_CET4_3.zip"


def build_parser() -> argparse.ArgumentParser:
    """构建命令行参数解析器"""
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="ezword-python 数据采集、离线数据库构建与 Ingest API 入库统一入口",
    )
    parser.add_argument("--source", required=True, choices=SUPPORTED_SOURCES, help="数据源或任务类型")
    parser.add_argument(
        "--target",
        choices=("json", "api"),
        default="json",
        help="输出目标：json 离线生成（默认）或 api 幂等入库",
    )
    parser.add_argument(
        "--output",
        help=(
            "离线 JSON 输出路径（仅 --target json）；"
            "--source ecdict 或 dict --all-books 时为输出目录"
        ),
    )
    parser.add_argument("--api-url", default=INGEST_API_URL, help="Ingest courses/upsert 地址")
    parser.add_argument(
        "--api-key",
        default=INGEST_API_KEY,
        help="Ingest API 明文 Key（默认读取环境变量 INGEST_API_KEY）",
    )
    parser.add_argument(
        "--upload-assets",
        action="store_true",
        help="上传素材并挂载 assetId（nce: MP3/LRC 音频字幕；dict: 词书封面图；均需 --target api）",
    )
    parser.add_argument(
        "--max-words",
        type=int,
        help="词条采样上限：dict 为单本词书上限；ecdict 为牛津/柯林斯各维度的查询上限",
    )
    parser.add_argument("--max-units", type=int, help="nce 单元采样上限")
    parser.add_argument("--max-courses", type=int, help="xingrong 课程采样上限")
    parser.add_argument("--nce-code", default="NCE1", help="NCE 教材代号，如 NCE1~NCE4")
    parser.add_argument(
        "--book-zip",
        help=f"dict 词书 ZIP 文件名（默认 {DEFAULT_BOOK_ZIP}）",
    )
    parser.add_argument(
        "--all-books",
        action="store_true",
        help="dict 批量处理目录中的全部 81 本词书（与 --book-zip 互斥）",
    )
    parser.add_argument(
        "--max-books",
        type=int,
        help="配合 --all-books 限制处理的词书本数",
    )
    parser.add_argument("--verbose", action="store_true", help="输出 DEBUG 日志")
    return parser


def get_ireader_meta(resource_code: str) -> tuple:
    """根据 iReader 资源代码动态解析课程标题、externalId 与 courseType"""
    code = resource_code.strip()
    m_yilin = re.match(r"^(\d)([AB])$", code, re.IGNORECASE)
    if m_yilin:
        grade_num = m_yilin.group(1)
        term_letter = m_yilin.group(2).upper()
        num_to_cn = {"3": "三", "4": "四", "5": "五", "6": "六"}
        term_to_cn = {"A": "上", "B": "下"}
        g_cn = num_to_cn.get(grade_num, grade_num)
        t_cn = term_to_cn.get(term_letter, term_letter)
        return f"译林版小学英语{g_cn}年级{t_cn}册", f"yl_{grade_num.lower()}{term_letter.lower()}", "reading"

    if code.startswith("85/"):
        nce_part = code.split("/")[-1]
        m_nce = re.search(r"\d+", nce_part)
        book_num = m_nce.group(0) if m_nce else "1"
        num_to_cn = {"1": "一", "2": "二", "3": "三", "4": "四"}
        b_cn = num_to_cn.get(book_num, book_num)
        c_type = "speaking" if book_num == "1" else "reading"
        return f"新概念英语第{b_cn}册英音", f"nce85_{book_num}", c_type

    if code.upper().startswith("NCE"):
        m_nce = re.search(r"\d+", code)
        book_num = m_nce.group(0) if m_nce else "1"
        num_to_cn = {"1": "一", "2": "二", "3": "三", "4": "四"}
        b_cn = num_to_cn.get(book_num, book_num)
        c_type = "speaking" if book_num == "1" else "reading"
        return f"新概念英语第{b_cn}册美音", f"nce{book_num}", c_type

    return f"iReader 英语课程 {code}", code.lower(), "reading"

def build_course_tree(source: str, args: argparse.Namespace, api_key: str = "") -> Dict[str, Any]:
    """按数据源分派到对应构建函数，生成统一五层树字典"""
    if source == "dict":
        cover_asset_id = None
        if args.upload_assets and api_key:
            # 上传词书官方封面为素材，随课程树携带 coverAssetId 提交
            wanted = args.book_zip or DEFAULT_BOOK_ZIP
            meta = next(
                (c for c in dict_ingest_service.get_dict_book_catalog()
                 if c["zip_name"] == wanted),
                None,
            )
            cover_asset_id = dict_ingest_service.prepare_cover_asset(
                (meta or {}).get("cover", ""),
                args.api_url.rsplit("/api/", 1)[0] if "/api/" in args.api_url else "http://localhost:3000",
                api_key,
            )
        return dict_ingest_service.build_dict_wordbook_tree(
            book_zip_name=args.book_zip or DEFAULT_BOOK_ZIP,
            max_words=args.max_words,
            cover_asset_id=cover_asset_id,
        )
    if source == "nce":
        api_base_url = args.api_url.rsplit("/api/", 1)[0] if "/api/" in args.api_url else "http://localhost:3000"
        c_title, c_ext_id, c_type = get_ireader_meta(args.nce_code)
        return ireader_ingest_service.build_ireader_course_tree(
            resource_subpath=args.nce_code,
            course_title=c_title,
            course_ext_id=c_ext_id,
            course_type=c_type,
            max_units=args.max_units,
            upload_assets=args.upload_assets,
            api_base_url=api_base_url,
            api_key=api_key,
        )
    if source == "xingrong":
        return xingrong_ingest_service.build_xingrong_course_tree(
            sample_limit_courses=args.max_courses,
        )
    raise ValueError(f"不支持的数据源: {source}")


def submit_course_tree(tree: Dict[str, Any], api_url: str, api_key: str) -> Dict[str, Any]:
    """向 Ingest API 提交五层树（统一走 src/services/ingest_client.py 的校验逻辑）"""
    return post_course_tree(tree, api_url=api_url, api_key=api_key)


def save_course_tree(tree: Dict[str, Any], output_path: str) -> str:
    """将五层树以 UTF-8 JSON 落盘"""
    return save_tree_offline(tree, output_path)


def validate_args(args: argparse.Namespace) -> Optional[str]:
    """校验参数组合，返回错误说明或 None"""
    if args.upload_assets and not (
        (args.source in ("nce", "dict", "all") and args.target == "api")
    ):
        return "--upload-assets 仅支持 --source nce/dict/all 且 --target api"
    if args.target == "api" and not args.api_key and args.source != "ecdict-db":
        return "--target api 需要凭证：请设置环境变量 INGEST_API_KEY 或传入 --api-key"
    if args.upload_assets and not args.api_key:
        return "--upload-assets 需要凭证：请设置环境变量 INGEST_API_KEY 或传入 --api-key"

    # ecdict-db 只重建本地 SQLite 查词库，不产出课程树，任何输出类参数都无意义
    if args.source == "ecdict-db":
        if args.target != "json":
            return "--source ecdict-db 只重建本地查词库，不支持 --target api"
        if args.output:
            return "--source ecdict-db 固定写入 db/ 目录，不支持 --output"
        if args.max_words is not None:
            return "--source ecdict-db 构建全量查词库，不支持 --max-words"

    # ecdict 一次产出 6 门课程，--output 只能作为输出目录
    if args.source == "ecdict" and args.output and args.output.lower().endswith(".json"):
        return "--source ecdict 一次生成 6 门课程，--output 需为输出目录（不能是单个 .json 文件路径）"

    # 全量词书批处理
    if args.all_books and args.source != "dict":
        return "--all-books 仅支持 --source dict"
    if args.max_books is not None and not args.all_books:
        return "--max-books 需配合 --all-books 使用"
    if args.all_books and args.book_zip:
        return "--all-books 与 --book-zip 互斥：批量处理时不能指定单本词书"
    if args.max_books is not None and args.max_books < 1:
        return "--max-books 必须为正整数（至少 1）"
    if args.all_books and args.output and args.output.lower().endswith(".json"):
        return "--all-books 一次产出多本词书课程，--output 需为输出目录（不能是单个 .json 文件路径）"

    for name, value in (
        ("--max-words", args.max_words),
        ("--max-units", args.max_units),
        ("--max-courses", args.max_courses),
    ):
        # 必须为正整数：0 会产出 0 章节的空壳树，违反「至少 1 个章节」的发布完整性校验
        if value is not None and value < 1:
            return f"{name} 必须为正整数（至少 1），否则会产出无章节的空壳课程树"
    return None


def main(argv: Any = None) -> int:
    """CLI 主函数，返回进程退出码"""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    error = validate_args(args)
    if error:
        logger.error("参数校验失败: %s", error)
        return 2

    try:
        if args.source == "all":
            logger.info("=== 开始执行全量课程及底座一键导入/生成 ===")
            api_base_url = args.api_url.rsplit("/api/", 1)[0] if "/api/" in args.api_url else "http://localhost:3000"
            output_dir = args.output or EXPORT_DIR

            # 1. 构建独立查词数据库
            logger.info("[1/5] 构建独立查词 SQLite 数据库 (Master & Core)...")
            try:
                dictionary_db_builder.build_standalone_dictionaries()
            except Exception as e:
                logger.error("构建查词数据库失败: %s", e)

            # 2. 牛津与柯林斯渐进式课程
            logger.info("[2/5] 处理牛津与柯林斯渐进式课程...")
            try:
                trees = ecdict_ingest_service.build_progressive_course_trees(max_words=args.max_words)
                for tree in trees:
                    if args.target == "api":
                        submit_course_tree(tree, args.api_url, args.api_key)
                    else:
                        save_tree_offline(tree, os.path.join(output_dir, f"{tree['externalId']}.json"))
            except Exception as e:
                logger.error("牛津与柯林斯课程处理失败: %s", e)

            # 3. 开源词书全量 81 本
            logger.info("[3/5] 批量处理开源词书 (81 本)...")
            try:
                results = dict_ingest_service.build_all_dict_wordbook_trees(
                    max_words=args.max_words,
                    limit=args.max_books,
                )
                for item in results:
                    if item["error"]:
                        continue
                    tree = item["tree"]
                    meta = item["meta"]
                    if args.target == "api":
                        if args.upload_assets and args.api_key:
                            cover_asset_id = dict_ingest_service.prepare_cover_asset(
                                meta.get("cover", ""), api_base_url, args.api_key
                            )
                            if cover_asset_id:
                                tree["coverAssetId"] = cover_asset_id
                        try:
                            submit_course_tree(tree, args.api_url, args.api_key)
                        except Exception as sub_e:
                            logger.error("词书 [%s] 提交失败: %s", tree.get("externalId"), sub_e)
                    else:
                        save_tree_offline(tree, os.path.join(output_dir, f"{tree['externalId']}.json"))
            except Exception as e:
                logger.error("开源词书批处理失败: %s", e)

            # 4. 新概念全系列 (美音 & 英音 1~4 册) 及 译林小学英语
            logger.info("[4/5] 批量处理 iReader 教材语料 (新概念 1-4 美/英 & 译林 3A-6A)...")
            ireader_codes = [
                "NCE1", "NCE2", "NCE3", "NCE4",
                "85/NCE1", "85/NCE2", "85/NCE3", "85/NCE4",
                "3A", "4A", "4B", "5A", "5B", "6A"
            ]
            for code in ireader_codes:
                try:
                    c_title, c_ext_id, c_type = get_ireader_meta(code)
                    if args.target == "api":
                        ireader_ingest_service.ingest_ireader_course(
                            resource_subpath=code,
                            course_title=c_title,
                            course_ext_id=c_ext_id,
                            course_type=c_type,
                            max_units=args.max_units,
                            api_url=args.api_url,
                            api_key=args.api_key,
                            upload_assets=args.upload_assets,
                        )
                    else:
                        tree = ireader_ingest_service.build_ireader_course_tree(
                            resource_subpath=code,
                            course_title=c_title,
                            course_ext_id=c_ext_id,
                            course_type=c_type,
                            max_units=args.max_units,
                            upload_assets=False,
                            api_base_url=api_base_url,
                        )
                        save_tree_offline(tree, os.path.join(output_dir, f"{tree['externalId']}.json"))
                except Exception as e:
                    logger.error("教材语料 [%s] 处理失败: %s", code, e)

            # 5. 星荣口语表达课
            logger.info("[5/5] 批量处理星荣口语表达课...")
            try:
                xr_tree = xingrong_ingest_service.build_xingrong_course_tree(
                    sample_limit_courses=args.max_courses,
                )
                if args.target == "api":
                    submit_course_tree(xr_tree, args.api_url, args.api_key)
                else:
                    save_tree_offline(xr_tree, os.path.join(output_dir, f"{xr_tree['externalId']}.json"))
            except Exception as e:
                logger.error("星荣口语课处理失败: %s", e)

            logger.info("=== 全量课程及底座一键导入/生成完毕！ ===")
            return 0

        if args.source == "ecdict-db":
            dictionary_db_builder.build_standalone_dictionaries()
            return 0

        if args.source == "ecdict":
            # 一次构建 6 门课程树，再按 --target 决定落盘还是逐门提交
            trees = ecdict_ingest_service.build_progressive_course_trees(max_words=args.max_words)
            if args.target == "api":
                for tree in trees:
                    submit_course_tree(tree, args.api_url, args.api_key)
                logger.info("牛津与柯林斯渐进式课程已全部提交: %s", [t["externalId"] for t in trees])
            else:
                output_dir = args.output or EXAMPLES_DIR
                files = ecdict_ingest_service.save_progressive_courses(trees, output_dir=output_dir)
                logger.info("牛津与柯林斯渐进式课程已全部生成: %s", files)
            return 0

        if args.source == "dict" and args.all_books:
            # 全量 81 本批处理：单本失败不中断，最后汇总并以退出码反映
            results = dict_ingest_service.build_all_dict_wordbook_trees(
                max_words=args.max_words,
                limit=args.max_books,
            )
            output_dir = args.output or EXPORT_DIR
            failures = []
            for item in results:
                meta = item["meta"]
                if item["error"]:
                    failures.append(f"{meta['zip_name']}: {item['error']}")
                    continue
                tree = item["tree"]
                try:
                    if args.target == "api":
                        if args.upload_assets and args.api_key:
                            cover_asset_id = dict_ingest_service.prepare_cover_asset(
                                meta.get("cover", ""),
                                args.api_url.rsplit("/api/", 1)[0] if "/api/" in args.api_url else "http://localhost:3000",
                                args.api_key,
                            )
                            if cover_asset_id:
                                tree["coverAssetId"] = cover_asset_id
                        submit_course_tree(tree, args.api_url, args.api_key)
                    else:
                        save_course_tree(tree, os.path.join(output_dir, f"{tree['externalId']}.json"))
                except Exception as exc:  # 单本提交/落盘失败不影响其余词书
                    failures.append(f"{meta['zip_name']}: {exc}")

            logger.info("词书批处理完成: 成功 %d / %d", len(results) - len(failures), len(results))
            if failures:
                logger.error("存在失败项: %s", failures)
                return 1
            return 0

        if args.source == "nce" and args.target == "api":
            # 复用服务层的一键提交入口（含素材两步法上传），避免在 CLI 里重复实现
            c_title, c_ext_id, c_type = get_ireader_meta(args.nce_code)
            ireader_ingest_service.ingest_ireader_course(
                resource_subpath=args.nce_code,
                course_title=c_title,
                course_ext_id=c_ext_id,
                course_type=c_type,
                max_units=args.max_units,
                api_url=args.api_url,
                api_key=args.api_key,
                upload_assets=args.upload_assets,
            )
            return 0

        tree = build_course_tree(args.source, args, api_key=args.api_key if args.target == "api" else "")
        if args.target == "api":
            submit_course_tree(tree, args.api_url, args.api_key)
        else:
            output_path = args.output or os.path.join(EXPORT_DIR, f"{args.source}_course_tree.json")
            save_course_tree(tree, output_path)
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        logger.error("执行失败: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
