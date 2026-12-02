"""报时鸟 Alpha 版网页服务与提醒事件推送。"""

import argparse
import datetime
import json
import os
import re
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

from app import APP_ROOT, APP_VERSION, create_agent
from conflict import ConflictChecker
from content_importer import decode_upload, extract_material_text, extract_pdf_text
from knowledge_hub import KnowledgeStore
from notice_parser import NoticeParser
from reading_hub import ReadingStore, build_paper_outline
from study_common import DomainError
from time_hub import TimeStore
import llm
import llm_features


WEB_ROOT = os.path.join(APP_ROOT, "web")


class AppState:
    """集中保存智能体、提醒事件和最近一次通知。"""

    def __init__(self, agent, clock=None):
        self.agent = agent
        self.scheduler = agent.scheduler
        self.schedule_store = agent.schedule_store
        self.notice_parser = NoticeParser()
        self.conflicts = ConflictChecker(self.scheduler, self.schedule_store)
        learning_db = os.path.join(
            os.path.dirname(self.scheduler.db_path), "study_hub.db"
        )
        self.time_store = TimeStore(learning_db)
        self.knowledge_store = KnowledgeStore(learning_db)
        self.reading_store = ReadingStore(learning_db)
        self.papers_dir = os.path.join(os.path.dirname(learning_db), "papers")
        os.makedirs(self.papers_dir, exist_ok=True)
        self.clock = clock or datetime.datetime.now
        self._events = []
        self._next_event_id = 1
        self._state_lock = threading.Lock()
        self._tick_lock = threading.Lock()

    def tick(self, now=None):
        with self._tick_lock:
            return self.scheduler.tick(now or self.clock(), notify=self._notify)

    def _notify(self, reminder):
        with self._state_lock:
            event = {
                "id": self._next_event_id,
                "type": "reminder_due",
                "reminder_id": reminder["id"],
                "content": reminder["content"],
                "scheduled_at": reminder["scheduled_at"],
                "created_at": self.clock().strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._next_event_id += 1
            self._events.append(event)
            self._events = self._events[-200:]

    def events_after(self, event_id=0):
        with self._state_lock:
            return [event for event in self._events if event["id"] > int(event_id)]

    def status(self):
        with self._state_lock:
            latest_event_id = self._next_event_id - 1
        model = llm.settings()[2] if self.agent.mode == "llm" else None
        return {
            "mode": self.agent.mode,
            "model": model,
            "version": APP_VERSION,
            "server_time": self.clock().strftime("%Y-%m-%d %H:%M:%S"),
            "pending_reminders": len(self.scheduler.list("pending")),
            "tools": len(self.agent.toolbox.schemas()),
            "latest_event_id": latest_event_id,
        }

    def add_demo_reminder(self):
        when = self.clock() + datetime.timedelta(seconds=3)
        return self.scheduler.add(
            "演示提醒：准备 Alpha 冲刺展示",
            when.strftime("%Y-%m-%d %H:%M"),
            "once",
            0,
        )

    def analyze_note(self, title, content):
        if (
            self.agent.mode != "llm"
            or not str(title or "").strip()
            or not str(content or "").strip()
        ):
            return None
        try:
            return llm_features.analyze_note(title, content)
        except llm.LLMError:
            return None

    def analyze_paper(self, title, abstract, notes):
        if (
            self.agent.mode != "llm"
            or not str(title or "").strip()
            or not str(abstract or "").strip()
        ):
            return None
        try:
            return llm_features.analyze_paper(title, abstract, notes)
        except llm.LLMError:
            return None

    def analyze_pdf_paper(self, title, text):
        if self.agent.mode != "llm" or not str(text or "").strip():
            return None
        try:
            return llm_features.analyze_pdf_paper(title, text)
        except llm.LLMError:
            return None

    def extract_mistakes(self, text, course="", source_title=""):
        if self.agent.mode != "llm":
            raise DomainError("自动提取错题需要先配置大模型 API")
        try:
            return llm_features.extract_mistakes(text, course, source_title)
        except llm.LLMError as error:
            raise DomainError("自动提取错题失败：{}".format(error))

    def save_paper_pdf(self, data):
        stored_name = "{}.pdf".format(uuid.uuid4().hex)
        path = os.path.join(self.papers_dir, stored_name)
        with open(path, "wb") as handle:
            handle.write(data)
        return stored_name

    def paper_file_path(self, paper_id):
        paper = self.reading_store.get_paper(int(paper_id))
        if not paper or not paper.get("file_path"):
            return None
        root = os.path.realpath(self.papers_dir)
        path = os.path.realpath(os.path.join(root, paper["file_path"]))
        if os.path.commonpath((root, path)) != root or not os.path.isfile(path):
            return None
        return paper, path

    def ask_paper(self, paper_id, question):
        paper = self.reading_store.get_paper(int(paper_id))
        if not paper:
            raise DomainError("没有找到该论文")
        if not paper.get("extracted_text"):
            raise DomainError("该 PDF 没有可检索文字，无法进行模型问答")
        if self.agent.mode != "llm":
            raise DomainError("论文问答需要先配置大模型 API")
        history = self.reading_store.list_turns(int(paper_id), limit=10)
        try:
            result = llm_features.answer_paper_question(
                paper["title"],
                paper["extracted_text"],
                paper["outline"],
                history,
                question,
            )
        except llm.LLMError as error:
            raise DomainError("论文问答失败：{}".format(error))
        turn = self.reading_store.add_turn(
            int(paper_id), "ask", question, result["answer"], now=self.clock()
        )
        if result["outline"]:
            paper = self.reading_store.set_outline(int(paper_id), result["outline"])
        return {
            "answer": result["answer"],
            "turn": turn,
            "paper": self.reading_store.public_paper(paper),
        }

    def translate_paper(self, paper_id, selected_text):
        paper = self.reading_store.get_paper(int(paper_id))
        if not paper:
            raise DomainError("没有找到该论文")
        if not paper.get("extracted_text"):
            raise DomainError("该 PDF 没有可检索文字，无法辅助翻译")
        if self.agent.mode != "llm":
            raise DomainError("论文翻译需要先配置大模型 API")
        try:
            translated = llm_features.translate_paper_text(
                paper["extracted_text"], selected_text
            )
        except llm.LLMError as error:
            raise DomainError("论文翻译失败：{}".format(error))
        turn = self.reading_store.add_turn(
            int(paper_id),
            "translate",
            selected_text,
            translated,
            now=self.clock(),
        )
        return {"translation": translated, "turn": turn}


def create_server(state, host="127.0.0.1", port=0):
    class Handler(BaseHTTPRequestHandler):
        app_state = state
        web_root = WEB_ROOT

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)
            if path == "/api/status":
                self._json(self.app_state.status())
                return
            if path == "/api/reminders":
                status = (query.get("status") or ["pending"])[0]
                reminders = self.app_state.scheduler.list(None if status == "all" else status)
                self._json({"reminders": reminders})
                return
            if path == "/api/events":
                after = int((query.get("after") or ["0"])[0])
                self._json({"events": self.app_state.events_after(after)})
                return
            if path == "/api/tools":
                self._json({"tools": self.app_state.agent.toolbox.schemas()})
                return
            if path == "/api/memory":
                self._json({"facts": self.app_state.agent.memory.recall()})
                return
            if path == "/api/conversation":
                self._json({"messages": self.app_state.agent.history()})
                return
            if path == "/api/conversation":
                self._json(
                    {"messages": self.app_state.agent.history()}
                )
                return
            if path == "/api/schedule":
                self._json(self._schedule_payload())
                return
            if path == "/api/time/overview":
                self._json(
                    {
                        "reminders": self.app_state.scheduler.list("pending"),
                        "tasks": self.app_state.time_store.list_tasks("pending"),
                        "exams": self.app_state.time_store.list_exams(),
                        "focus": self.app_state.time_store.focus_overview(
                            self.app_state.clock()
                        ),
                        "schedule": self.app_state.schedule_store.list_courses(),
                    }
                )
                return
            if path == "/api/knowledge/overview":
                self._json(
                    {
                        "notes": self.app_state.knowledge_store.list_notes(),
                        "cards": self.app_state.knowledge_store.due_cards(),
                        "mistakes": self.app_state.knowledge_store.list_mistakes(),
                        "weak_points": self.app_state.knowledge_store.weak_points(),
                    }
                )
                return
            if path == "/api/reading/overview":
                self._json({"papers": self.app_state.reading_store.list_papers()})
                return
            paper_file_match = re.fullmatch(r"/api/reading/papers/(\d+)/file", path)
            if paper_file_match:
                resolved = self.app_state.paper_file_path(
                    int(paper_file_match.group(1))
                )
                if resolved is None:
                    self._json({"error": "没有找到该论文的 PDF 文件"}, status=404)
                    return
                paper, file_path = resolved
                self._pdf(paper, file_path)
                return
            paper_match = re.fullmatch(r"/api/reading/papers/(\d+)", path)
            if paper_match:
                paper = self.app_state.reading_store.get_paper(
                    int(paper_match.group(1))
                )
                if not paper:
                    self._json({"error": "没有找到该论文"}, status=404)
                    return
                self._json(
                    {
                        "paper": self.app_state.reading_store.public_paper(paper),
                        "turns": self.app_state.reading_store.list_turns(
                            paper["paper_id"]
                        ),
                    }
                )
                return
            if path == "/":
                self._file("index.html", "text/html; charset=utf-8")
                return
            if path == "/app.js":
                self._file("app.js", "application/javascript; charset=utf-8")
                return
            if path == "/time.js":
                self._file("time.js", "application/javascript; charset=utf-8")
                return
            if path == "/knowledge.js":
                self._file("knowledge.js", "application/javascript; charset=utf-8")
                return
            if path == "/reading.js":
                self._file("reading.js", "application/javascript; charset=utf-8")
                return
            if path == "/styles.css":
                self._file("styles.css", "text/css; charset=utf-8")
                return
            self._json({"error": "not found"}, status=404)

        def do_HEAD(self):
            path = urlparse(self.path).path
            paper_file_match = re.fullmatch(r"/api/reading/papers/(\d+)/file", path)
            if paper_file_match:
                resolved = self.app_state.paper_file_path(
                    int(paper_file_match.group(1))
                )
                if resolved is None:
                    self._json({"error": "没有找到该论文的 PDF 文件"}, status=404)
                    return
                paper, file_path = resolved
                self._pdf(paper, file_path, head_only=True)
                return
            self._json({"error": "not found"}, status=404)

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                body = self._read_json()
                if path == "/api/chat":
                    message = str(body.get("message") or "").strip()
                    if not message:
                        self._json({"error": "message 不能为空"}, status=400)
                        return
                    reply = self.app_state.agent.chat(message)
                    self._json(
                        {
                            "reply": reply["text"],
                            "actions": reply["actions"],
                            "reminders": self.app_state.scheduler.list("pending"),
                        }
                    )
                    return
                if path == "/api/reminders":
                    conflict = self.app_state.conflicts.check(body.get("remind_at"))
                    reminder = self.app_state.scheduler.add(
                        body.get("content"),
                        body.get("remind_at"),
                        body.get("repeat_type", "once"),
                        body.get("repeat_interval", 0),
                    )
                    self._json({"reminder": reminder, "conflict": conflict}, status=201)
                    return
                if path == "/api/conflicts":
                    self._json(
                        self.app_state.conflicts.check(body.get("remind_at"))
                    )
                    return
                if path == "/api/import/parse":
                    parsed = self.app_state.notice_parser.parse(
                        body.get("text"), self.app_state.clock()
                    )
                    extras = []
                    for item in parsed["items"]:
                        item["conflict"] = self.app_state.conflicts.check(
                            item["remind_at"], extras
                        )
                        extras.append(item)
                    self._json(parsed)
                    return
                if path == "/api/import/commit":
                    created = []
                    errors = []
                    for item in body.get("items") or []:
                        try:
                            created.append(
                                self.app_state.scheduler.add(
                                    item.get("content"),
                                    item.get("remind_at"),
                                    item.get("repeat_type", "once"),
                                    item.get("repeat_interval", 0),
                                )
                            )
                        except ValueError as error:
                            errors.append(str(error))
                    self._json(
                        {"created": created, "errors": errors},
                        status=201 if created else 400,
                    )
                    return
                if path == "/api/demo":
                    reminder = self.app_state.add_demo_reminder()
                    self._json({"reminder": reminder}, status=201)
                    return
                if path == "/api/reset":
                    self.app_state.agent.reset()
                    self._json({"ok": True})
                    return
                if path == "/api/time/tasks":
                    task = self.app_state.time_store.add_task(
                        body.get("title"),
                        body.get("due_at"),
                        body.get("course", ""),
                        body.get("estimated_minutes", 45),
                        body.get("priority", 2),
                    )
                    self._json({"task": task}, status=201)
                    return
                if path == "/api/time/plan":
                    blocks = self.app_state.time_store.build_daily_plan(
                        body.get("day"),
                        body.get("start_time", "19:00"),
                        body.get("end_time", "22:00"),
                    )
                    self._json({"blocks": blocks})
                    return
                if path == "/api/schedule/import":
                    courses = self.app_state.schedule_store.import_text(
                        body.get("text")
                    )
                    self._json(
                        {"courses": courses, "count": len(courses)},
                        status=201,
                    )
                    return
                if path == "/api/schedule/reset":
                    courses = self.app_state.schedule_store.reset()
                    self._json(
                        {"courses": courses, "count": len(courses)}
                    )
                    return
                if path == "/api/time/focus/start":
                    focus = self.app_state.time_store.start_focus(
                        body.get("title", ""),
                        body.get("task_id"),
                        body.get("planned_minutes", 25),
                        now=self.app_state.clock(),
                    )
                    self._json({"focus": focus}, status=201)
                    return
                if path == "/api/knowledge/notes":
                    analysis = self.app_state.analyze_note(
                        body.get("title"),
                        body.get("content"),
                    )
                    note = self.app_state.knowledge_store.add_note(
                        body.get("title"),
                        body.get("content"),
                        body.get("course", ""),
                        analysis=analysis,
                    )
                    self._json({"note": note}, status=201)
                    return
                if path == "/api/knowledge/import-document":
                    filename = str(body.get("filename") or "").strip()
                    content = extract_material_text(
                        filename,
                        decode_upload(body.get("data_base64")),
                    )
                    default_title = os.path.splitext(os.path.basename(filename))[0]
                    title = str(body.get("title") or default_title or "课程资料").strip()
                    course = str(body.get("course") or "").strip()
                    analysis = self.app_state.analyze_note(title, content)
                    note = self.app_state.knowledge_store.add_note(
                        title,
                        content,
                        course,
                        analysis=analysis,
                    )
                    self._json(
                        {
                            "note": note,
                            "source": {
                                "filename": filename,
                                "character_count": len(content),
                            },
                            "ai_used": analysis is not None,
                        },
                        status=201,
                    )
                    return
                if path == "/api/knowledge/mistakes":
                    mistake = self.app_state.knowledge_store.add_mistake(
                        body.get("question"),
                        body.get("correct_answer"),
                        body.get("my_answer", ""),
                        body.get("course", ""),
                        body.get("topic", ""),
                        body.get("explanation", ""),
                        now=self.app_state.clock(),
                    )
                    self._json({"mistake": mistake}, status=201)
                    return
                if path == "/api/knowledge/import-mistakes":
                    filename = str(body.get("filename") or "").strip()
                    content = extract_material_text(
                        filename,
                        decode_upload(body.get("data_base64")),
                    )
                    course = str(body.get("course") or "").strip()
                    items = self.app_state.extract_mistakes(
                        content,
                        course,
                        os.path.splitext(os.path.basename(filename))[0],
                    )
                    created = [
                        self.app_state.knowledge_store.add_mistake(
                            item["question"],
                            item["correct_answer"],
                            item.get("my_answer", ""),
                            course,
                            item["topic"],
                            item.get("explanation", ""),
                            now=self.app_state.clock(),
                        )
                        for item in items
                    ]
                    self._json(
                        {
                            "mistakes": created,
                            "count": len(created),
                            "source": {"filename": filename},
                        },
                        status=201,
                    )
                    return
                if path == "/api/time/exams":
                    exam = self.app_state.time_store.add_exam(
                        body.get("name"),
                        body.get("exam_at"),
                        body.get("scope"),
                        body.get("course", ""),
                        body.get("daily_minutes", 90),
                    )
                    self._json({"exam": exam}, status=201)
                    return
                if path == "/api/reading/papers":
                    outline = self.app_state.analyze_paper(
                        body.get("title"),
                        body.get("abstract"),
                        body.get("notes", ""),
                    )
                    paper = self.app_state.reading_store.add_paper(
                        body.get("title"),
                        body.get("abstract"),
                        body.get("authors", ""),
                        body.get("venue", ""),
                        body.get("year", ""),
                        body.get("notes", ""),
                        outline=outline,
                    )
                    self._json(
                        {
                            "paper": self.app_state.reading_store.public_paper(paper)
                        },
                        status=201,
                    )
                    return
                if path == "/api/reading/import-pdf":
                    filename = os.path.basename(
                        str(body.get("filename") or "paper.pdf")
                    )
                    data = decode_upload(body.get("data_base64"))
                    extracted = extract_pdf_text(data)
                    stored_name = self.app_state.save_paper_pdf(data)
                    default_title = os.path.splitext(filename)[0]
                    title = str(
                        body.get("title")
                        or extracted.get("title")
                        or default_title
                        or "导入论文"
                    ).strip()
                    text = extracted["text"]
                    analysis = self.app_state.analyze_pdf_paper(title, text)
                    outline = (
                        analysis["outline"]
                        if analysis
                        else build_paper_outline(text)
                    )
                    notes = ""
                    if analysis:
                        if analysis["key_terms"]:
                            notes += "关键词：" + "、".join(analysis["key_terms"])
                        if analysis["reading_questions"]:
                            if notes:
                                notes += "\n"
                            notes += "阅读验证问题：\n" + "\n".join(
                                "- " + item for item in analysis["reading_questions"]
                            )
                    paper = self.app_state.reading_store.add_paper(
                        title,
                        text[:1500] or "已上传 PDF，但未提取到可用文字。",
                        body.get("authors", ""),
                        body.get("venue", ""),
                        body.get("year", ""),
                        notes,
                        outline=outline,
                        file_name=filename,
                        file_path=stored_name,
                        page_count=extracted["page_count"],
                        extracted_text=text,
                    )
                    warning = ""
                    if not text:
                        warning = "PDF 可能是扫描件，已保留预览，但无法生成正文阅读卡。"
                    elif analysis is None:
                        warning = "模型未完成分析，已使用本地规则生成基础提纲。"
                    self._json(
                        {
                            "paper": self.app_state.reading_store.public_paper(paper),
                            "ai_used": analysis is not None,
                            "character_count": len(text),
                            "warning": warning,
                        },
                        status=201,
                    )
                    return
                task_match = re.fullmatch(r"/api/time/tasks/(\d+)/done", path)
                if task_match:
                    changed = self.app_state.time_store.complete_task(
                        int(task_match.group(1))
                    )
                    if not changed:
                        self._json({"error": "没有找到该学习任务"}, status=404)
                        return
                    self._json({"ok": True})
                    return
                focus_match = re.fullmatch(
                    r"/api/time/focus/(\d+)/(pause|resume|finish)", path
                )
                if focus_match:
                    focus_id = int(focus_match.group(1))
                    action = focus_match.group(2)
                    if action == "pause":
                        focus = self.app_state.time_store.pause_focus(
                            focus_id,
                            body.get("reason"),
                            now=self.app_state.clock(),
                        )
                    elif action == "resume":
                        focus = self.app_state.time_store.resume_focus(
                            focus_id, now=self.app_state.clock()
                        )
                    else:
                        focus = self.app_state.time_store.finish_focus(
                            focus_id, now=self.app_state.clock()
                        )
                    self._json({"focus": focus})
                    return
                card_match = re.fullmatch(
                    r"/api/knowledge/cards/(\d+)/answer", path
                )
                if card_match:
                    card = self.app_state.knowledge_store.answer_card(
                        int(card_match.group(1)), bool(body.get("correct"))
                    )
                    if card is None:
                        self._json({"error": "没有找到该复习卡"}, status=404)
                        return
                    self._json({"card": card})
                    return
                mistake_match = re.fullmatch(
                    r"/api/knowledge/mistakes/(\d+)/review", path
                )
                if mistake_match:
                    mistake = self.app_state.knowledge_store.review_mistake(
                        int(mistake_match.group(1)),
                        bool(body.get("mastered", True)),
                        now=self.app_state.clock(),
                    )
                    if mistake is None:
                        self._json({"error": "没有找到该错题"}, status=404)
                        return
                    self._json({"mistake": mistake})
                    return
                exam_match = re.fullmatch(
                    r"/api/time/exams/(\d+)/generate", path
                )
                if exam_match:
                    tasks = self.app_state.time_store.generate_exam_tasks(
                        int(exam_match.group(1))
                    )
                    self._json({"tasks": tasks}, status=201)
                    return
                paper_match = re.fullmatch(
                    r"/api/reading/papers/(\d+)/status", path
                )
                if paper_match:
                    paper = self.app_state.reading_store.set_paper_status(
                        int(paper_match.group(1)), body.get("status")
                    )
                    self._json(
                        {"paper": self.app_state.reading_store.public_paper(paper)}
                    )
                    return
                ask_match = re.fullmatch(
                    r"/api/reading/papers/(\d+)/ask", path
                )
                if ask_match:
                    question = str(body.get("question") or "").strip()
                    if not question:
                        self._json({"error": "问题不能为空"}, status=400)
                        return
                    self._json(
                        self.app_state.ask_paper(
                            int(ask_match.group(1)),
                            question,
                        )
                    )
                    return
                translate_match = re.fullmatch(
                    r"/api/reading/papers/(\d+)/translate", path
                )
                if translate_match:
                    selected_text = str(body.get("text") or "").strip()
                    if not selected_text:
                        self._json({"error": "请粘贴需要翻译的原文"}, status=400)
                        return
                    self._json(
                        self.app_state.translate_paper(
                            int(translate_match.group(1)),
                            selected_text,
                        )
                    )
                    return
            except (DomainError, ValueError, TypeError) as error:
                self._json({"error": str(error)}, status=400)
                return
            self._json({"error": "not found"}, status=404)

        def do_PATCH(self):
            match = re.fullmatch(r"/api/reminders/(\d+)", urlparse(self.path).path)
            if not match:
                self._json({"error": "not found"}, status=404)
                return
            reminder_id = int(match.group(1))
            try:
                body = self._read_json()
                action = body.get("action")
                if action == "done":
                    changed = self.app_state.scheduler.mark_done(reminder_id)
                elif action == "snooze":
                    reminder = self.app_state.scheduler.snooze(
                        reminder_id, int(body.get("minutes", 10))
                    )
                    changed = reminder is not None
                else:
                    self._json({"error": "action 只能是 done 或 snooze"}, status=400)
                    return
                if not changed:
                    self._json({"error": "没有找到该提醒"}, status=404)
                    return
                self._json({"ok": True})
            except (ValueError, TypeError) as error:
                self._json({"error": str(error)}, status=400)

        def _read_json(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8") or "{}")

        def _schedule_payload(self):
            return {
                "courses": self.app_state.schedule_store.list_courses(),
                "text": self.app_state.schedule_store.export_text(),
            }

        def _file(self, name, content_type):
            path = os.path.join(self.web_root, name)
            with open(path, "rb") as handle:
                body = handle.read()
            self._send(200, content_type, body)

        def _pdf(self, paper, path, head_only=False):
            size = os.path.getsize(path)
            start = 0
            end = size - 1
            range_header = self.headers.get("Range") or ""
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
            status = 200
            if match:
                start_text, end_text = match.groups()
                if start_text:
                    start = int(start_text)
                    end = int(end_text) if end_text else end
                elif end_text:
                    start = max(0, size - int(end_text))
                if start >= size or start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", "bytes */{}".format(size))
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                end = min(end, size - 1)
                status = 206
            length = end - start + 1
            filename = paper.get("file_name") or "{}.pdf".format(paper["title"])
            disposition = "inline; filename=\"paper.pdf\"; filename*=UTF-8''{}".format(
                quote(filename)
            )
            self.send_response(status)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Length", str(length))
            self.send_header("Content-Disposition", disposition)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "private, max-age=0")
            if status == 206:
                self.send_header(
                    "Content-Range", "bytes {}-{}/{}".format(start, end, size)
                )
            self.end_headers()
            if head_only:
                return
            with open(path, "rb") as handle:
                handle.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = handle.read(min(64 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)

        def _json(self, payload, status=200):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send(status, "application/json; charset=utf-8", body)

        def _send(self, status, content_type, body):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            return

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


class SchedulerWorker(threading.Thread):
    def __init__(self, state, interval=1):
        super().__init__(daemon=True)
        self.state = state
        self.interval = interval
        self.stop_event = threading.Event()

    def run(self):
        while not self.stop_event.wait(self.interval):
            try:
                self.state.tick()
            except Exception:
                # 单次扫描失败不应结束整个提醒值守线程。
                continue

    def stop(self):
        self.stop_event.set()


def main(argv=None):
    parser = argparse.ArgumentParser(description="报时鸟 Alpha 版网页")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", default=os.path.join(APP_ROOT, "data", "deskbird.db"))
    parser.add_argument(
        "--memory", default=os.path.join(APP_ROOT, "data", "memory.json")
    )
    args = parser.parse_args(argv)

    agent = create_agent(db_path=args.db, memory_path=args.memory)
    state = AppState(agent)
    worker = SchedulerWorker(state)
    worker.start()
    server = create_server(state, args.host, args.port)
    print("报时鸟已启动: http://{}:{}/".format(args.host, args.port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        worker.stop()
        server.server_close()


if __name__ == "__main__":
    main()
