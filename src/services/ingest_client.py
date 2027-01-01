#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - Ingest API Client
统一的五层树提交客户端：仅在真正发起网络请求时按需导入 requests，
并对 HTTP 状态码与业务 code 做一致校验（此前三个 ingest_* 函数只记录日志不校验，
会出现「服务端 500 / code!=0 但调用方以为成功」的情况）。
"""

import json
import logging
import os
from typing import Any, Dict

logger = logging.getLogger("ezword.ingest")

DEFAULT_TIMEOUT = 60


def _require_requests():
    """按需导入 requests，缺失时给出可执行的提示"""
    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("缺少依赖 requests，请先执行: pip install -r requirements.txt") from exc
    return requests


def post_course_tree(
    tree: Dict[str, Any],
    api_url: str,
    api_key: str,
    timeout: int = DEFAULT_TIMEOUT
) -> Dict[str, Any]:
    """向 Ingest API 幂等提交五层树，返回响应体；HTTP 或业务码异常时抛 RuntimeError"""
    if not api_key:
        raise ValueError("提交 Ingest API 需要凭证：请设置 INGEST_API_KEY 或传入 --api-key")

    requests = _require_requests()

    headers = {"Content-Type": "application/json", "X-API-Key": api_key}
    logger.info("正在向 Ingest API 幂等提交课程 [%s]: %s", tree.get("externalId"), api_url)

    try:
        response = requests.post(api_url, json=tree, headers=headers, timeout=timeout)
        if response.status_code >= 400:
            logger.error("Ingest API 响应异常 HTTP %d: %s", response.status_code, response.text)
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        resp_text = getattr(locals().get("response"), "text", "")
        err_detail = f" (响应内容: {resp_text})" if resp_text else ""
        raise RuntimeError(f"Ingest API 请求失败: {exc}{err_detail}") from exc

    if not isinstance(payload, dict):
        raise RuntimeError(f"Ingest API 返回体不是 JSON 对象: {payload!r}")

    if payload.get("code", 0) != 0:
        raise RuntimeError(
            f"Ingest API 返回错误: code={payload.get('code')} message={payload.get('message')}"
        )

    return payload


def save_tree_offline(tree: Dict[str, Any], output_path: str) -> str:
    """将五层树以 UTF-8 JSON 落盘，返回绝对路径"""
    abs_path = os.path.abspath(output_path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    with open(abs_path, "w", encoding="utf-8") as handle:
        json.dump(tree, handle, ensure_ascii=False, indent=2)
    logger.info("离线课程树 JSON 已保存: %s", abs_path)
    return abs_path
