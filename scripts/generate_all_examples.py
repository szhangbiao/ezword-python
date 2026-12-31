#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - Generate All Examples Script (placed in scripts/)
调用 src/ 下已有的解析器与服务，一键生成 data/examples/ 下的所有标准五层树课程样例 JSON。
"""

import os
import sys
import logging

# 将项目根目录加入 sys.path，确保可以顺利导入 src
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.services.ireader_ingest_service import (
    generate_nce1_example_json,
    generate_nce85_1_example_json,
    generate_yilin3a_example_json
)
from src.parsers.dict_parser import generate_dict_example_json
from src.parsers.xingrong_parser import generate_xingrong_example_json
from src.services.ecdict_ingest_service import generate_progressive_courses

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("ezword.examples")

def main():
    logger.info("=== 开始一键生成全量 examples 课程样例 JSON ===")

    try:
        # 1. 生成 NCE1 美音版样例
        logger.info("[1/6] 生成 NCE1 新概念英语（美音版）样例...")
        nce_path = generate_nce1_example_json()
        logger.info("  -> 生成成功: %s", nce_path)

        # 2. 生成 NCE1 英音版 ('85') 样例
        logger.info("[2/6] 生成 NCE1 新概念英语（英音版 '85'）样例...")
        nce85_path = generate_nce85_1_example_json()
        logger.info("  -> 生成成功: %s", nce85_path)

        # 3. 生成译林 3A 样例
        logger.info("[3/6] 生成译林 3A 小学英语样例...")
        yilin_path = generate_yilin3a_example_json()
        logger.info("  -> 生成成功: %s", yilin_path)

        # 4. 生成四级词书样例
        logger.info("[4/6] 生成四级词书样例...")
        dict_path = generate_dict_example_json()
        logger.info("  -> 生成成功: %s", dict_path)

        # 5. 生成星荣口语表达课样例
        logger.info("[5/6] 生成星荣口语表达课样例...")
        xr_path = generate_xingrong_example_json()
        logger.info("  -> 生成成功: %s", xr_path)

        # 6. 生成牛津与柯林斯 6 级渐进式专有课程 (oxf_basic/inter/adv, col_basic/inter/adv)
        logger.info("[6/6] 生成牛津与柯林斯 6 级渐进式专有课程...")
        oxf_col_paths = generate_progressive_courses()
        for p in oxf_col_paths:
            logger.info("  -> 生成成功: %s", p)

        logger.info("=== 全部 examples 课程样例 JSON 生成完毕！ ===")
        return 0
    except Exception as exc:
        logger.error("生成 examples 发生异常: %s", exc, exc_info=True)
        return 1

if __name__ == "__main__":
    sys.exit(main())
