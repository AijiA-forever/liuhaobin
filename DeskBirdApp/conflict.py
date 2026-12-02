"""提醒冲突检测和可用时间建议。"""

import datetime
import re

from schedule import SAMPLE_SCHEDULE, WEEKDAY_NAMES


DATE_FORMAT = "%Y-%m-%d %H:%M"


class ConflictChecker:
    def __init__(self, scheduler, schedule_store=None):
        self.scheduler = scheduler
        self.schedule_store = schedule_store

    def check(self, remind_at, extra_reminders=None):
        when = datetime.datetime.strptime(str(remind_at), DATE_FORMAT)
        conflicts = self._collect(when, extra_reminders or [])
        suggestion = None
        if conflicts:
            for step in range(30, 241, 30):
                candidate = when + datetime.timedelta(minutes=step)
                if not self._collect(candidate, extra_reminders or []):
                    suggestion = candidate.strftime(DATE_FORMAT)
                    break
        return {"conflicts": conflicts, "suggested_time": suggestion}

    def _collect(self, when, extra_reminders):
        conflicts = []
        minute_text = when.strftime(DATE_FORMAT)
        for reminder in self.scheduler.list("pending"):
            if reminder["remind_at"] == minute_text:
                conflicts.append(
                    {
                        "type": "reminder",
                        "title": reminder["content"],
                        "time": reminder["remind_at"],
                    }
                )
        for reminder in extra_reminders:
            if reminder.get("remind_at") == minute_text:
                conflicts.append(
                    {
                        "type": "reminder",
                        "title": reminder.get("content", "未命名提醒"),
                        "time": minute_text,
                    }
                )

        day_name = WEEKDAY_NAMES[when.weekday()]
        clock = when.strftime("%H:%M")
        courses = (
            self.schedule_store.courses_for_day(day_name)
            if self.schedule_store is not None
            else SAMPLE_SCHEDULE.get(day_name, [])
        )
        for start, end, name, location in courses:
            if start <= clock < end:
                conflicts.append(
                    {
                        "type": "course",
                        "title": "{}（{}）".format(name, location),
                        "time": "{}–{}".format(start, end),
                    }
                )
        return conflicts
