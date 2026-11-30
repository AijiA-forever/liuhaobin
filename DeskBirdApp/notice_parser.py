"""把一段群通知拆成多条可确认的提醒。"""

import datetime
import re

from reminder_planner import ReminderParser


class NoticeParser:
    def __init__(self, reminder_parser=None):
        self.reminder_parser = reminder_parser or ReminderParser()

    def parse(self, text, now=None):
        current = now or datetime.datetime.now()
        segments = []
        for line in re.split(r"[\n;；]+", text or ""):
            cleaned = self._clean_segment(line)
            if cleaned:
                segments.append(cleaned)

        items = []
        unparsed = []
        seen = set()
        for segment in segments:
            spec = self.reminder_parser.parse(segment, current)
            if spec is None:
                spec = self.reminder_parser.parse("提醒我 " + segment, current)
            if spec is None:
                unparsed.append(segment)
                continue
            content = re.sub(
                r"^(?:在|于)?(?:之前|以前|前)\s*", "", spec["content"]
            ).strip()
            if not content:
                unparsed.append(segment)
                continue
            key = (content, spec["remind_at"], spec["repeat_type"])
            if key in seen:
                continue
            seen.add(key)
            items.append(
                {
                    "content": content,
                    "remind_at": spec["remind_at"].strftime("%Y-%m-%d %H:%M"),
                    "repeat_type": spec["repeat_type"],
                    "repeat_interval": spec["repeat_interval"],
                    "source": segment,
                }
            )
        return {"items": items, "unparsed": unparsed}

    @staticmethod
    def _clean_segment(value):
        text = value.strip().strip("-*• \t")
        text = re.sub(
            r"^(?:DDL|截止时间|时间|事项|任务|作业截止)\s*[:：]\s*",
            "",
            text,
            flags=re.I,
        )
        return text.strip()
