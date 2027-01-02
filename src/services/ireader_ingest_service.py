#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - iReader Resources Ingestion Service
调用 src/parsers/ireader_parser.py 解析 iReader 资源（新概念、译林课本等），
支持译林课本多部分 Unit（Cartoon Time, Story Time, Word Lists）与 LRC 标题提取，
通过 Ingest API 执行两步法素材上传（音频与LRC）及五层树整树幂等入库。
"""

import os
import json
import logging
from typing import Dict, Any, Optional

from src.config import EXAMPLES_DIR, EXPORT_DIR, INGEST_API_URL, INGEST_API_KEY
from src.parsers.ireader_parser import parse_ireader_book, resolve_ireader_cover_path
from src.services.ingest_client import post_course_tree
from src.transformers.ezword_builder import (
    build_course_pack,
    build_chapter,
    build_lesson,
    build_practice_line
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

def upload_asset_file(file_path: str, kind: str, api_base_url: str, api_key: str) -> Optional[str]:
    """上传文件 (音频/LRC/图片等) 到 /api/v1/ingest/assets/upload 获取 assetId"""
    if not os.path.exists(file_path):
        logging.warning(f"素材文件不存在，无法上传: {file_path}")
        return None

    upload_url = f"{api_base_url.rstrip('/')}/api/v1/ingest/assets/upload?kind={kind}"
    headers = {"X-API-Key": api_key}
    lower = file_path.lower()
    if lower.endswith(".mp3"):
        mime_type = "audio/mpeg"
    elif lower.endswith((".jpg", ".jpeg")):
        mime_type = "image/jpeg"
    elif lower.endswith(".png"):
        mime_type = "image/png"
    elif lower.endswith(".webp"):
        mime_type = "image/webp"
    elif lower.endswith(".gif"):
        mime_type = "image/gif"
    else:
        mime_type = "application/octet-stream"

    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("缺少依赖 requests，请先执行: pip install -r requirements.txt") from exc

    try:
        with open(file_path, 'rb') as f:
            files = {'file': (os.path.basename(file_path), f, mime_type)}
            resp = requests.post(upload_url, files=files, headers=headers, timeout=30)

            if resp.status_code in (200, 201):
                res_data = resp.json()
                if res_data.get("code") == 0:
                    asset_id = res_data.get("data", {}).get("id")
                    logging.info(f"素材文件上传成功 [{os.path.basename(file_path)}] -> assetId: {asset_id}")
                    return asset_id
                else:
                    logging.error(f"素材文件上传失败: {res_data.get('message')}")
            else:
                logging.error(f"素材文件上传接口响应异常 HTTP {resp.status_code}: {resp.text}")
    except Exception as e:
        logging.error(f"上传素材文件发生异常: {e}")

    return None

def build_ireader_course_tree(
    resource_subpath: str = "NCE1",
    course_title: str = "新概念英语第一册",
    course_ext_id: str = "nce1",
    course_type: str = "speaking",
    max_units: Optional[int] = None,
    upload_assets: bool = False,
    api_base_url: str = "http://localhost:3000",
    api_key: str = ""
) -> Dict[str, Any]:
    """调用 ireader_parser 解析资源（支持单部分 NCE 与多部分译林课本），并构建 5 层树结构 JSON 字典"""
    units_data = parse_ireader_book(resource_subpath)
    if max_units is not None:
        units_data = units_data[:max_units]

    logging.info(f"开始构造 iReader 课程树 [{resource_subpath}]，包含 {len(units_data)} 个单元...")

    cover_asset_id = None
    if upload_assets and api_key:
        # 资源目录自带课程封面（译林/英音 cover.*，美音 NCE*.jpg），随素材一起上传
        cover_path = resolve_ireader_cover_path(resource_subpath)
        if cover_path:
            cover_asset_id = upload_asset_file(cover_path, "image", api_base_url, api_key)
        else:
            logging.warning(f"资源目录未找到课程封面，跳过 coverAssetId: {resource_subpath}")

    chapters = []

    for ch_idx, chapter_data in enumerate(units_data):
        chapter_name = chapter_data["chapter_name"]
        ch_ext_id = f"{course_ext_id}/ch_{ch_idx + 1}"

        lessons = []
        for l_idx, lesson_data in enumerate(chapter_data["lessons"]):
            lesson_title = lesson_data["lesson_title"]
            mp3_path = lesson_data["mp3_path"]
            lrc_path = lesson_data["lrc_path"]
            l_ext_id = f"{ch_ext_id}/l_{l_idx + 1}"

            audio_asset_id = None
            lrc_asset_id = None
            if upload_assets and api_key:
                if mp3_path:
                    audio_asset_id = upload_asset_file(mp3_path, "audio", api_base_url, api_key)
                if lrc_path:
                    lrc_asset_id = upload_asset_file(lrc_path, "audio", api_base_url, api_key)

            ez_lines = []
            for s_idx, pl in enumerate(lesson_data["lines"]):
                line_ext_id = f"{l_ext_id}/s_{s_idx + 1}"
                ez_lines.append(build_practice_line(
                    external_id=line_ext_id,
                    en=pl["en"],
                    zh=pl["zh"],
                    # 解析器内部保留毫秒，这里换算为服务端规范的秒
                    start_time=pl["start_time_ms"] / 1000,
                    end_time=pl["end_time_ms"] / 1000,
                    sort_order=s_idx
                ))

            lessons.append(build_lesson(
                external_id=l_ext_id,
                title=lesson_title,
                sort_order=l_idx,
                audio_asset_id=audio_asset_id,
                lrc_asset_id=lrc_asset_id,
                words=[],
                lines=ez_lines
            ))

        chapters.append(build_chapter(
            external_id=ch_ext_id,
            name=chapter_name,
            intro=f"{course_title} - {chapter_name}",
            sort_order=ch_idx,
            lessons=lessons
        ))

    sub_upper = resource_subpath.upper()
    if "NCE4" in sub_upper:
        cefr_level = "B2"
    elif "NCE3" in sub_upper:
        cefr_level = "B1"
    elif "NCE2" in sub_upper:
        cefr_level = "A2"
    else:
        cefr_level = "A1"

    course_pack = build_course_pack(
        external_id=course_ext_id,
        title=course_title,
        course_type=course_type,
        intro=f"{course_title} - 包含原声 MP3 音频与毫秒级 LRC 时间轴字幕",
        level=cefr_level,
        visibility="public",
        chapters=chapters,
        cover_asset_id=cover_asset_id
    )

    return course_pack

def generate_nce1_example_json() -> str:
    """生成 NCE1 (美音) 示例 JSON 并保存至 data/examples/nce1.json"""
    tree = build_ireader_course_tree(
        resource_subpath="NCE1",
        course_title="新概念英语第一册美音",
        course_ext_id="nce1",
        course_type="speaking",
        max_units=3,
        upload_assets=False
    )
    os.makedirs(EXAMPLES_DIR, exist_ok=True)
    output_file = os.path.join(EXAMPLES_DIR, "nce1.json")
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(tree, f, ensure_ascii=False, indent=2)
    return output_file

def generate_nce85_1_example_json() -> str:
    """生成 NCE1 (英音) 示例 JSON 并保存至 data/examples/nce85_1.json"""
    tree = build_ireader_course_tree(
        resource_subpath="85/NCE1",
        course_title="新概念英语第一册英音",
        course_ext_id="nce85_1",
        course_type="speaking",
        max_units=3,
        upload_assets=False
    )
    os.makedirs(EXAMPLES_DIR, exist_ok=True)
    output_file = os.path.join(EXAMPLES_DIR, "nce85_1.json")
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(tree, f, ensure_ascii=False, indent=2)
    return output_file

def generate_yilin3a_example_json() -> str:
    """生成译林 3A 示例 JSON 并保存至 data/examples/yl_3a.json"""
    tree = build_ireader_course_tree(
        resource_subpath="3A",
        course_title="译林版小学英语三年级上册",
        course_ext_id="yl_3a",
        course_type="reading",
        max_units=2,
        upload_assets=False
    )
    os.makedirs(EXAMPLES_DIR, exist_ok=True)
    output_file = os.path.join(EXAMPLES_DIR, "yl_3a.json")
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(tree, f, ensure_ascii=False, indent=2)
    return output_file

def ingest_ireader_course(
    resource_subpath: str = "NCE1",
    course_title: str = "新概念英语第一册",
    course_ext_id: str = "nce1",
    course_type: str = "speaking",
    max_units: Optional[int] = None,
    api_url: str = INGEST_API_URL,
    api_key: str = INGEST_API_KEY,
    upload_assets: bool = False
) -> Dict[str, Any]:
    """一键构建并提交 iReader 旗下资源（新概念、译林课本等）至 Ingest API"""
    if upload_assets and not api_key:
        raise ValueError("上传素材需要显式提供 api_key，禁止隐式使用默认凭证")

    api_base_url = api_url.rsplit('/api/', 1)[0] if '/api/' in api_url else "http://localhost:3000"

    course_tree = build_ireader_course_tree(
        resource_subpath=resource_subpath,
        course_title=course_title,
        course_ext_id=course_ext_id,
        course_type=course_type,
        max_units=max_units,
        upload_assets=upload_assets,
        api_base_url=api_base_url,
        api_key=api_key
    )

    if not api_key:
        logging.warning("未配置 INGEST_API_KEY，跳过在线提交。离线保存 5 层树 JSON 产物...")
        out_dir = EXPORT_DIR
        os.makedirs(out_dir, exist_ok=True)
        out_file = os.path.join(out_dir, f"{course_tree['externalId']}_tree.json")
        with open(out_file, 'w', encoding='utf-8') as f:
            json.dump(course_tree, f, ensure_ascii=False, indent=2)
        logging.info(f"课程树 JSON 离线保存成功: {out_file}")
        return {"success": True, "offline_file": out_file}

    logging.info(f"正在向 Ingest API 幂等提交课程 [{course_title}]: {api_url} ...")
    payload = post_course_tree(course_tree, api_url=api_url, api_key=api_key)
    logging.info("Ingest API 响应: %s", payload)
    return payload

if __name__ == "__main__":
    out_path = generate_yilin3a_example_json()
    print(f"[Success] 译林 3A 示例 JSON 生成成功: {out_path}")
