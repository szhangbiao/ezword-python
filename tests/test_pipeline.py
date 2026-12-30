#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""ezword-python 核心构建、解析与 CLI 单元测试（仅依赖标准库）"""

import importlib
import json
import os
import sys
import tempfile
import types
import unittest
import zipfile
from unittest.mock import patch

import main as cli
from src import config
from src.parsers import dict_parser, nce_parser
from src.services import nce_ingest_service
from src.transformers import ezword_builder


class BuilderTests(unittest.TestCase):
    def test_text_to_chunks(self):
        self.assertEqual(ezword_builder.text_to_chunks("I like apple."), ["I", "like", "apple", "."])
        self.assertEqual(ezword_builder.text_to_chunks(""), [])

    def test_build_word_item_detects_phrase(self):
        phrase = ezword_builder.build_word_item("p1", "a piece of cake", meaning="小菜一碟")
        self.assertEqual(phrase["kind"], "phrase")
        self.assertEqual(phrase["externalId"], "p1")

        word = ezword_builder.build_word_item("w1", "apple", kind="sentence")
        self.assertEqual(word["kind"], "sentence")
        default_word = ezword_builder.build_word_item("w2", "apple")
        self.assertEqual(default_word["kind"], "word")

    def test_build_practice_line_with_timestamps(self):
        line = ezword_builder.build_practice_line(
            "s1", "I like apple.", zh="我喜欢苹果。",
            chunks=["I", "like", "apple", "."], accent_words=[2],
            start_time_ms=2710, end_time_ms=5610,
        )
        self.assertEqual(line["startTimeMs"], 2710)
        self.assertEqual(line["endTimeMs"], 5610)
        self.assertEqual(line["chunksJson"], ["I", "like", "apple", "."])
        self.assertEqual(line["accentWordsJson"], [2])

    def test_build_course_pack_skeleton(self):
        pack = ezword_builder.build_course_pack("pack_1", "测试课程", category_id="cat_1")
        self.assertEqual(pack["externalId"], "pack_1")
        self.assertEqual(pack["type"], "words")
        self.assertEqual(pack["categoryId"], "cat_1")
        self.assertEqual(pack["chapters"], [])


class ConfigTests(unittest.TestCase):
    def test_no_hardcoded_api_key(self):
        try:
            with patch.dict(os.environ, {}, clear=True):
                importlib.reload(config)
                self.assertEqual(config.INGEST_API_KEY, "")
        finally:
            importlib.reload(config)

    def test_api_key_from_env(self):
        try:
            with patch.dict(os.environ, {"INGEST_API_KEY": "test_key"}):
                importlib.reload(config)
                self.assertEqual(config.INGEST_API_KEY, "test_key")
        finally:
            importlib.reload(config)


class ParserTests(unittest.TestCase):
    def test_lrc_timestamp_to_ms(self):
        self.assertEqual(nce_parser.parse_lrc_timestamp_to_ms("00:18.26"), 18260)
        self.assertEqual(nce_parser.parse_lrc_timestamp_to_ms("01:02.05"), 62050)

    def test_parse_lrc_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            lrc = os.path.join(tmp, "lesson.lrc")
            with open(lrc, "w", encoding="utf-8") as handle:
                handle.write("[00:01.00]Lesson 1\n")
                handle.write("[00:02.50]First line | 第一行\n")
                handle.write("[00:05.00]Second line | 第二行\n")
            lines = nce_parser.parse_lrc_file(lrc)
            self.assertEqual(len(lines), 2)
            self.assertEqual(lines[0]["start_time_ms"], 2500)
            self.assertEqual(lines[0]["end_time_ms"], 5000)
            self.assertEqual(lines[0]["zh"], "第一行")

    def test_parse_dict_zip_file(self):
        record = {
            "headWord": "apple",
            "content": {
                "word": {
                    "content": {
                        "usphone": "ˈæpl",
                        "trans": [{"pos": "n.", "tranCn": "苹果"}],
                        "sentence": {"sentences": [{"sContent": "I like apple.", "sCn": "我喜欢苹果。"}]},
                    }
                }
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = os.path.join(tmp, "sample.zip")
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("book.json", json.dumps(record, ensure_ascii=False) + "\n")
            items = dict_parser.parse_dict_zip_file(zip_path, max_words=10)
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["word"], "apple")
            self.assertEqual(items[0]["phonetic"], "/ˈæpl/")
            self.assertEqual(items[0]["sentences"], [("I like apple.", "我喜欢苹果。")])


class NceServiceTests(unittest.TestCase):
    def test_upload_requires_explicit_api_key(self):
        with self.assertRaises(ValueError):
            nce_ingest_service.build_nce_course_tree(upload_assets=True, api_key="")

    def test_no_upload_by_default(self):
        with patch.object(nce_ingest_service, "upload_asset_file") as mock_upload:
            nce_ingest_service.build_nce_course_tree(nce_code="NCE1", max_units=1)
            mock_upload.assert_not_called()


class CliTests(unittest.TestCase):
    def test_validate_args_requires_key_for_api(self):
        args = cli.build_parser().parse_args(["--source", "dict", "--target", "api"])
        self.assertIn("INGEST_API_KEY", cli.validate_args(args))

    def test_validate_args_rejects_upload_without_api_target(self):
        args = cli.build_parser().parse_args(["--source", "nce", "--target", "json", "--upload-assets"])
        self.assertIn("--upload-assets", cli.validate_args(args))

    def test_validate_args_rejects_negative_limits(self):
        args = cli.build_parser().parse_args(["--source", "dict", "--max-words", "-1"])
        self.assertIn("--max-words", cli.validate_args(args))

    def test_offline_json_target(self):
        tree = ezword_builder.build_course_pack("cli_test", "CLI 测试课程")
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "out", "tree.json")
            with patch.object(cli, "build_course_tree", return_value=tree):
                code = cli.main(["--source", "dict", "--target", "json", "--output", out])
            self.assertEqual(code, 0)
            with open(out, encoding="utf-8") as handle:
                self.assertEqual(json.load(handle)["externalId"], "cli_test")

    def test_api_target_submits_tree(self):
        tree = ezword_builder.build_course_pack("cli_api", "CLI API 测试")
        with patch.object(cli, "build_course_tree", return_value=tree), \
             patch.object(cli, "submit_course_tree", return_value={"code": 0}) as mock_submit:
            code = cli.main(["--source", "ecdict", "--target", "api", "--api-key", "test_key"])
        self.assertEqual(code, 0)
        mock_submit.assert_called_once()
        self.assertEqual(mock_submit.call_args.args[0], tree)
        self.assertEqual(mock_submit.call_args.args[2], "test_key")

    def test_submit_course_tree_handles_business_error(self):
        fake_requests = types.ModuleType("requests")
        response = types.SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"code": 4001, "message": "无效的 API Key"},
        )
        fake_requests.post = lambda *a, **kw: response
        with patch.dict(sys.modules, {"requests": fake_requests}):
            with self.assertRaises(RuntimeError) as ctx:
                cli.submit_course_tree({"externalId": "x"}, "http://localhost:3000/api/x", "bad")
        self.assertIn("无效的 API Key", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
