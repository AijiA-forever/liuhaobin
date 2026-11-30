"""学习功能数据层: 任务计划、复习卡、考试冲刺和论文阅读。"""

import datetime
import os
import re
import sqlite3


DATETIME_FORMAT = "%Y-%m-%d %H:%M"
DATE_FORMAT = "%Y-%m-%d"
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


class StudyError(ValueError):
    pass


class StudyStore:
    def __init__(self, db_path):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._initialize()

    def _connect(self):
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self):
        schema = """
        CREATE TABLE IF NOT EXISTS study_task (
            task_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            course TEXT NOT NULL DEFAULT '',
            due_at TEXT NOT NULL,
            estimated_minutes INTEGER NOT NULL DEFAULT 45,
            priority INTEGER NOT NULL DEFAULT 2,
            status TEXT NOT NULL DEFAULT 'pending',
            source TEXT NOT NULL DEFAULT 'manual',
            created_at TEXT NOT NULL
        );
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
        CREATE TABLE IF NOT EXISTS exam (
            exam_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            course TEXT NOT NULL DEFAULT '',
            exam_at TEXT NOT NULL,
            scope TEXT NOT NULL,
            daily_minutes INTEGER NOT NULL DEFAULT 90,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS paper (
            paper_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            authors TEXT NOT NULL DEFAULT '',
            venue TEXT NOT NULL DEFAULT '',
            year TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'queued',
            abstract TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            outline TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
        with self._connect() as connection:
            connection.executescript(schema)

    @staticmethod
    def _now(value):
        return value or datetime.datetime.now()

    def add_task(
        self,
        title,
        due_at,
        course="",
        estimated_minutes=45,
        priority=2,
        source="manual",
        now=None,
    ):
        name = (title or "").strip()
        if not name:
            raise StudyError("任务名称不能为空")
        try:
            due = datetime.datetime.strptime(str(due_at), DATETIME_FORMAT)
            minutes = int(estimated_minutes)
            level = int(priority)
        except (TypeError, ValueError):
            raise StudyError("任务时间、时长或优先级格式不正确")
        if minutes <= 0:
            raise StudyError("任务预计时长必须大于 0")
        if level not in (1, 2, 3):
            raise StudyError("任务优先级只能是 1、2 或 3")
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO study_task"
                "(title, course, due_at, estimated_minutes, priority, source, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    name,
                    (course or "").strip(),
                    due.strftime(DATETIME_FORMAT),
                    minutes,
                    level,
                    source,
                    self._now(now).strftime(DATETIME_FORMAT),
                ),
            )
            task_id = cursor.lastrowid
        return self.get_task(task_id)

    def get_task(self, task_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM study_task WHERE task_id = ?", (int(task_id),)
            ).fetchone()
        return dict(row) if row else None

    def list_tasks(self, status="pending"):
        query = "SELECT * FROM study_task"
        params = ()
        if status is not None:
            query += " WHERE status = ?"
            params = (status,)
        query += " ORDER BY due_at, priority DESC, task_id"
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def complete_task(self, task_id):
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE study_task SET status = 'done' WHERE task_id = ?",
                (int(task_id),),
            )
        return cursor.rowcount > 0

    def build_daily_plan(self, day, start_time="19:00", end_time="22:00"):
        try:
            target_day = datetime.datetime.strptime(day, DATE_FORMAT)
            start = datetime.datetime.strptime(start_time, "%H:%M")
            end = datetime.datetime.strptime(end_time, "%H:%M")
        except ValueError:
            raise StudyError("计划日期或时间格式不正确")
        if end <= start:
            raise StudyError("结束时间必须晚于开始时间")

        tasks = [
            task
            for task in self.list_tasks("pending")
            if task["due_at"][:10] <= day
        ]
        tasks.sort(
            key=lambda task: (
                task["due_at"],
                -int(task["priority"]),
                task["task_id"],
            )
        )
        cursor = start
        blocks = []
        for task in tasks:
            remaining = int(task["estimated_minutes"])
            while remaining > 0 and cursor < end:
                minutes = min(45, remaining, int((end - cursor).total_seconds() // 60))
                if minutes <= 0:
                    break
                block_end = cursor + datetime.timedelta(minutes=minutes)
                blocks.append(
                    {
                        "task_id": task["task_id"],
                        "title": task["title"],
                        "course": task["course"],
                        "start": cursor.strftime("%H:%M"),
                        "end": block_end.strftime("%H:%M"),
                        "minutes": minutes,
                    }
                )
                remaining -= minutes
                cursor = block_end + datetime.timedelta(minutes=10)
        return blocks

    def add_note(self, title, content, course="", now=None):
        name = (title or "").strip()
        text = (content or "").strip()
        if not name or not text:
            raise StudyError("笔记标题和内容不能为空")
        summary, keywords, sentences = analyze_text(text)
        with self._connect() as connection:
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
                    self._now(now).strftime(DATETIME_FORMAT),
                ),
            )
            note_id = cursor.lastrowid
            due_day = self._now(now).strftime(DATE_FORMAT)
            for question, answer in build_review_cards(keywords, sentences):
                connection.execute(
                    "INSERT INTO review_card"
                    "(note_id, question, answer, next_review_at) "
                    "VALUES (?, ?, ?, ?)",
                    (note_id, question, answer, due_day),
                )
        return self.get_note(note_id)

    def get_note(self, note_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM knowledge_note WHERE note_id = ?", (int(note_id),)
            ).fetchone()
        return dict(row) if row else None

    def list_notes(self):
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM knowledge_note ORDER BY note_id DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def due_cards(self, day=None):
        target = day or datetime.date.today().strftime(DATE_FORMAT)
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT rc.*, kn.title AS note_title, kn.course "
                "FROM review_card rc "
                "JOIN knowledge_note kn ON kn.note_id = rc.note_id "
                "WHERE rc.next_review_at <= ? ORDER BY rc.next_review_at, rc.card_id",
                (target,),
            ).fetchall()
        return [dict(row) for row in rows]

    def answer_card(self, card_id, correct, now=None):
        current = self._now(now)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM review_card WHERE card_id = ?", (int(card_id),)
            ).fetchone()
            if row is None:
                return None
            if correct:
                sequence = (1, 3, 7, 14, 30, 60)
                current_interval = int(row["interval_days"])
                index = sequence.index(current_interval) if current_interval in sequence else 0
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

    def add_exam(
        self,
        name,
        exam_at,
        scope,
        course="",
        daily_minutes=90,
        now=None,
    ):
        title = (name or "").strip()
        topics = (scope or "").strip()
        if not title or not topics:
            raise StudyError("考试名称和复习范围不能为空")
        try:
            when = datetime.datetime.strptime(str(exam_at), DATETIME_FORMAT)
            minutes = int(daily_minutes)
        except (TypeError, ValueError):
            raise StudyError("考试时间或每日时长格式不正确")
        if minutes <= 0:
            raise StudyError("每日复习时长必须大于 0")
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO exam(name, course, exam_at, scope, daily_minutes, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    title,
                    (course or "").strip(),
                    when.strftime(DATETIME_FORMAT),
                    topics,
                    minutes,
                    self._now(now).strftime(DATETIME_FORMAT),
                ),
            )
            exam_id = cursor.lastrowid
        return self.get_exam(exam_id)

    def get_exam(self, exam_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM exam WHERE exam_id = ?", (int(exam_id),)
            ).fetchone()
        return dict(row) if row else None

    def list_exams(self, now=None):
        current = self._now(now)
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM exam ORDER BY exam_at, exam_id"
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            exam_at = datetime.datetime.strptime(item["exam_at"], DATETIME_FORMAT)
            item["days_left"] = max(0, (exam_at.date() - current.date()).days)
            result.append(item)
        return result

    def generate_exam_tasks(self, exam_id, now=None):
        exam = self.get_exam(exam_id)
        if exam is None:
            return []
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT COUNT(*) FROM study_task WHERE source = ?",
                ("exam:{}".format(exam_id),),
            ).fetchone()[0]
        if existing:
            return [
                task
                for task in self.list_tasks(None)
                if task["source"] == "exam:{}".format(exam_id)
            ]
        current = self._now(now)
        exam_at = datetime.datetime.strptime(exam["exam_at"], DATETIME_FORMAT)
        days = max(1, (exam_at.date() - current.date()).days)
        topics = split_topics(exam["scope"])
        per_day = max(1, (len(topics) + days - 1) // days)
        created = []
        for offset in range(days):
            day_topics = topics[offset * per_day:(offset + 1) * per_day]
            if not day_topics:
                day_topics = ["错题回顾与综合练习"]
            due = datetime.datetime.combine(
                current.date() + datetime.timedelta(days=offset),
                datetime.time(20, 0),
            )
            created.append(
                self.add_task(
                    "{}：{}".format(exam["name"], "、".join(day_topics)),
                    due.strftime(DATETIME_FORMAT),
                    course=exam["course"],
                    estimated_minutes=exam["daily_minutes"],
                    priority=1,
                    source="exam:{}".format(exam_id),
                    now=current,
                )
            )
        return created

    def add_paper(
        self,
        title,
        abstract,
        authors="",
        venue="",
        year="",
        notes="",
        now=None,
    ):
        name = (title or "").strip()
        abstract_text = (abstract or "").strip()
        if not name or not abstract_text:
            raise StudyError("论文标题和摘要不能为空")
        outline = build_paper_outline(abstract_text, notes)
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO paper"
                "(title, authors, venue, year, abstract, notes, outline, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    name,
                    (authors or "").strip(),
                    (venue or "").strip(),
                    str(year or "").strip(),
                    abstract_text,
                    (notes or "").strip(),
                    "\n".join(outline),
                    self._now(now).strftime(DATETIME_FORMAT),
                ),
            )
            paper_id = cursor.lastrowid
        return self.get_paper(paper_id)

    def get_paper(self, paper_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM paper WHERE paper_id = ?", (int(paper_id),)
            ).fetchone()
        return dict(row) if row else None

    def list_papers(self):
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM paper ORDER BY paper_id DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def set_paper_status(self, paper_id, status):
        if status not in ("queued", "reading", "done"):
            raise StudyError("论文状态不正确")
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE paper SET status = ? WHERE paper_id = ?",
                (status, int(paper_id)),
            )
        return self.get_paper(paper_id) if cursor.rowcount else None


def split_topics(scope):
    parts = re.split(r"[，,、;\n]+", scope or "")
    return [part.strip() for part in parts if part.strip()]


def split_sentences(text):
    return [
        part.strip()
        for part in re.split(r"(?<=[。！？.!?])\s*|\n+", text or "")
        if part.strip()
    ]


def extract_keywords(text, limit=8):
    tokens = re.findall(r"[\u4e00-\u9fff]{2,8}|[A-Za-z][A-Za-z0-9_+-]{2,}", text or "")
    counts = {}
    for token in tokens:
        lowered = token.lower()
        if lowered in STOP_WORDS or len(token) < 2:
            continue
        counts[token] = counts.get(token, 0) + 1
    return [token for token, _count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]]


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


def build_review_cards(keywords, sentences):
    cards = []
    for index, keyword in enumerate(keywords[:3]):
        source = next((sentence for sentence in sentences if keyword in sentence), "")
        if source:
            question = source.replace(keyword, "____", 1)
            answer = keyword
        else:
            question = "请解释：{}".format(keyword)
            answer = keyword
        cards.append((question, answer))
    return cards


def build_paper_outline(abstract, notes=""):
    text = "{}\n{}".format(abstract or "", notes or "")
    sentences = split_sentences(text)
    groups = [
        ("研究问题", ("问题", "挑战", "目的", "背景", "针对")),
        ("方法", ("提出", "方法", "模型", "算法", "框架", "设计")),
        ("结果", ("实验", "结果", "验证", "提高", "表明")),
        ("结论与局限", ("结论", "展望", "局限", "未来")),
    ]
    outline = []
    for label, cues in groups:
        match = next(
            (
                sentence
                for sentence in sentences
                if any(cue in sentence for cue in cues)
            ),
            "",
        )
        if match:
            outline.append("{}：{}".format(label, match))
    if not outline:
        outline = ["摘要：{}".format(sentence) for sentence in sentences[:4]]
    return outline
