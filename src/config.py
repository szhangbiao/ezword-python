#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - Config Module
统一配置文件，管理路径、全局常量及默认参数
"""

import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 路径配置
SOURCES_DIR = os.path.join(BASE_DIR, "sources")
DATA_DIR = os.path.join(BASE_DIR, "data")
EXAMPLES_DIR = os.path.join(DATA_DIR, "examples")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
DB_PATH = os.path.join(BASE_DIR, "db", "ezword.db")

# Ingest 服务配置
INGEST_API_URL = os.environ.get("INGEST_API_URL", "http://localhost:3000/api/v1/ingest/courses/upsert")
INGEST_API_KEY = os.environ.get("INGEST_API_KEY", "ezword_dev_key_2026")

# 默认分包逻辑配置
DEFAULT_WORDS_PER_LESSON = 20
DEFAULT_LESSONS_PER_CHAPTER = 5
