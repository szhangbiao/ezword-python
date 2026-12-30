#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python 统一命令行入口

离线生成五层树 JSON（默认，不依赖第三方库）：
    python main.py --source dict --target json
    python main.py --source nce --nce-code NCE1 --max-units 3

通过官方 Ingest API 幂等入库（需要 requests 与有效凭证）：
    export INGEST_API_KEY='<明文 Key>'
    python main.py --source dict --target api --max-words 40
    python main.py --source nce --target api --upload-assets --max-units 5
"""

import argparse
import json
import logging
import os
import sys
from typing import Any, Dict, List, Optional

from src.config import EXPORT_DIR, INGEST_API_KEY, INGEST_API_URL
from src.services import (
    dict_ingest_service,
    ecdict_ingest_service,
    nce_ingest_service,
    xingrong_ingest_service,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("ezword")

SUPPORTED_SOURCES = ("dict", "ecdict", "nce", "xingrong")


def build_parser() -> argparse.ArgumentParser:
    """构建命令行参数解析器"""
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="ezword-python 数据采集与 Ingest API 入库统一入口",
    )
    parser.add_argument("--source", required=True, choices=SUPPORTED_SOURCES, help="数据源类型")
    parser.add_argument(
        "--target",
        choices=("json", "api"),
        default="json",
        help="输出目标：json 离线生成（默认）或 api 幂等入库",
    )
    parser.add_argument("--output", help="离线 JSON 输出路径（仅 --target json）")
    parser.add_argument("--api-url", default=INGEST_API_URL, help="Ingest courses/upsert 地址")
    parser.add_argument(
        "--api-key",
        default=INGEST_API_KEY,
        help="Ingest API 明文 Key（默认读取环境变量 INGEST_API_KEY）",
    )
    parser.add_argument(
        "--upload-assets",
        action="store_true",
        help="上传 MP3/LRC 素材并挂载 assetId（仅 --source nce 且 --target api）",
    )
    parser.add_argument("--max-words", type=int, help="dict / ecdict 词条采样上限")
    parser.add_argument("--max-units", type=int, help="nce 单元采样上限")
    parser.add_argument("--max-courses", type=int, help="xingrong 课程采样上限")
    parser.add_argument("--nce-code", default="NCE1", help="NCE 教材代号，如 NCE1~NCE4")
    parser.add_argument("--book-zip", default="1521164643060_CET4_3.zip", help="dict 词书 ZIP 文件名")
    parser.add_argument("--verbose", action="store_true", help="输出 DEBUG 日志")
    return parser


def build_course_tree(source: str, args: argparse.Namespace, api_key: str = "") -> Dict[str, Any]:
    """按数据源分派到对应构建函数，生成统一五层树字典"""
    if source == "dict":
        return dict_ingest_service.build_dict_wordbook_tree(
            book_zip_name=args.book_zip,
            max_words=args.max_words if args.max_words is not None else 40,
        )
    if source == "ecdict":
        return ecdict_ingest_service.build_ecdict_course_tree(
            max_words=args.max_words if args.max_words is not None else 50,
        )
    if source == "nce":
        api_base_url = args.api_url.rsplit("/api/", 1)[0] if "/api/" in args.api_url else "http://localhost:3000"
        return nce_ingest_service.build_nce_course_tree(
            nce_code=args.nce_code,
            max_units=args.max_units,
            upload_assets=args.upload_assets,
            api_base_url=api_base_url,
            api_key=api_key,
        )
    if source == "xingrong":
        return xingrong_ingest_service.build_xingrong_course_tree(
            sample_limit_courses=args.max_courses if args.max_courses is not None else 1,
        )
    raise ValueError(f"不支持的数据源: {source}")


def submit_course_tree(tree: Dict[str, Any], api_url: str, api_key: str) -> Dict[str, Any]:
    """向 Ingest API 提交五层树，仅在真正调用网络时加载 requests"""
    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("缺少依赖 requests，请先执行: pip install -r requirements.txt") from exc

    headers = {"Content-Type": "application/json", "X-API-Key": api_key}
    logger.info("正在向 Ingest API 幂等提交课程 [%s]: %s", tree.get("externalId"), api_url)
    try:
        response = requests.post(api_url, json=tree, headers=headers, timeout=60)
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        raise RuntimeError(f"Ingest API 请求失败: {exc}") from exc

    if payload.get("code", 0) != 0:
        raise RuntimeError(f"Ingest API 返回错误: code={payload.get('code')} message={payload.get('message')}")
    return payload


def save_course_tree(tree: Dict[str, Any], output_path: str) -> str:
    """将五层树以 UTF-8 JSON 落盘"""
    abs_path = os.path.abspath(output_path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    with open(abs_path, "w", encoding="utf-8") as handle:
        json.dump(tree, handle, ensure_ascii=False, indent=2)
    logger.info("离线课程树 JSON 已保存: %s", abs_path)
    return abs_path


def validate_args(args: argparse.Namespace) -> Optional[str]:
    """校验参数组合，返回错误说明或 None"""
    if args.upload_assets and (args.source != "nce" or args.target != "api"):
        return "--upload-assets 仅支持 --source nce 且 --target api"
    if args.target == "api" and not args.api_key:
        return "--target api 需要凭证：请设置环境变量 INGEST_API_KEY 或传入 --api-key"
    if args.upload_assets and not args.api_key:
        return "--upload-assets 需要凭证：请设置环境变量 INGEST_API_KEY 或传入 --api-key"
    for name, value in (
        ("--max-words", args.max_words),
        ("--max-units", args.max_units),
        ("--max-courses", args.max_courses),
    ):
        if value is not None and value < 0:
            return f"{name} 必须为非负整数"
    return None


def main(argv: Optional[List[str]] = None) -> int:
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
