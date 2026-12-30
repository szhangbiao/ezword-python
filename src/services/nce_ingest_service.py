#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - NCE (New Concept English) Ingestion Service
针对新概念英语 (NCE) 的全量课程与素材导入服务。
对齐《docs/ezword-课程结构与导入字段说明.md》规范：
1. 优先通过 POST /api/v1/ingest/assets/upload?kind=audio 上传每课音频，获取 audioAssetId
2. 构造 5 层树契约 JSON（含毫秒起止时间戳练习句）
3. 提交至 POST /api/v1/ingest/courses/upsert 进行幂等整树入库
"""

import os
import re
import json
import logging
from typing import Dict, Any, List, Optional

from src.config import SOURCES_DIR, EXAMPLES_DIR, INGEST_API_URL, INGEST_API_KEY
from src.transformers.ezword_builder import (
    build_course_pack,
    build_chapter,
    build_lesson,
    build_practice_line
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

NCE_META_MAP = {
    "NCE1": {
        "title": "新概念英语第一册",
        "intro": "新概念英语第一册 (First Things First)。经典英音名著教材，全套情景对话与 Lrc 毫秒级时间戳点句朗读跟读",
        "level": "A1",
        "type": "speaking"
    },
    "NCE2": {
        "title": "新概念英语第二册",
        "intro": "新概念英语第二册 (Practice & Progress)。构建英语语法骨架，短文精读与听力训练",
        "level": "A2",
        "type": "reading"
    },
    "NCE3": {
        "title": "新概念英语第三册",
        "intro": "新概念英语第三册 (Developing Skills)。培养英语地道表达与高级写作阅读技能",
        "level": "B1",
        "type": "reading"
    },
    "NCE4": {
        "title": "新概念英语第四册",
        "intro": "新概念英语第四册 (Fluency in English)。名篇赏析与文化深读",
        "level": "C1",
        "type": "reading"
    }
}

def upload_asset_file(file_path: str, kind: str, api_base_url: str, api_key: str) -> Optional[str]:
    """上传文件 (MP3 音频或 LRC 字幕) 到 /api/v1/ingest/assets/upload?kind=... 获取 assetId"""
    if not os.path.exists(file_path):
        logging.warning(f"素材文件不存在，无法上传: {file_path}")
        return None

    upload_url = f"{api_base_url.rstrip('/')}/api/v1/ingest/assets/upload?kind={kind}"
    headers = {"X-API-Key": api_key}
    mime_type = "audio/mpeg" if file_path.endswith(".mp3") else "application/octet-stream"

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
                    logging.info(f"素材文件上传成功 [{os.path.basename(file_path)}] (kind={kind}) -> assetId: {asset_id}")
                    return asset_id
                else:
                    logging.error(f"素材文件上传失败: {res_data.get('message')}")
            else:
                logging.error(f"素材文件上传接口响应异常 HTTP {resp.status_code}: {resp.text}")
    except Exception as e:
        logging.error(f"上传素材文件发生异常: {e}")

    return None

def parse_lrc_timestamp_to_ms(time_str: str) -> int:
    """将 [00:18.26] 格式解析为毫秒数 18260"""
    m = re.match(r"(\d+):(\d+)\.(\d+)", time_str)
    if not m:
        return 0
    minutes = int(m.group(1))
    seconds = int(m.group(2))
    hundredths = int(m.group(3))
    ms = hundredths * 10 if hundredths < 100 else hundredths
    return (minutes * 60 + seconds) * 1000 + ms

def parse_lrc_file(lrc_path: str) -> List[Dict[str, Any]]:
    """解析 LRC 文件为包含起止时间戳的双语句子列表"""
    if not os.path.exists(lrc_path):
        return []

    lines_raw = []
    with open(lrc_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            line = line.strip()
            m = re.match(r"\[(\d+:\d+\.\d+)\](.*)", line)
            if m:
                time_str = m.group(1)
                content_str = m.group(2).strip()
                if not content_str or content_str.startswith("Lesson") or content_str.startswith("Listen"):
                    continue

                parts = content_str.split('|')
                en = parts[0].strip()
                zh = parts[1].strip() if len(parts) > 1 else ""

                if en:
                    start_ms = parse_lrc_timestamp_to_ms(time_str)
                    lines_raw.append({"start_ms": start_ms, "en": en, "zh": zh})

    parsed_lines = []
    for i in range(len(lines_raw)):
        curr = lines_raw[i]
        start_ms = curr["start_ms"]
        end_ms = lines_raw[i + 1]["start_ms"] if i + 1 < len(lines_raw) else start_ms + 3000

        parsed_lines.append({
            "en": curr["en"],
            "zh": curr["zh"],
            "start_time_ms": start_ms,
            "end_time_ms": end_ms
        })

    return parsed_lines

def build_nce_course_tree(
    nce_code: str = "NCE1",
    max_units: Optional[int] = None,
    upload_assets: bool = False,
    api_base_url: str = "http://localhost:3000",
    api_key: str = ""
) -> Dict[str, Any]:
    """构建 NCE 全量/采样 5 层树结构 JSON"""
    nce_dir = os.path.join(SOURCES_DIR, "iReader", "resources", nce_code)
    book_json_path = os.path.join(nce_dir, "book.json")

    if not os.path.exists(book_json_path):
        raise FileNotFoundError(f"未找到 {nce_code} 的配置文件: {book_json_path}")

    if upload_assets and not api_key:
        raise ValueError("上传素材需要显式提供 api_key，禁止隐式使用默认凭证")

    meta = NCE_META_MAP.get(nce_code, {
        "title": f"新概念英语 {nce_code}",
        "intro": f"新概念英语 {nce_code} 经典教材",
        "level": "A1",
        "type": "speaking"
    })

    with open(book_json_path, 'r', encoding='utf-8') as f:
        book_meta = json.load(f)

    course_ext_id = f"nce_{nce_code.lower()}"
    chapters = []

    units = book_meta.get("units", [])
    if max_units is not None:
        units = units[:max_units]

    logging.info(f"开始构造 {nce_code} 课程树，包含 {len(units)} 个单元...")

    for ch_idx, unit in enumerate(units):
        title_raw = unit.get("title", "")
        filename = unit.get("filename", "")
        ch_ext_id = f"{course_ext_id}/ch_{ch_idx + 1}"

        # 剥离编号前缀如 "001&002."
        clean_title = re.sub(r"^\d+(?:&\d+)?\.\s*", "", title_raw).strip()

        lrc_path = os.path.join(nce_dir, f"{filename}.lrc")
        mp3_path = os.path.join(nce_dir, f"{filename}.mp3")

        # 是否在线上传音频和 LRC 字幕素材
        audio_asset_id = None
        lrc_asset_id = None
        if upload_assets and api_key:
            if os.path.exists(mp3_path):
                audio_asset_id = upload_asset_file(mp3_path, "audio", api_base_url, api_key)
            if os.path.exists(lrc_path):
                lrc_asset_id = upload_asset_file(lrc_path, "audio", api_base_url, api_key)

        # 解析练习句
        parsed_lines = parse_lrc_file(lrc_path)
        ez_lines = []
        for l_idx, pl in enumerate(parsed_lines):
            line_ext_id = f"{ch_ext_id}/l_1/s_{l_idx + 1}"
            ez_lines.append(build_practice_line(
                external_id=line_ext_id,
                en=pl["en"],
                zh=pl["zh"],
                start_time_ms=pl["start_time_ms"],
                end_time_ms=pl["end_time_ms"],
                sort_order=l_idx
            ))

        ez_lesson = build_lesson(
            external_id=f"{ch_ext_id}/l_1",
            title=clean_title,
            sort_order=0,
            audio_asset_id=audio_asset_id,
            lrc_asset_id=lrc_asset_id,
            words=[],
            lines=ez_lines
        )

        ez_chapter = build_chapter(
            external_id=ch_ext_id,
            name=clean_title,
            intro=f"{meta['title']} {clean_title}",
            sort_order=ch_idx,
            lessons=[ez_lesson]
        )

        chapters.append(ez_chapter)

    course_pack = build_course_pack(
        external_id=course_ext_id,
        title=meta["title"],
        course_type=meta["type"],
        intro=meta["intro"],
        level=meta["level"],
        visibility="public",
        chapters=chapters
    )

    return course_pack

def ingest_nce_course(
    nce_code: str = "NCE1",
    max_units: Optional[int] = None,
    api_url: str = INGEST_API_URL,
    api_key: str = INGEST_API_KEY,
    upload_assets: bool = False
) -> Dict[str, Any]:
    """一键构建并提交 NCE 课程至 Ingest API 通道；素材上传需显式开启"""
    if upload_assets and not api_key:
        raise ValueError("上传素材需要显式提供 api_key，禁止隐式使用默认凭证")

    api_base_url = api_url.rsplit('/api/', 1)[0] if '/api/' in api_url else "http://localhost:3000"

    course_tree = build_nce_course_tree(
        nce_code=nce_code,
        max_units=max_units,
        upload_assets=upload_assets,
        api_base_url=api_base_url,
        api_key=api_key
    )

    if not api_key:
        logging.warning("未配置 INGEST_API_KEY，跳过 Ingest API 提交。离线保存 5 层树 JSON 产物...")
        out_dir = os.path.join(EXAMPLES_DIR, "..", "ingest_output")
        os.makedirs(out_dir, exist_ok=True)
        out_file = os.path.join(out_dir, f"{course_tree['externalId']}_tree.json")
        with open(out_file, 'w', encoding='utf-8') as f:
            json.dump(course_tree, f, ensure_ascii=False, indent=2)
        logging.info(f"课程树 JSON 离线保存成功: {out_file}")
        return {"success": True, "offline_file": out_file}

    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("缺少依赖 requests，请先执行: pip install -r requirements.txt") from exc

    logging.info(f"正在向 Ingest API 幂等提交整树课程: {api_url} ...")
    headers = {
        "Content-Type": "application/json",
        "X-API-Key": api_key
    }

    resp = requests.post(api_url, json=course_tree, headers=headers, timeout=60)
    logging.info(f"Ingest API 响应 Status: {resp.status_code}, Body: {resp.text}")
    return resp.json()

if __name__ == "__main__":
    # 尝试一键导入 NCE1
    ingest_nce_course(nce_code="NCE1", max_units=5)
