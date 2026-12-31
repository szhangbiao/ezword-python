#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""ezword-python 核心构建、解析、服务与 CLI 单元测试

约束：
- 仅依赖标准库与本项目模块，不发起任何网络请求（requests 用桩模块注入）；
- 不读写 data/examples/ 与 db/，所有落盘都发生在 tempfile 临时目录；
- 不覆盖 text_to_chunks（该能力暂未接入服务层）。
"""

import json
import os
import sqlite3
import sys
import tempfile
import types
import unittest
import zipfile
from unittest.mock import patch

# 保证从任意工作目录运行都能导入项目根模块
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import main as cli
from src import config
from src.parsers import dict_parser, ecdict_parser, ireader_parser
from src.services import (
    dict_ingest_service,
    dictionary_db_builder,
    ecdict_ingest_service,
    ingest_client,
)
from src.transformers import ezword_builder


def make_fake_requests(payload=None, raise_exc=None):
    """构造一个假的 requests 模块，用于验证提交客户端的校验分支"""
    fake = types.ModuleType("requests")

    class _Response:
        status_code = 200
        text = "stub"

        def raise_for_status(self):
            if raise_exc is not None:
                raise raise_exc

        def json(self):
            return payload if payload is not None else {"code": 0, "message": "ok"}

    fake.post = lambda *args, **kwargs: _Response()
    return fake


class BuilderTests(unittest.TestCase):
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
            start_time=2.71, end_time=5.61,
        )
        self.assertEqual(line["startTime"], 2.71)
        self.assertEqual(line["endTime"], 5.61)
        self.assertEqual(line["chunksJson"], ["I", "like", "apple", "."])
        self.assertEqual(line["accentWordsJson"], [2])

    def test_build_practice_line_with_source(self):
        line = ezword_builder.build_practice_line(
            "s2", "Our flight was cancelled.", zh="我们的航班取消了。",
            source={"level": "CET4", "year": "2017.12", "type": "阅读理解", "paper": "第一套"},
        )
        self.assertEqual(
            line["sourceJson"],
            {"level": "CET4", "year": "2017.12", "type": "阅读理解", "paper": "第一套"},
        )
        # 空值字段不写入
        line2 = ezword_builder.build_practice_line("s3", "hello", source={"level": "", "year": None})
        self.assertNotIn("sourceJson", line2)

    def test_build_course_pack_skeleton(self):
        pack = ezword_builder.build_course_pack("pack_1", "测试课程", category_id="cat_1")
        self.assertEqual(pack["externalId"], "pack_1")
        self.assertEqual(pack["type"], "words")
        self.assertEqual(pack["categoryId"], "cat_1")
        self.assertEqual(pack["chapters"], [])

    def test_build_course_pack_cover_asset_id(self):
        pack = ezword_builder.build_course_pack("pack_2", "测试课程", cover_asset_id="asset_9")
        self.assertEqual(pack["coverAssetId"], "asset_9")
        # 未提供时不产生空 key
        pack2 = ezword_builder.build_course_pack("pack_3", "测试课程")
        self.assertNotIn("coverAssetId", pack2)

    def test_download_cover_image_rejects_empty_url(self):
        with self.assertRaises(ValueError):
            dict_ingest_service.download_cover_image("")


class ConfigTests(unittest.TestCase):
    def test_read_env_file_syntax(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, ".env")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("# 注释\n\n")
                handle.write("export INGEST_API_URL=\"http://127.0.0.1:8080/api\"\n")
                handle.write("INGEST_API_KEY='file_key'\n")
                handle.write("NOT_A_PAIR\n")
            values = config._read_env_file(path)
        self.assertEqual(values["INGEST_API_URL"], "http://127.0.0.1:8080/api")
        self.assertEqual(values["INGEST_API_KEY"], "file_key")
        self.assertNotIn("NOT_A_PAIR", values)

    def test_missing_env_file_returns_empty(self):
        self.assertEqual(config._read_env_file("/nonexistent/.env"), {})

    def test_get_env_priority(self):
        # 进程环境变量 > .env > 默认值
        with patch.dict(os.environ, {}, clear=True), \
             patch.object(config, "_ENV_FILE_VALUES", {}):
            self.assertEqual(config.get_env("INGEST_API_KEY"), "")
            self.assertEqual(config.get_env("INGEST_API_KEY", "fallback"), "fallback")
        with patch.dict(os.environ, {}, clear=True), \
             patch.object(config, "_ENV_FILE_VALUES", {"INGEST_API_KEY": "file_key"}):
            self.assertEqual(config.get_env("INGEST_API_KEY"), "file_key")
        with patch.dict(os.environ, {"INGEST_API_KEY": "env_key"}), \
             patch.object(config, "_ENV_FILE_VALUES", {"INGEST_API_KEY": "file_key"}):
            self.assertEqual(config.get_env("INGEST_API_KEY"), "env_key")


class ParserTests(unittest.TestCase):
    def test_resolve_ireader_cover_paths(self):
        # 译林/英音为 cover.*，美音为 {目录名}.jpg；本地资源齐全时 14/14 命中
        for sub, expect_suffix in [
            ("3A", "cover.png"), ("4B", "cover.jpeg"), ("85/NCE1", "cover.jpg"), ("NCE1", "NCE1.jpg"),
        ]:
            path = ireader_parser.resolve_ireader_cover_path(sub)
            if not os.path.exists(os.path.join("sources", "iReader", "resources", sub)):
                self.skipTest("本地缺少 iReader 资源")
            self.assertIsNotNone(path, f"{sub} 应能定位到封面")
            self.assertTrue(path.replace("\\", "/").endswith(expect_suffix), f"{sub} -> {path}")
        self.assertIsNone(ireader_parser.resolve_ireader_cover_path("不存在的资源"))

    def test_lrc_timestamp_to_ms(self):
        self.assertEqual(ireader_parser.parse_lrc_timestamp_to_ms("00:18.26"), 18260)
        self.assertEqual(ireader_parser.parse_lrc_timestamp_to_ms("01:02.05"), 62050)

    def test_parse_lrc_file_returns_dict_and_drops_title_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            lrc = os.path.join(tmp, "lesson.lrc")
            with open(lrc, "w", encoding="utf-8") as handle:
                handle.write("[ti:Unit 1 Cartoon Time]\n")
                handle.write("[00:01.00]Unit 1 Hello!\n")
                handle.write("[00:02.50]First line | 第一行\n")
                handle.write("[00:05.00]Second line | 第二行\n")
            parsed = ireader_parser.parse_lrc_file(lrc)

        self.assertIsInstance(parsed, dict)
        self.assertEqual(parsed["unit_title"], "Unit 1 Hello!")
        self.assertEqual(len(parsed["lines"]), 2)
        self.assertEqual(parsed["lines"][0]["start_time_ms"], 2500)
        self.assertEqual(parsed["lines"][0]["end_time_ms"], 5000)
        self.assertEqual(parsed["lines"][0]["zh"], "第一行")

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
        self.assertEqual(items[0]["pos"], "n.")
        self.assertEqual(items[0]["meaning"], "苹果")
        self.assertEqual(
            items[0]["senses"],
            [{"pos": "n.", "meaning": "苹果", "meaningEn": ""}],
        )

    def test_parse_dict_zip_multi_pos_and_cleaning(self):
        # 多词性：pos 与 meaning 必须同源；释义需清洗前导空格与半角分隔符
        record = {
            "headWord": "explosive",
            "content": {
                "word": {
                    "content": {
                        "trans": [
                            {"pos": "adj", "tranCn": " 爆炸的; 极易引起争论的", "tranOther": " able to explode"},
                            {"pos": "n", "tranCn": "炸药"},
                        ],
                    }
                }
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = os.path.join(tmp, "multi.zip")
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("book.json", json.dumps(record, ensure_ascii=False) + "\n")
            items = dict_parser.parse_dict_zip_file(zip_path, max_words=10)

        item = items[0]
        self.assertEqual(item["pos"], "adj")
        self.assertEqual(item["meaning"], "adj. 爆炸的；极易引起争论的；n. 炸药")
        self.assertEqual(len(item["senses"]), 2)
        self.assertEqual(item["senses"][1], {"pos": "n", "meaning": "炸药", "meaningEn": ""})
        self.assertEqual(item["senses"][0]["meaningEn"], "able to explode")

    def test_extract_word_extra_field_mapping(self):
        # 源结构反直觉处：syno 用 hwds[].w、relWord 用 hwd、exam 答案嵌在 answer 里、
        # choices 用 choiceIndex、wordRank 在词条顶层
        inner_c = {
            "phrase": {"phrases": [{"pContent": "cancel out", "pCn": " 取消；抵销"}]},
            "syno": {"synos": [{"pos": "vt", "tran": "取消", "hwds": [{"w": "recall"}, {"w": "call it off"}]}]},
            "relWord": {"rels": [{"pos": "n", "words": [{"hwd": "cancellation", "tran": "取消；删除"}]}]},
            "antos": {"anto": [{"hwd": "reclaim"}]},
            "remMethod": {"val": " im + ped(脚) → 拦住脚 → 妨碍"},
            "picture": "http://example.com/a.png",
            "usspeech": "impede&type=2",
            "star": 3,
            "exam": [{
                "question": "we have to ___ it.",
                "answer": {"rightIndex": 4, "explain": "cancel order"},
                "examType": 1,
                "choices": [{"choiceIndex": 1, "choice": "postpone"}, {"choiceIndex": 4, "choice": "cancel"}],
            }],
            "realExamSentence": {"sentences": [{
                "sContent": "...it was cancelled...",
                "sourceInfo": {"paper": "第一套", "level": "CET4", "year": "2017.12", "type": "阅读理解"},
            }]},
        }
        extra, real = dict_parser.extract_word_extra({"wordRank": 12}, inner_c)

        self.assertEqual(extra["phrases"], [{"en": "cancel out", "zh": "取消；抵销"}])
        self.assertEqual(extra["synos"], [{"pos": "vt", "tran": "取消", "words": ["recall", "call it off"]}])
        self.assertEqual(extra["rels"], [{"pos": "n", "words": [{"word": "cancellation", "tran": "取消；删除"}]}])
        self.assertEqual(extra["antos"], ["reclaim"])
        self.assertEqual(extra["remMethod"], "im + ped(脚) → 拦住脚 → 妨碍")
        self.assertEqual(extra["picture"], "http://example.com/a.png")
        self.assertEqual(extra["wordRank"], 12)
        self.assertEqual(extra["star"], 3)
        self.assertEqual(
            extra["exams"],
            [{"question": "we have to ___ it.",
              "choices": [{"index": 1, "choice": "postpone"}, {"index": 4, "choice": "cancel"}],
              "rightIndex": 4, "explain": "cancel order", "examType": 1}],
        )
        self.assertEqual(real[0]["en"], "...it was cancelled...")
        self.assertEqual(real[0]["source"], {"level": "CET4", "year": "2017.12", "type": "阅读理解", "paper": "第一套"})

    def test_extract_word_extra_absent_fields(self):
        extra, real = dict_parser.extract_word_extra({}, {})
        self.assertEqual(extra, {})
        self.assertEqual(real, [])

    def test_ecdict_csv_name_is_explicit(self):
        self.assertEqual(ecdict_parser.ECDICT_CSV_NAME, "ecdict.csv")
        with self.assertRaises(FileNotFoundError):
            ecdict_parser.resolve_ecdict_csv("definitely_not_exist.csv")


class DictServiceTests(unittest.TestCase):
    def test_unknown_book_zip_raises_instead_of_fallback(self):
        # 目录缺失时抛 FileNotFoundError，目录存在但找不到时抛 ValueError；两者都不允许静默回退
        with self.assertRaises((ValueError, FileNotFoundError)):
            dict_ingest_service.build_dict_wordbook_tree(book_zip_name="不存在的词书.zip")

    def test_word_example_removed_and_all_sentences_in_lines(self):
        # 词条不再携带 example/exampleZh，例句全部进入练习句（2026-12-31 契约变更）
        catalog = dict_ingest_service.get_dict_book_catalog()
        if not catalog:
            self.skipTest("本地缺少 sources/dict 词书数据")
        cet4 = next((c for c in catalog if "CET4_3" in c["zip_name"]), None)
        if not cet4:
            self.skipTest("本地缺少 CET4_3 词书 ZIP")
        tree = dict_ingest_service.build_dict_wordbook_tree(
            book_zip_name=cet4["zip_name"], max_words=10
        )
        words = [w for ch in tree["chapters"] for le in ch["lessons"] for w in le["words"]]
        lines = [l for ch in tree["chapters"] for le in ch["lessons"] for l in le["lines"]]
        for w in words:
            self.assertNotIn("example", w)
            self.assertNotIn("exampleZh", w)
        # 例句仍全部进入练习句（s_M 后缀），未被丢弃
        s_lines = [l for l in lines if "/s_" in l["externalId"]]
        self.assertGreater(len(s_lines), 0)
        # 与解析器产出的例句总数一致
        from src.parsers.dict_parser import parse_dict_zip_file
        raw = parse_dict_zip_file(cet4["zip_path"], max_words=10)
        self.assertEqual(len(s_lines), sum(len(i["sentences"]) for i in raw))

    def test_tree_accepts_cover_asset_id(self):
        # cover_asset_id 透传到课程包顶层 coverAssetId（仅在线上传路径产生，离线构建不携带）
        catalog = dict_ingest_service.get_dict_book_catalog()
        if not catalog:
            self.skipTest("本地缺少 sources/dict 词书数据")
        cet4 = next((c for c in catalog if "CET4_3" in c["zip_name"]), None)
        if not cet4:
            self.skipTest("本地缺少 CET4_3 词书 ZIP")
        tree = dict_ingest_service.build_dict_wordbook_tree(
            book_zip_name=cet4["zip_name"], max_words=5, cover_asset_id="asset_test"
        )
        self.assertEqual(tree["coverAssetId"], "asset_test")

    def test_catalog_external_id_rule(self):
        catalog = dict_ingest_service.get_dict_book_catalog()
        if not catalog:
            self.skipTest("本地缺少 sources/dict/bookLists.txt")
        ids = [item["external_id"] for item in catalog]
        self.assertEqual(len(ids), len(set(ids)), "词书 externalId 必须唯一")
        for item in catalog:
            self.assertEqual(item["external_id"], "dict_" + item["id"].lower().replace("_", ""))

    def test_batch_build_isolates_failures(self):
        catalog = [{"zip_name": "a.zip", "title": "A"}, {"zip_name": "b.zip", "title": "B"}]
        ok_tree = ezword_builder.build_course_pack("dict_a", "A")

        def fake_build(book_zip_name=None, max_words=40):
            if book_zip_name == "b.zip":
                raise ValueError("模拟失败")
            return ok_tree

        with patch.object(dict_ingest_service, "get_dict_book_catalog", return_value=catalog), \
             patch.object(dict_ingest_service, "build_dict_wordbook_tree", side_effect=fake_build):
            results = dict_ingest_service.build_all_dict_wordbook_trees(max_words=3)

        self.assertEqual(len(results), 2)
        self.assertIsNone(results[0]["error"])
        self.assertIsNotNone(results[1]["error"])


class IngestClientTests(unittest.TestCase):
    def test_requires_api_key(self):
        with self.assertRaises(ValueError):
            ingest_client.post_course_tree({"externalId": "x"}, "http://localhost/api", "")

    def test_success(self):
        with patch.dict(sys.modules, {"requests": make_fake_requests()}):
            payload = ingest_client.post_course_tree({"externalId": "x"}, "http://localhost/api", "k")
        self.assertEqual(payload["code"], 0)

    def test_business_error_raises(self):
        fake = make_fake_requests(payload={"code": 4001, "message": "无效的 API Key"})
        with patch.dict(sys.modules, {"requests": fake}):
            with self.assertRaises(RuntimeError) as ctx:
                ingest_client.post_course_tree({"externalId": "x"}, "http://localhost/api", "bad")
        self.assertIn("无效的 API Key", str(ctx.exception))

    def test_http_error_raises(self):
        fake = make_fake_requests(raise_exc=RuntimeError("500 Server Error"))
        with patch.dict(sys.modules, {"requests": fake}):
            with self.assertRaises(RuntimeError) as ctx:
                ingest_client.post_course_tree({"externalId": "x"}, "http://localhost/api", "k")
        self.assertIn("Ingest API 请求失败", str(ctx.exception))

    def test_missing_requests_dependency(self):
        real_import = __builtins__["__import__"] if isinstance(__builtins__, dict) else __builtins__.__import__

        def guarded_import(name, *args, **kwargs):
            if name == "requests":
                raise ImportError("no requests")
            return real_import(name, *args, **kwargs)

        with patch.dict(sys.modules, {}, clear=False):
            sys.modules.pop("requests", None)
            with patch("builtins.__import__", side_effect=guarded_import):
                with self.assertRaises(RuntimeError) as ctx:
                    ingest_client.post_course_tree({"externalId": "x"}, "http://localhost/api", "k")
        self.assertIn("pip install -r requirements.txt", str(ctx.exception))


class DictionaryDbBuilderTests(unittest.TestCase):
    def test_failure_keeps_existing_databases(self):
        with tempfile.TemporaryDirectory() as tmp:
            master = os.path.join(tmp, "m.db")
            core = os.path.join(tmp, "c.db")
            for path in (master, core):
                conn = sqlite3.connect(path)
                conn.execute("create table dictionary(word text)")
                conn.execute("insert into dictionary values ('keep')")
                conn.commit()
                conn.close()
            before = {p: os.path.getsize(p) for p in (master, core)}

            def boom(*args, **kwargs):
                raise FileNotFoundError("未找到 ECDICT CSV 文件")
                yield  # pragma: no cover - 生成器占位

            with patch.object(dictionary_db_builder, "DB_DIR", tmp), \
                 patch.object(dictionary_db_builder, "ECDICT_MASTER_DB_PATH", master), \
                 patch.object(dictionary_db_builder, "ECDICT_CORE_DB_PATH", core), \
                 patch.object(dictionary_db_builder, "parse_ecdict_csv", boom):
                with self.assertRaises(RuntimeError):
                    dictionary_db_builder.build_standalone_dictionaries()

            after = {p: os.path.getsize(p) for p in (master, core)}
            self.assertEqual(before, after, "失败时不得破坏既有查词库")
            self.assertEqual(
                [f for f in os.listdir(tmp) if f.endswith(".building")], [],
                "失败后不应残留临时库",
            )
            conn = sqlite3.connect(master)
            self.assertEqual(conn.execute("select count(*) from dictionary").fetchone()[0], 1)
            conn.close()

    def test_success_replaces_databases(self):
        rows = [
            {
                "word": f"w{i}", "phonetic": "p", "definition": "d", "translation": "t",
                "pos": "n", "collins": "3" if i % 2 == 0 else "", "oxford": "1" if i % 3 == 0 else "",
                "tag": "", "bnc": "", "frq": str(i), "exchange": "",
            }
            for i in range(10)
        ]
        with tempfile.TemporaryDirectory() as tmp:
            master = os.path.join(tmp, "m.db")
            core = os.path.join(tmp, "c.db")
            with patch.object(dictionary_db_builder, "DB_DIR", tmp), \
                 patch.object(dictionary_db_builder, "ECDICT_MASTER_DB_PATH", master), \
                 patch.object(dictionary_db_builder, "ECDICT_CORE_DB_PATH", core), \
                 patch.object(dictionary_db_builder, "parse_ecdict_csv", lambda *a, **k: iter(rows)):
                dictionary_db_builder.build_standalone_dictionaries()

            conn = sqlite3.connect(master)
            self.assertEqual(conn.execute("select count(*) from dictionary").fetchone()[0], 10)
            conn.close()
            self.assertEqual([f for f in os.listdir(tmp) if f.endswith(".building")], [])


class EcdictServiceTests(unittest.TestCase):
    def test_phonetic_slashes_are_normalized(self):
        # 库内少数词条 phonetic 自带斜杠，查询层需先剥离再统一包裹
        conn_rows = [("inventories", "/ˈɪnvəntri/", "清单", "n.", "1", "1", "100")]
        with patch("sqlite3.connect") as mock_connect, \
             patch.object(ecdict_ingest_service.os.path, "exists", return_value=True):
            mock_connect.return_value.cursor.return_value.fetchall.return_value = conn_rows
            result = ecdict_ingest_service.query_words_by_sql("select 1")

        self.assertEqual(result[0]["phonetic"], "/ˈɪnvəntri/")

    def test_empty_result_raises(self):
        with patch.object(ecdict_ingest_service, "query_words_by_sql", return_value=[]):
            with self.assertRaises(RuntimeError):
                ecdict_ingest_service.build_progressive_course_trees()


class CliTests(unittest.TestCase):
    def test_validate_args_requires_key_for_api(self):
        args = cli.build_parser().parse_args(["--source", "dict", "--target", "api", "--api-key", ""])
        self.assertIn("INGEST_API_KEY", cli.validate_args(args))

    def test_validate_args_rejects_upload_without_api_target(self):
        args = cli.build_parser().parse_args(["--source", "nce", "--target", "json", "--upload-assets"])
        self.assertIn("--upload-assets", cli.validate_args(args))

    def test_validate_args_rejects_non_positive_limits(self):
        for flag in ("--max-words", "--max-units", "--max-courses"):
            args = cli.build_parser().parse_args(["--source", "dict", flag, "0"])
            self.assertIn(flag, cli.validate_args(args))

    def test_validate_args_ecdict_db_rejects_output_params(self):
        for extra in (["--target", "api"], ["--output", "/tmp/x"], ["--max-words", "5"]):
            args = cli.build_parser().parse_args(["--source", "ecdict-db"] + extra)
            self.assertIsNotNone(cli.validate_args(args))

    def test_validate_args_all_books_rules(self):
        self.assertIsNotNone(cli.validate_args(
            cli.build_parser().parse_args(["--source", "xingrong", "--all-books"])))
        self.assertIsNotNone(cli.validate_args(
            cli.build_parser().parse_args(["--source", "dict", "--max-books", "3"])))
        self.assertIsNotNone(cli.validate_args(
            cli.build_parser().parse_args(["--source", "dict", "--all-books", "--book-zip", "a.zip"])))
        self.assertIsNotNone(cli.validate_args(
            cli.build_parser().parse_args(["--source", "dict", "--all-books", "--max-books", "0"])))
        self.assertIsNone(cli.validate_args(
            cli.build_parser().parse_args(["--source", "dict", "--all-books", "--max-books", "2"])))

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
            code = cli.main(["--source", "dict", "--target", "api", "--api-key", "test_key"])
        self.assertEqual(code, 0)
        mock_submit.assert_called_once()
        self.assertEqual(mock_submit.call_args.args[0], tree)
        self.assertEqual(mock_submit.call_args.args[2], "test_key")

    def test_nce_api_target_uses_service_entry(self):
        with patch.object(cli.ireader_ingest_service, "ingest_ireader_course", return_value={"code": 0}) as mock_ingest:
            code = cli.main(["--source", "nce", "--nce-code", "NCE1", "--target", "api", "--api-key", "k"])
        self.assertEqual(code, 0)
        mock_ingest.assert_called_once()
        self.assertEqual(mock_ingest.call_args.kwargs["course_ext_id"], "nce1")

    def test_ecdict_respects_target_and_limits(self):
        trees = [
            ezword_builder.build_course_pack("oxf_basic", "牛津基础"),
            ezword_builder.build_course_pack("col_basic", "柯林斯基础"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(cli.ecdict_ingest_service, "build_progressive_course_trees", return_value=trees) as mock_build, \
                 patch.object(cli, "submit_course_tree", return_value={"code": 0}) as mock_submit:
                code = cli.main(["--source", "ecdict", "--target", "api", "--api-key", "k", "--max-words", "30"])
            self.assertEqual(code, 0)
            self.assertEqual(mock_build.call_args.kwargs["max_words"], 30)
            self.assertEqual(mock_submit.call_count, 2)

            with patch.object(cli.ecdict_ingest_service, "build_progressive_course_trees", return_value=trees):
                code = cli.main(["--source", "ecdict", "--target", "json", "--output", tmp])
            self.assertEqual(code, 0)
            self.assertEqual(sorted(os.listdir(tmp)), ["col_basic.json", "oxf_basic.json"])

    def test_all_books_reports_failures(self):
        results = [
            {"meta": {"zip_name": "a.zip", "title": "A"}, "tree": ezword_builder.build_course_pack("dict_a", "A"), "error": None},
            {"meta": {"zip_name": "b.zip", "title": "B"}, "tree": None, "error": "模拟失败"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(cli.dict_ingest_service, "build_all_dict_wordbook_trees", return_value=results):
                code = cli.main(["--source", "dict", "--all-books", "--output", tmp])
            self.assertEqual(code, 1)
            self.assertEqual(os.listdir(tmp), ["dict_a.json"])


if __name__ == "__main__":
    unittest.main()
