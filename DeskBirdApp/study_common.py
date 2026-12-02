"""学习功能共享的数据库连接和文本分析工具。"""

import datetime
import os
import re
import sqlite3


DATETIME_FORMAT = "%Y-%m-%d %H:%M"
DATE_FORMAT = "%Y-%m-%d"


class DomainError(ValueError):
    """用户可以修正的学习域输入错误。"""


STOP_WORDS = {
    "我们",
    "你们",
    "他们",
    "以及",
    "通过",
    "可以",
    "进行",
    "一个",
    "这个",
    "这些",
    "由于",
    "因此",
    "其中",
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
}


def connect_database(db_path):
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


def ensure_columns(connection, table, definitions):
    """为已有 SQLite 数据库补充新增列，保留用户现有数据。"""
    existing = {
        row["name"] for row in connection.execute("PRAGMA table_info({})".format(table))
    }
    for name, definition in definitions:
        if name not in existing:
            connection.execute(
                "ALTER TABLE {} ADD COLUMN {} {}".format(table, name, definition)
            )


def now_or_default(value):
    return value or datetime.datetime.now()


def split_sentences(text):
    return [
        part.strip()
        for part in re.split(r"(?<=[。！？.!?])\s*|\n+", text or "")
        if part.strip()
    ]


def extract_keywords(text, limit=8):
    tokens = re.findall(
        r"[\u4e00-\u9fff]{2,8}|[A-Za-z][A-Za-z0-9_+-]{2,}", text or ""
    )
    counts = {}
    for token in tokens:
        lowered = token.lower()
        if lowered in STOP_WORDS or len(token) < 2:
            continue
        counts[token] = counts.get(token, 0) + 1
    return [
        token
        for token, _count in sorted(
            counts.items(), key=lambda item: (-item[1], item[0])
        )[:limit]
    ]


def analyze_text(text):
    sentences = split_sentences(text)
    keywords = extract_keywords(text)
    if not sentences:
        return "", keywords, []
    scores = []
    for index, sentence in enumerate(sentences):
        score = sum(sentence.count(keyword) for keyword in keywords)
        scores.append((score, -index, sentence))
    summary = " ".join(
        sentence for _score, _index, sentence in sorted(scores, reverse=True)[:3]
    )
    return summary, keywords, sentences
