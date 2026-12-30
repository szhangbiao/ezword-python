#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - Sample Extractor for Sources Analysis
从 sources/ 下的 6 大数据源提取典型样本，分析各源的数据结构特征。
"""

import os
import zipfile
import json
import csv

SOURCES_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources")
OUTPUT_SAMPLE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "docs", "data_sources_samples.json")

def extract_dict_sample():
    """1. 采样 sources/dict (kajweb/dict)"""
    dict_book_dir = os.path.join(SOURCES_DIR, "dict", "book")
    if not os.path.exists(dict_book_dir):
        return None

    zips = [f for f in os.listdir(dict_book_dir) if f.endswith('.zip')]
    if not zips:
        return None

    sample_zip = os.path.join(dict_book_dir, zips[0])
    sample_data = []
    with zipfile.ZipFile(sample_zip, 'r') as z:
        jsons = [f for f in z.namelist() if f.endswith('.json')]
        if jsons:
            with z.open(jsons[0]) as jf:
                count = 0
                for line in jf:
                    l = line.decode('utf-8').strip()
                    if l:
                        try:
                            sample_data.append(json.loads(l))
                            count += 1
                            if count >= 2:
                                break
                        except Exception:
                            pass
    return {
        "source_name": "dict (kajweb/dict)",
        "sample_file": zips[0],
        "file_type": "ZIP containing JSON Lines",
        "sample_records": sample_data
    }

def extract_dictionary_data_sample():
    """2. 采样 sources/DictionaryData"""
    dd_dir = os.path.join(SOURCES_DIR, "DictionaryData")
    word_csv = os.path.join(dd_dir, "word.csv")
    book_csv = os.path.join(dd_dir, "book.csv")

    word_samples = []
    book_samples = []

    if os.path.exists(word_csv):
        with open(word_csv, 'r', encoding='utf-8', errors='ignore') as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                word_samples.append(row)
                if i >= 1:
                    break

    if os.path.exists(book_csv):
        with open(book_csv, 'r', encoding='utf-8', errors='ignore') as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                book_samples.append(row)
                if i >= 1:
                    break

    return {
        "source_name": "DictionaryData",
        "file_type": "CSV (word.csv, book.csv)",
        "sample_books": book_samples,
        "sample_words": word_samples
    }

def extract_ecdict_sample():
    """3. 采样 sources/ECDICT"""
    ecdict_dir = os.path.join(SOURCES_DIR, "ECDICT")
    csv_file = None
    for f in os.listdir(ecdict_dir):
        if f.endswith('.csv'):
            csv_file = os.path.join(ecdict_dir, f)
            break

    samples = []
    if csv_file and os.path.exists(csv_file):
        with open(csv_file, 'r', encoding='utf-8', errors='ignore') as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                samples.append(row)
                if i >= 2:
                    break
    return {
        "source_name": "ECDICT",
        "file_type": "CSV",
        "sample_records": samples
    }

def extract_xingrong_sample():
    """4. 采样 sources/xingrong-courses"""
    xr_dir = os.path.join(SOURCES_DIR, "xingrong-courses", "src")
    add_course_ts = os.path.join(xr_dir, "addCourse.ts")
    seed_ts = os.path.join(xr_dir, "seed.ts")

    snippet = ""
    target_file = seed_ts if os.path.exists(seed_ts) else add_course_ts
    if os.path.exists(target_file):
        with open(target_file, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
            snippet = "".join(lines[:40])

    return {
        "source_name": "xingrong-courses",
        "file_type": "TypeScript / PDF Parser Code",
        "code_snippet": snippet
    }

def run_all_samplers():
    all_samples = {
        "dict": extract_dict_sample(),
        "DictionaryData": extract_dictionary_data_sample(),
        "ECDICT": extract_ecdict_sample(),
        "xingrong-courses": extract_xingrong_sample()
    }

    os.makedirs(os.path.dirname(OUTPUT_SAMPLE_PATH), exist_ok=True)
    with open(OUTPUT_SAMPLE_PATH, 'w', encoding='utf-8') as f:
        json.dump(all_samples, f, ensure_ascii=False, indent=2)

    print(f"[Success] 已从 sources/ 提取全部代表性数据样本至: {OUTPUT_SAMPLE_PATH}")

if __name__ == "__main__":
    run_all_samplers()
