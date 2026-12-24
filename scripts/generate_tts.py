#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ezword-python - Sentence TTS Audio Generation Script
阶段二：使用 edge-tts 批量生成例句/短语语音文件
"""

import asyncio
import os
import sqlite3
import edge_tts

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "db", "ezword.db")
AUDIO_OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "audio")

# 推荐的英语自然发音人 (Aria: 美音女声, Guy: 美音男声, Sonia: 英音女声)
VOICE_US = "en-US-AriaNeural"
VOICE_UK = "en-GB-SoniaNeural"

async def text_to_speech(text: str, output_filename: str, voice: str = VOICE_US, silence_ms: int = 300) -> None:
    """将文本转换为语音，并在头部自动拼接指定毫秒数的静音，解决首单词吃音问题，保存为 MP3 文件"""
    os.makedirs(AUDIO_OUTPUT_DIR, exist_ok=True)
    output_path = os.path.join(AUDIO_OUTPUT_DIR, output_filename)

    # 1. 使用 edge-tts 生成原始音频
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_path)

    # 2. 使用 pydub 在头部添加静音以防止播放器首字吃音
    try:
        from pydub import AudioSegment
        sound = AudioSegment.from_mp3(output_path)
        silence = AudioSegment.silent(duration=silence_ms)
        padded_sound = silence + sound
        padded_sound.export(output_path, format="mp3")
        print(f"[TTS Success] 已生成带 {silence_ms}ms 前置静音的音频: {output_path}")
    except ImportError:
        print(f"[TTS Warning] pydub 未安装，生成的音频未加静音。提示: pip install pydub (且需安装 ffmpeg)")
    except Exception as e:
        print(f"[TTS Warning] 添加前置静音失败: {e}，保留原始音频")

def generate_sample_sentences_audio() -> None:
    """示例：为测试句子生成 TTS 音频"""
    sample_sentences = [
        ("An apple a day keeps the doctor away.", "sentence_apple_1.mp3"),
        ("Actions speak louder than words.", "sentence_action_1.mp3"),
        ("Practice makes perfect.", "sentence_practice_1.mp3")
    ]

    print("[Info] 开始批量生成句子 TTS 音频...")

    async def main():
        for text, filename in sample_sentences:
            await text_to_speech(text, filename, voice=VOICE_US)

    asyncio.run(main())
    print("[Info] 所有示例句子音频生成完毕！")

if __name__ == "__main__":
    print("[Tip] 运行前请确保已安装依赖: pip install edge-tts pydub (注: pydub 需系统安装 ffmpeg)")
    generate_sample_sentences_audio()
