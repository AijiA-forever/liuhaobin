"""知识域: 课程笔记、摘要和间隔复习卡。"""

import datetime

from study_common import (
    DATE_FORMAT,
    DATETIME_FORMAT,
    DomainError,
    analyze_text,
    connect_database,
    now_or_default,
)


class KnowledgeStore:
    def __init__(self, db_path):
        self.db_path = db_path
        with connect_database(db_path) as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS knowledge_note (
                    note_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    course TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    keywords TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS review_card (
                    card_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    note_id INTEGER NOT NULL,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    interval_days INTEGER NOT NULL DEFAULT 1,
                    next_review_at TEXT NOT NULL,
                    correct_count INTEGER NOT NULL DEFAULT 0,
                    wrong_count INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY(note_id) REFERENCES knowledge_note(note_id)
                );
                """
            )

    def add_note(self, title, content, course="", now=None):
        name = (title or "").strip()
        text = (content or "").strip()
        if not name or not text:
            raise DomainError("笔记标题和内容不能为空")
        summary, keywords, sentences = analyze_text(text)
        with connect_database(self.db_path) as connection:
            cursor = connection.execute(
                "INSERT INTO knowledge_note"
                "(title, course, content, summary, keywords, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    name,
                    (course or "").strip(),
                    text,
                    summary,
                    "、".join(keywords),
                    now_or_default(now).strftime(DATETIME_FORMAT),
                ),
            )
            note_id = cursor.lastrowid
            due_day = now_or_default(now).strftime(DATE_FORMAT)
            for question, answer in build_review_cards(keywords, sentences):
                connection.execute(
                    "INSERT INTO review_card"
                    "(note_id, question, answer, next_review_at) VALUES (?, ?, ?, ?)",
                    (note_id, question, answer, due_day),
                )
        return self.get_note(note_id)

    def get_note(self, note_id):
        with connect_database(self.db_path) as connection:
            row = connection.execute(
                "SELECT * FROM knowledge_note WHERE note_id = ?", (int(note_id),)
            ).fetchone()
        return dict(row) if row else None

    def list_notes(self):
        with connect_database(self.db_path) as connection:
            rows = connection.execute(
                "SELECT * FROM knowledge_note ORDER BY note_id DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def due_cards(self, day=None):
        target = day or datetime.date.today().strftime(DATE_FORMAT)
        with connect_database(self.db_path) as connection:
            rows = connection.execute(
                "SELECT rc.*, kn.title AS note_title, kn.course "
                "FROM review_card rc JOIN knowledge_note kn "
                "ON kn.note_id = rc.note_id "
                "WHERE rc.next_review_at <= ? "
                "ORDER BY rc.next_review_at, rc.card_id",
                (target,),
            ).fetchall()
        return [dict(row) for row in rows]

    def answer_card(self, card_id, correct, now=None):
        current = now_or_default(now)
        with connect_database(self.db_path) as connection:
            row = connection.execute(
                "SELECT * FROM review_card WHERE card_id = ?", (int(card_id),)
            ).fetchone()
            if row is None:
                return None
            if correct:
                sequence = (1, 3, 7, 14, 30, 60)
                current_interval = int(row["interval_days"])
                index = (
                    sequence.index(current_interval)
                    if current_interval in sequence
                    else 0
                )
                next_interval = sequence[min(index + 1, len(sequence) - 1)]
                connection.execute(
                    "UPDATE review_card SET interval_days = ?, next_review_at = ?, "
                    "correct_count = correct_count + 1 WHERE card_id = ?",
                    (
                        next_interval,
                        (current.date() + datetime.timedelta(days=next_interval)).strftime(
                            DATE_FORMAT
                        ),
                        int(card_id),
                    ),
                )
            else:
                connection.execute(
                    "UPDATE review_card SET interval_days = 1, next_review_at = ?, "
                    "wrong_count = wrong_count + 1 WHERE card_id = ?",
                    (
                        (current.date() + datetime.timedelta(days=1)).strftime(
                            DATE_FORMAT
                        ),
                        int(card_id),
                    ),
                )
            updated = connection.execute(
                "SELECT * FROM review_card WHERE card_id = ?", (int(card_id),)
            ).fetchone()
        return dict(updated)


def build_review_cards(keywords, sentences):
    cards = []
    for keyword in keywords[:3]:
        source = next((sentence for sentence in sentences if keyword in sentence), "")
        question = source.replace(keyword, "____", 1) if source else "请解释：{}".format(keyword)
        cards.append((question, keyword))
    return cards
