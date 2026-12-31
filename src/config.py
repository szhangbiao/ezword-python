#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - Config Module
统一配置文件，管理路径、全局常量及默认参数
"""

import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 本地 env 文件（不纳入版本库），用于提供 INGEST_API_URL / INGEST_API_KEY
ENV_FILE = os.path.join(BASE_DIR, ".env")


def _read_env_file(path: str) -> dict:
    """解析本地 .env 文件，返回 {KEY: VALUE}；文件不存在或读取失败时返回空字典

    支持：`#` 注释行、空行、`export KEY=VALUE`、单双引号包裹的值。
    """
    values = {}
    if not os.path.isfile(path):
        return values

    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            for raw_line in handle:
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("export "):
                    line = line[len("export "):].strip()
                if "=" not in line:
                    continue

                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                    value = value[1:-1]
                if key:
                    values[key] = value
    except OSError:
        return {}

    return values


_ENV_FILE_VALUES = _read_env_file(ENV_FILE)


def get_env(name: str, default: str = "") -> str:
    """读取配置项，优先级：进程环境变量 > 本地 .env 文件 > 默认值"""
    value = os.environ.get(name)
    if value is None:
        value = _ENV_FILE_VALUES.get(name)
    return default if value is None else value


# 路径配置
SOURCES_DIR = os.path.join(BASE_DIR, "sources")
DATA_DIR = os.path.join(BASE_DIR, "data")
EXAMPLES_DIR = os.path.join(DATA_DIR, "examples")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
DB_DIR = os.path.join(BASE_DIR, "db")
# 独立查词 SQLite 产物：由 `main.py --source ecdict-db` 从 sources/ECDICT/ecdict.csv 构建，
# 不是原始数据源；`--source ecdict` 生成牛津/柯林斯阶梯课时依赖它们已存在。
ECDICT_MASTER_DB_PATH = os.path.join(DB_DIR, "ecdict_master.db")
ECDICT_CORE_DB_PATH = os.path.join(DB_DIR, "ecdict_core.db")

# Ingest 服务配置：URL 保留本地开发默认值，Key 不设默认值（必须由 .env 或环境变量提供）
INGEST_API_URL = get_env("INGEST_API_URL", "http://localhost:3000/api/v1/ingest/courses/upsert")
INGEST_API_KEY = get_env("INGEST_API_KEY")

# 默认分包逻辑配置
DEFAULT_WORDS_PER_LESSON = 20
DEFAULT_LESSONS_PER_CHAPTER = 5

# 契约硬上限：《ezword-课程结构与导入字段说明.md》§4.3 规定单课 words / lines 数组均 ≤ 500，
# 超出将被 Ingest API 拒绝。构建课程树时需按此上限切分课次。
MAX_ITEMS_PER_LESSON = 500
