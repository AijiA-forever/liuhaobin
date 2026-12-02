"""知识域: 课程笔记、摘要和间隔复习卡。"""

import datetime

from study_common import (
    DATE_FORMAT,
    DATETIME_FORMAT,
    DomainError,
    analyze_text,
    connect_database,
    ensure_columns,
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
                    focus_points TEXT NOT NULL DEFAULT '',
                    optional_points TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS review_card (
                    card_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    note_id INTEGER NOT NULL,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    importance TEXT NOT NULL DEFAULT 'medium',
                    importance_reason TEXT NOT NULL DEFAULT '',
                    interval_days INTEGER NOT NULL DEFAULT 1,
                    next_review_at TEXT NOT NULL,
                    correct_count INTEGER NOT NULL DEFAULT 0,
                    wrong_count INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY(note_id) REFERENCES knowledge_note(note_id)
                );
                CREATE TABLE IF NOT EXISTS mistake (
                    mistake_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    course TEXT NOT NULL DEFAULT '',
                    topic TEXT NOT NULL,
                    question TEXT NOT NULL,
                    my_answer TEXT NOT NULL DEFAULT '',
                    correct_answer TEXT NOT NULL,
                    explanation TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            ensure_columns(
                connection,
                "knowledge_note",
                (
                    ("focus_points", "TEXT NOT NULL DEFAULT ''"),
                    ("optional_points", "TEXT NOT NULL DEFAULT ''"),
                ),
            )
            ensure_columns(
                connection,
                "review_card",
                (
                    ("importance", "TEXT NOT NULL DEFAULT 'medium'"),
                    ("importance_reason", "TEXT NOT NULL DEFAULT ''"),
                ),
            )

    def add_note(self, title, content, course="", now=None, analysis=None):
        name = (title or "").strip()
        text = (content or "").strip()
        if not name or not text:
            raise DomainError("笔记标题和内容不能为空")
        summary, keywords, sentences = analyze_text(text)
        cards = None
        focus_points = []
        optional_points = []
        if isinstance(analysis, dict):
            summary = str(analysis.get("summary") or summary).strip()
            keywords = [
                str(item).strip()
                for item in analysis.get("keywords", [])
                if str(item).strip()
            ] or keywords
            cards = [
                (
                    str(item.get("question") or "").strip(),
                    str(item.get("answer") or "").strip(),
                    _normalize_importance(item.get("importance")),
                    str(item.get("reason") or "").strip(),
                )
                for item in analysis.get("cards", [])
                if isinstance(item, dict)
                and str(item.get("question") or "").strip()
                and str(item.get("answer") or "").strip()
            ]
            focus_points = _text_list(analysis.get("focus_points"))
            optional_points = _text_list(analysis.get("optional_points"))
        if not cards:
            cards = build_review_cards(keywords, sentences)
        if not focus_points:
            focus_points = [
                question for question, _answer, importance, _reason in cards
                if importance == "high"
            ][:5]
        if not optional_points:
            optional_points = [
                question for question, _answer, importance, _reason in cards
                if importance == "low"
            ][:5]
        with connect_database(self.db_path) as connection:
            cursor = connection.execute(
                "INSERT INTO knowledge_note"
                "(title, course, content, summary, keywords, focus_points, "
                "optional_points, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    name,
                    (course or "").strip(),
                    text,
                    summary,
                    "、".join(keywords),
                    "、".join(focus_points),
                    "、".join(optional_points),
                    now_or_default(now).strftime(DATETIME_FORMAT),
                ),
            )
            note_id = cursor.lastrowid
            due_day = now_or_default(now).strftime(DATE_FORMAT)
            for question, answer, importance, reason in cards:
                connection.execute(
                    "INSERT INTO review_card"
                    "(note_id, question, answer, importance, importance_reason, "
                    "next_review_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (note_id, question, answer, importance, reason, due_day),
                )
        return self.get_note(note_id)

    def get_note(self, note_id):
        with connect_database(self.db_path) as connection:
            row = connection.execute(
                "SELECT note_id, title, course, summary, keywords, focus_points, "
                "optional_points, created_at FROM knowledge_note WHERE note_id = ?",
                (int(note_id),),
            ).fetchone()
        return dict(row) if row else None

    def list_notes(self):
        with connect_database(self.db_path) as connection:
            rows = connection.execute(
                "SELECT note_id, title, course, summary, keywords, focus_points, "
                "optional_points, created_at FROM knowledge_note ORDER BY note_id DESC"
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
                "ORDER BY rc.next_review_at, "
                "CASE rc.importance WHEN 'high' THEN 0 "
                "WHEN 'medium' THEN 1 ELSE 2 END, rc.card_id",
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

    def add_mistake(
        self,
        question,
        correct_answer,
        my_answer="",
        course="",
        topic="",
        explanation="",
        now=None,
    ):
        text = (question or "").strip()
        answer = (correct_answer or "").strip()
        point = (topic or "").strip()
        if not text or not answer:
            raise DomainError("错题题目和正确答案不能为空")
        if not point:
            raise DomainError("错题知识点不能为空")
        current = now_or_default(now).strftime(DATETIME_FORMAT)
        with connect_database(self.db_path) as connection:
            cursor = connection.execute(
                "INSERT INTO mistake"
                "(course, topic, question, my_answer, correct_answer, "
                "explanation, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    (course or "").strip(),
                    point,
                    text,
                    (my_answer or "").strip(),
                    answer,
                    (explanation or "").strip(),
                    current,
                    current,
                ),
            )
            mistake_id = cursor.lastrowid
        return self.get_mistake(mistake_id)

    def get_mistake(self, mistake_id):
        with connect_database(self.db_path) as connection:
            row = connection.execute(
                "SELECT * FROM mistake WHERE mistake_id = ?", (int(mistake_id),)
            ).fetchone()
        return dict(row) if row else None

    def list_mistakes(self, status=None):
        query = "SELECT * FROM mistake"
        params = ()
        if status is not None:
            query += " WHERE status = ?"
            params = (status,)
        query += " ORDER BY status, updated_at DESC, mistake_id DESC"
        with connect_database(self.db_path) as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def review_mistake(self, mistake_id, mastered=True, now=None):
        status = "mastered" if mastered else "open"
        with connect_database(self.db_path) as connection:
            cursor = connection.execute(
                "UPDATE mistake SET status = ?, updated_at = ? "
                "WHERE mistake_id = ?",
                (
                    status,
                    now_or_default(now).strftime(DATETIME_FORMAT),
                    int(mistake_id),
                ),
            )
        return self.get_mistake(mistake_id) if cursor.rowcount else None

    def weak_points(self, limit=5):
        scores = {}
        with connect_database(self.db_path) as connection:
            mistakes = connection.execute(
                "SELECT course, topic, COUNT(*) AS count FROM mistake "
                "WHERE status = 'open' GROUP BY course, topic"
            ).fetchall()
            wrong_cards = connection.execute(
                "SELECT kn.course, kn.title AS topic, SUM(rc.wrong_count) AS count "
                "FROM review_card rc JOIN knowledge_note kn "
                "ON kn.note_id = rc.note_id "
                "WHERE rc.wrong_count > 0 GROUP BY kn.course, kn.title"
            ).fetchall()
        for row in mistakes:
            key = (row["course"] or "未分类", row["topic"])
            item = scores.setdefault(
                key,
                {
                    "course": key[0],
                    "topic": key[1],
                    "mistake_count": 0,
                    "wrong_card_count": 0,
                    "score": 0,
                },
            )
            item["mistake_count"] += int(row["count"])
            item["score"] += int(row["count"]) * 2
        for row in wrong_cards:
            key = (row["course"] or "未分类", row["topic"])
            item = scores.setdefault(
                key,
                {
                    "course": key[0],
                    "topic": key[1],
                    "mistake_count": 0,
                    "wrong_card_count": 0,
                    "score": 0,
                },
            )
            item["wrong_card_count"] += int(row["count"])
            item["score"] += int(row["count"])
        ranked = sorted(
            scores.values(),
            key=lambda item: (-item["score"], item["course"], item["topic"]),
        )
        return ranked[: max(1, int(limit))]


def build_review_cards(keywords, sentences):
    cards = []
    for keyword in keywords[:3]:
        source = next((sentence for sentence in sentences if keyword in sentence), "")
        question = (
            source.replace(keyword, "____", 1)
            if source
            else "请解释：{}".format(keyword)
        )
        cards.append((question, keyword, "medium", ""))
    return cards


def _normalize_importance(value):
    text = str(value or "").strip().lower()
    if text in ("high", "重要", "重点", "must"):
        return "high"
    if text in ("low", "了解", "非重点", "optional"):
        return "low"
    return "medium"


def _text_list(value):
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()][:8]
