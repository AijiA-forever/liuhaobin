"""时间域: 学习任务、每日计划和考试冲刺。"""

import datetime
import re

from study_common import (
    DATE_FORMAT,
    DATETIME_FORMAT,
    DomainError,
    connect_database,
    now_or_default,
)


StudyError = DomainError


class TimeStore:
    def __init__(self, db_path):
        self.db_path = db_path
        with connect_database(db_path) as connection:
            connection.executescript(
                """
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
                CREATE TABLE IF NOT EXISTS exam (
                    exam_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    course TEXT NOT NULL DEFAULT '',
                    exam_at TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    daily_minutes INTEGER NOT NULL DEFAULT 90,
                    created_at TEXT NOT NULL
                );
                """
            )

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
        with connect_database(self.db_path) as connection:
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
                    now_or_default(now).strftime(DATETIME_FORMAT),
                ),
            )
            task_id = cursor.lastrowid
        return self.get_task(task_id)

    def get_task(self, task_id):
        with connect_database(self.db_path) as connection:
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
        with connect_database(self.db_path) as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def complete_task(self, task_id):
        with connect_database(self.db_path) as connection:
            cursor = connection.execute(
                "UPDATE study_task SET status = 'done' WHERE task_id = ?",
                (int(task_id),),
            )
        return cursor.rowcount > 0

    def build_daily_plan(self, day, start_time="19:00", end_time="22:00"):
        try:
            datetime.datetime.strptime(day, DATE_FORMAT)
            start = datetime.datetime.strptime(start_time, "%H:%M")
            end = datetime.datetime.strptime(end_time, "%H:%M")
        except ValueError:
            raise StudyError("计划日期或时间格式不正确")
        if end <= start:
            raise StudyError("结束时间必须晚于开始时间")
        tasks = [
            task for task in self.list_tasks("pending") if task["due_at"][:10] <= day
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
        with connect_database(self.db_path) as connection:
            cursor = connection.execute(
                "INSERT INTO exam(name, course, exam_at, scope, daily_minutes, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    title,
                    (course or "").strip(),
                    when.strftime(DATETIME_FORMAT),
                    topics,
                    minutes,
                    now_or_default(now).strftime(DATETIME_FORMAT),
                ),
            )
            exam_id = cursor.lastrowid
        return self.get_exam(exam_id)

    def get_exam(self, exam_id):
        with connect_database(self.db_path) as connection:
            row = connection.execute(
                "SELECT * FROM exam WHERE exam_id = ?", (int(exam_id),)
            ).fetchone()
        return dict(row) if row else None

    def list_exams(self, now=None):
        current = now_or_default(now)
        with connect_database(self.db_path) as connection:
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
        source = "exam:{}".format(exam_id)
        with connect_database(self.db_path) as connection:
            existing = connection.execute(
                "SELECT COUNT(*) FROM study_task WHERE source = ?", (source,)
            ).fetchone()[0]
        if existing:
            return [task for task in self.list_tasks(None) if task["source"] == source]
        current = now_or_default(now)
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
                    source=source,
                    now=current,
                )
            )
        return created


def split_topics(scope):
    return [
        part.strip()
        for part in re.split(r"[，,、;\n]+", scope or "")
        if part.strip()
    ]
