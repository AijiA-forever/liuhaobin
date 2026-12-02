"""课表存储、导入和自然语言查询。"""

import datetime
import json
import os
import re


WEEKDAY_NAMES = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
SAMPLE_SCHEDULE = {
    "周一": [
        ("08:30", "10:00", "软件工程", "博学楼 302"),
        ("14:00", "15:30", "计算机网络", "明德楼 205"),
    ],
    "周二": [
        ("10:10", "11:40", "数据库原理", "实验楼 401"),
    ],
    "周三": [
        ("08:30", "10:00", "人工智能导论", "博学楼 101"),
        ("19:00", "20:30", "软件工程实践", "创新中心 206"),
    ],
    "周四": [
        ("14:00", "15:30", "编译原理", "明德楼 108"),
    ],
    "周五": [
        ("10:10", "11:40", "软件测试", "实验楼 305"),
    ],
    "周六": [],
    "周日": [],
}


class ScheduleError(ValueError):
    pass


def _default_courses():
    return [
        {
            "day": day,
            "start": start,
            "end": end,
            "name": name,
            "location": location,
        }
        for day in WEEKDAY_NAMES
        for start, end, name, location in SAMPLE_SCHEDULE[day]
    ]


class ScheduleStore:
    def __init__(self, path):
        self.path = path
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        if not os.path.exists(path):
            self.save(_default_courses())

    def list_courses(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return _default_courses()
        courses = data.get("courses") if isinstance(data, dict) else None
        return courses if isinstance(courses, list) else _default_courses()

    def save(self, courses):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump({"courses": courses}, handle, ensure_ascii=False, indent=2)

    def courses_for_day(self, day):
        day_name = normalize_day(day)
        courses = [
            item for item in self.list_courses() if item.get("day") == day_name
        ]
        courses.sort(key=lambda item: (item["start"], item["end"], item["name"]))
        return [
            (
                item["start"],
                item["end"],
                item["name"],
                item.get("location", ""),
            )
            for item in courses
        ]

    def import_text(self, text):
        courses = parse_schedule_text(text)
        self.save(courses)
        return courses

    def reset(self):
        courses = _default_courses()
        self.save(courses)
        return courses

    def export_text(self):
        lines = []
        for item in sorted(
            self.list_courses(),
            key=lambda value: (
                WEEKDAY_NAMES.index(value["day"]),
                value["start"],
                value["end"],
            ),
        ):
            location = " @{}".format(item["location"]) if item.get("location") else ""
            lines.append(
                "{} {}-{} {}{}".format(
                    item["day"],
                    item["start"],
                    item["end"],
                    item["name"],
                    location,
                )
            )
        return "\n".join(lines)


def parse_schedule_text(text):
    lines = [
        line.replace("\ufeff", "").strip()
        for line in (text or "").splitlines()
        if line.strip()
    ]
    if not lines:
        raise ScheduleError("课表内容不能为空")
    courses = []
    for number, line in enumerate(lines, start=1):
        if number == 1 and line.lower().startswith(("day", "星期", "周次")):
            continue
        try:
            courses.append(_parse_line(line))
        except ScheduleError as error:
            raise ScheduleError("第 {} 行：{}".format(number, error))
    if not courses:
        raise ScheduleError("没有识别到课程")
    return courses


def _parse_line(line):
    parts = [part.strip() for part in re.split(r"[,，]", line)]
    if len(parts) >= 4:
        day, start, end, name = parts[:4]
        location = parts[4] if len(parts) > 4 else ""
    else:
        match = re.fullmatch(
            r"(周[一二三四五六日天])\s+"
            r"(\d{1,2}:\d{2})\s*(?:-|—|–|~|至)\s*"
            r"(\d{1,2}:\d{2})\s+(.+?)(?:\s*@\s*(.*))?",
            line,
        )
        if not match:
            raise ScheduleError(
                "格式应为“周一 08:30-10:00 软件工程 @博学楼302”"
            )
        day, start, end, name, location = match.groups()
    day = normalize_day(day)
    try:
        start_time = datetime.datetime.strptime(start, "%H:%M")
        end_time = datetime.datetime.strptime(end, "%H:%M")
    except ValueError:
        raise ScheduleError("时间格式应为 HH:MM")
    if end_time <= start_time:
        raise ScheduleError("结束时间必须晚于开始时间")
    name = (name or "").strip()
    if not name:
        raise ScheduleError("课程名称不能为空")
    return {
        "day": day,
        "start": start_time.strftime("%H:%M"),
        "end": end_time.strftime("%H:%M"),
        "name": name,
        "location": (location or "").strip(),
    }


def normalize_day(value):
    text = (value or "").strip().replace("星期", "周")
    if text == "周天":
        return "周日"
    if text not in WEEKDAY_NAMES:
        raise ScheduleError("星期只能是周一至周日")
    return text


def _resolve_day(value, now):
    text = (value or "today").strip()
    if text in ("today", "今天", ""):
        return WEEKDAY_NAMES[now.weekday()]
    if text in ("tomorrow", "明天"):
        return WEEKDAY_NAMES[(now + datetime.timedelta(days=1)).weekday()]
    if text == "昨天":
        return WEEKDAY_NAMES[(now - datetime.timedelta(days=1)).weekday()]
    normalized = text.replace("星期", "周")
    if normalized in WEEKDAY_NAMES:
        return normalized
    return WEEKDAY_NAMES[now.weekday()]


def query_schedule(day="today", now=None, schedule_store=None):
    current = now or datetime.datetime.now()
    day_name = _resolve_day(day, current)
    courses = (
        schedule_store.courses_for_day(day_name)
        if schedule_store is not None
        else SAMPLE_SCHEDULE.get(day_name, [])
    )
    if not courses:
        return "{}没有安排课程。".format(day_name)
    lines = ["{}的课表:".format(day_name)]
    for start, end, name, location in courses:
        suffix = " ({})".format(location) if location else ""
        lines.append("{}–{} {}{}".format(start, end, name, suffix))
    return "\n".join(lines)
