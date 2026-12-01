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
FOCUS_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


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
                CREATE TABLE IF NOT EXISTS focus_session (
                    focus_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id INTEGER,
                    title TEXT NOT NULL,
                    planned_minutes INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'running',
                    started_at TEXT NOT NULL,
                    accumulated_seconds INTEGER NOT NULL DEFAULT 0,
                    segment_started_at TEXT,
                    completed_at TEXT,
                    interruption_count INTEGER NOT NULL DEFAULT 0,
                    last_interruption_reason TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS focus_interruption (
                    interruption_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    focus_id INTEGER NOT NULL,
                    reason TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(focus_id) REFERENCES focus_session(focus_id)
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

    def start_focus(self, title="", task_id=None, planned_minutes=25, now=None):
        current = now_or_default(now)
        with connect_database(self.db_path) as connection:
            active = connection.execute(
                "SELECT focus_id FROM focus_session "
                "WHERE status IN ('running', 'paused') LIMIT 1"
            ).fetchone()
        if active:
            raise StudyError("已有进行中的专注会话，请先结束")
        task = None
        if task_id not in (None, ""):
            try:
                task = self.get_task(int(task_id))
            except (TypeError, ValueError):
                raise StudyError("关联任务编号不正确")
            if task is None or task["status"] != "pending":
                raise StudyError("没有找到可关联的待完成学习任务")
        name = (title or "").strip() or (task["title"] if task else "")
        if not name:
            raise StudyError("专注主题或关联任务不能为空")
        try:
            minutes = int(planned_minutes)
        except (TypeError, ValueError):
            raise StudyError("计划专注时长格式不正确")
        if not 5 <= minutes <= 180:
            raise StudyError("计划专注时长应在 5 到 180 分钟之间")
        with connect_database(self.db_path) as connection:
            cursor = connection.execute(
                "INSERT INTO focus_session"
                "(task_id, title, planned_minutes, status, started_at, segment_started_at) "
                "VALUES (?, ?, ?, 'running', ?, ?)",
                (
                    task["task_id"] if task else None,
                    name,
                    minutes,
                    current.strftime(FOCUS_TIME_FORMAT),
                    current.strftime(FOCUS_TIME_FORMAT),
                ),
            )
            focus_id = cursor.lastrowid
        return self.get_focus(focus_id, current)

    def get_focus(self, focus_id, now=None):
        with connect_database(self.db_path) as connection:
            row = connection.execute(
                "SELECT * FROM focus_session WHERE focus_id = ?", (int(focus_id),)
            ).fetchone()
        return self._focus_dict(row, now_or_default(now)) if row else None

    def active_focus(self, now=None):
        with connect_database(self.db_path) as connection:
            row = connection.execute(
                "SELECT * FROM focus_session "
                "WHERE status IN ('running', 'paused') "
                "ORDER BY focus_id DESC LIMIT 1"
            ).fetchone()
        return self._focus_dict(row, now_or_default(now)) if row else None

    def list_focus_sessions(self, limit=8, now=None):
        with connect_database(self.db_path) as connection:
            rows = connection.execute(
                "SELECT * FROM focus_session "
                "ORDER BY CASE status WHEN 'running' THEN 0 "
                "WHEN 'paused' THEN 1 ELSE 2 END, focus_id DESC LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
        current = now_or_default(now)
        return [self._focus_dict(row, current) for row in rows]

    def pause_focus(self, focus_id, reason, now=None):
        current = now_or_default(now)
        text = (reason or "").strip()
        if not text:
            raise StudyError("请选择或填写打断原因")
        with connect_database(self.db_path) as connection:
            row = connection.execute(
                "SELECT * FROM focus_session WHERE focus_id = ?", (int(focus_id),)
            ).fetchone()
            if row is None:
                raise StudyError("没有找到该专注会话")
            if row["status"] != "running":
                raise StudyError("只有进行中的专注会话可以记录打断")
            seconds = int(row["accumulated_seconds"]) + self._segment_seconds(
                row["segment_started_at"], current
            )
            connection.execute(
                "UPDATE focus_session SET status = 'paused', accumulated_seconds = ?, "
                "segment_started_at = NULL, interruption_count = interruption_count + 1, "
                "last_interruption_reason = ? WHERE focus_id = ?",
                (seconds, text, int(focus_id)),
            )
            connection.execute(
                "INSERT INTO focus_interruption(focus_id, reason, created_at) "
                "VALUES (?, ?, ?)",
                (int(focus_id), text, current.strftime(FOCUS_TIME_FORMAT)),
            )
        return self.get_focus(focus_id, current)

    def resume_focus(self, focus_id, now=None):
        current = now_or_default(now)
        with connect_database(self.db_path) as connection:
            cursor = connection.execute(
                "UPDATE focus_session SET status = 'running', segment_started_at = ? "
                "WHERE focus_id = ? AND status = 'paused'",
                (current.strftime(FOCUS_TIME_FORMAT), int(focus_id)),
            )
        if not cursor.rowcount:
            raise StudyError("没有找到可继续的暂停会话")
        return self.get_focus(focus_id, current)

    def finish_focus(self, focus_id, now=None):
        current = now_or_default(now)
        with connect_database(self.db_path) as connection:
            row = connection.execute(
                "SELECT * FROM focus_session WHERE focus_id = ?", (int(focus_id),)
            ).fetchone()
            if row is None:
                raise StudyError("没有找到该专注会话")
            if row["status"] not in ("running", "paused"):
                raise StudyError("该专注会话已经结束")
            seconds = int(row["accumulated_seconds"])
            if row["status"] == "running":
                seconds += self._segment_seconds(row["segment_started_at"], current)
            connection.execute(
                "UPDATE focus_session SET status = 'completed', accumulated_seconds = ?, "
                "segment_started_at = NULL, completed_at = ? WHERE focus_id = ?",
                (seconds, current.strftime(FOCUS_TIME_FORMAT), int(focus_id)),
            )
        return self.get_focus(focus_id, current)

    def focus_overview(self, now=None):
        current = now_or_default(now)
        sessions = self.list_focus_sessions(limit=8, now=current)
        active = next(
            (item for item in sessions if item["status"] in ("running", "paused")),
            None,
        )
        today = current.strftime(DATE_FORMAT)
        completed_today = [
            item
            for item in sessions
            if item["status"] == "completed"
            and (item["completed_at"] or "")[:10] == today
        ]
        total_seconds = sum(item["actual_seconds"] for item in completed_today)
        interruptions = sum(
            item["interruption_count"] for item in completed_today
        )
        average_minutes = (
            round(total_seconds / 60 / len(completed_today), 1)
            if completed_today
            else 0
        )
        if not completed_today:
            recommended_minutes = 25
        elif average_minutes < 20:
            recommended_minutes = 25
        elif average_minutes < 45:
            recommended_minutes = 45
        else:
            recommended_minutes = min(60, max(45, int(round(average_minutes / 5) * 5)))
        return {
            "active": active,
            "sessions": sessions,
            "today": {
                "sessions": len(completed_today),
                "minutes": round(total_seconds / 60, 1),
                "interruptions": interruptions,
                "average_minutes": average_minutes,
            },
            "recommended_minutes": recommended_minutes,
        }

    @staticmethod
    def _segment_seconds(started_at, current):
        if not started_at:
            return 0
        started = datetime.datetime.strptime(started_at, FOCUS_TIME_FORMAT)
        return max(0, int((current - started).total_seconds()))

    def _focus_dict(self, row, current):
        item = dict(row)
        seconds = int(item["accumulated_seconds"])
        if item["status"] == "running":
            seconds += self._segment_seconds(item["segment_started_at"], current)
        planned_seconds = int(item["planned_minutes"]) * 60
        item["actual_seconds"] = seconds
        item["actual_minutes"] = round(seconds / 60, 1)
        item["remaining_seconds"] = max(0, planned_seconds - seconds)
        item["completion_percent"] = min(
            100, int(round(seconds / planned_seconds * 100))
        )
        return item


def split_topics(scope):
    return [
        part.strip()
        for part in re.split(r"[，,、;\n]+", scope or "")
        if part.strip()
    ]
