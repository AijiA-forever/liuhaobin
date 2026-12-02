import base64
import datetime
import io
import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from unittest import mock

from pypdf import PdfWriter
from app import create_agent
from web_server import AppState, create_server


class WebServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.now = datetime.datetime(2026, 11, 23, 10, 0)
        agent = create_agent(
            db_path=os.path.join(self.tmp, "deskbird.db"),
            memory_path=os.path.join(self.tmp, "memory.json"),
            schedule_path=os.path.join(self.tmp, "schedule.json"),
            clock=lambda: self.now,
            offline=True,
        )
        self.state = AppState(agent, clock=lambda: self.now)
        self.server = create_server(self.state, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:{}".format(self.server.server_port)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def request(self, path, method="GET", body=None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            self.base + path,
            data=data,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=3) as response:
            return response.status, json.loads(response.read().decode("utf-8"))

    def test_status(self):
        status, data = self.request("/api/status")
        self.assertEqual(200, status)
        self.assertEqual(10, data["tools"])
        self.assertEqual("0.1.0-alpha.7", data["version"])
        self.assertIsNone(data["model"])
        self.assertEqual(0, data["latest_event_id"])

    def test_index_is_served(self):
        request = urllib.request.Request(self.base + "/")
        with urllib.request.urlopen(request, timeout=3) as response:
            body = response.read().decode("utf-8")
        self.assertIn("报时鸟", body)
        self.assertIn('src="/time.js"', body)
        self.assertIn('src="/knowledge.js"', body)
        self.assertIn('src="/reading.js"', body)

    def test_domain_scripts_are_served(self):
        for name in ("time.js", "knowledge.js", "reading.js"):
            request = urllib.request.Request(self.base + "/" + name)
            with urllib.request.urlopen(request, timeout=3) as response:
                self.assertEqual(200, response.status)
                self.assertIn(b"/api/", response.read())

    def test_chat_endpoint(self):
        status, data = self.request(
            "/api/chat", "POST", {"message": "帮我算一下 (3+5)*2"}
        )
        self.assertEqual(200, status)
        self.assertEqual("16", data["reply"])

    def test_create_and_complete_reminder(self):
        status, created = self.request(
            "/api/reminders",
            "POST",
            {
                "content": "交软工作业",
                "remind_at": "2026-11-24 22:00",
                "repeat_type": "once",
                "repeat_interval": 0,
            },
        )
        self.assertEqual(201, status)
        reminder_id = created["reminder"]["reminder_id"]
        status, _ = self.request(
            "/api/reminders/{}".format(reminder_id),
            "PATCH",
            {"action": "done"},
        )
        self.assertEqual(200, status)
        self.assertEqual([], self.state.scheduler.list("pending"))

    def test_due_event_is_returned_once(self):
        self.state.scheduler.add("演示", "2026-11-23 10:00")
        self.state.tick(self.now)
        _, data = self.request("/api/events?after=0")
        self.assertEqual(1, len(data["events"]))
        _, again = self.request("/api/events?after=1")
        self.assertEqual([], again["events"])

    def test_tools_are_ten(self):
        _, data = self.request("/api/tools")
        names = [item["function"]["name"] for item in data["tools"]]
        self.assertEqual(10, len(names))
        self.assertIn("schedule_query", names)

    def test_conflict_endpoint(self):
        status, data = self.request(
            "/api/conflicts", "POST", {"remind_at": "2026-12-02 09:00"}
        )
        self.assertEqual(200, status)
        self.assertEqual("course", data["conflicts"][0]["type"])
        self.assertIsNotNone(data["suggested_time"])

    def test_parse_notice_endpoint(self):
        status, data = self.request(
            "/api/import/parse",
            "POST",
            {"text": "周五 23:59 提交报告\n12月3日 10:00 考试"},
        )
        self.assertEqual(200, status)
        self.assertEqual(2, len(data["items"]))

    def test_commit_notice_endpoint(self):
        _, parsed = self.request(
            "/api/import/parse",
            "POST",
            {"text": "周五 23:59 提交报告\n12月3日 10:00 考试"},
        )
        status, data = self.request(
            "/api/import/commit",
            "POST",
            {"items": parsed["items"]},
        )
        self.assertEqual(201, status)
        self.assertEqual(2, len(data["created"]))
        self.assertEqual(2, len(self.state.scheduler.list("pending")))

    def test_learning_domain_overviews(self):
        status, time_data = self.request("/api/time/overview")
        self.assertEqual(200, status)
        self.assertEqual(
            {"reminders", "tasks", "exams", "focus", "schedule"},
            set(time_data),
        )
        self.assertEqual([], time_data["tasks"])
        _, knowledge_data = self.request("/api/knowledge/overview")
        self.assertEqual(
            {"notes", "cards", "mistakes", "weak_points"},
            set(knowledge_data),
        )
        self.assertEqual([], knowledge_data["notes"])
        _, reading_data = self.request("/api/reading/overview")
        self.assertEqual({"papers"}, set(reading_data))
        self.assertEqual([], reading_data["papers"])

    def test_create_task_and_generate_plan(self):
        _, created = self.request(
            "/api/time/tasks",
            "POST",
            {
                "title": "复习数据库",
                "course": "数据库",
                "due_at": "2026-12-01 20:00",
                "estimated_minutes": 60,
                "priority": 3,
            },
        )
        self.assertTrue(created["task"]["task_id"])
        _, plan = self.request(
            "/api/time/plan",
            "POST",
            {
                "day": "2026-12-01",
                "start_time": "19:00",
                "end_time": "21:00",
            },
        )
        self.assertEqual("复习数据库", plan["blocks"][0]["title"])

    def test_create_note_and_get_review_cards(self):
        _, created = self.request(
            "/api/knowledge/notes",
            "POST",
            {
                "title": "软件测试",
                "course": "软件工程",
                "content": "黑盒测试关注输入输出。白盒测试关注代码结构。",
            },
        )
        self.assertTrue(created["note"]["note_id"])
        _, overview = self.request("/api/knowledge/overview")
        self.assertGreaterEqual(len(overview["cards"]), 1)

    def test_import_docx_to_review_cards(self):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr(
                "word/document.xml",
                '<w:document xmlns:w="urn:w"><w:body>'
                "<w:p><w:r><w:t>黑盒测试关注输入输出。</w:t></w:r></w:p>"
                "<w:p><w:r><w:t>白盒测试关注代码结构。</w:t></w:r></w:p>"
                "</w:body></w:document>",
            )
        status, created = self.request(
            "/api/knowledge/import-document",
            "POST",
            {
                "filename": "软件测试.docx",
                "course": "软件工程",
                "data_base64": base64.b64encode(output.getvalue()).decode("ascii"),
            },
        )
        self.assertEqual(201, status)
        self.assertEqual("软件测试", created["note"]["title"])
        self.assertGreater(created["source"]["character_count"], 0)
        _, overview = self.request("/api/knowledge/overview")
        self.assertGreaterEqual(len(overview["cards"]), 1)

    def test_import_pdf_to_review_cards(self):
        with mock.patch(
            "content_importer.extract_pdf_text",
            return_value={
                "title": "PDF 课件",
                "page_count": 2,
                "text": "黑盒测试关注输入输出。白盒测试关注代码结构。",
            },
        ):
            status, created = self.request(
                "/api/knowledge/import-document",
                "POST",
                {
                    "filename": "软件测试课件.pdf",
                    "course": "软件工程",
                    "data_base64": base64.b64encode(b"%PDF-test").decode("ascii"),
                },
            )
        self.assertEqual(201, status)
        self.assertEqual("软件测试课件", created["note"]["title"])
        self.assertGreater(created["source"]["character_count"], 0)

    def test_generate_exam_tasks(self):
        _, created = self.request(
            "/api/time/exams",
            "POST",
            {
                "name": "软件测试考试",
                "course": "软件工程",
                "exam_at": "2026-12-05 09:00",
                "scope": "基础，黑盒，白盒",
                "daily_minutes": 60,
            },
        )
        _, tasks = self.request(
            "/api/time/exams/{}/generate".format(
                created["exam"]["exam_id"]
            ),
            "POST",
            {},
        )
        self.assertGreaterEqual(len(tasks["tasks"]), 1)

    def test_create_paper(self):
        status, data = self.request(
            "/api/reading/papers",
            "POST",
            {
                "title": "示例论文",
                "abstract": "针对问题，本文提出新方法。实验结果表明准确率提高。",
                "authors": "张三",
                "year": "2026",
            },
        )
        self.assertEqual(201, status)
        self.assertIn("方法：", data["paper"]["outline"])

    def test_import_pdf_and_serve_range_preview(self):
        output = io.BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=300, height=400)
        writer.write(output)
        status, data = self.request(
            "/api/reading/import-pdf",
            "POST",
            {
                "filename": "测试论文.pdf",
                "title": "PDF 导入测试",
                "data_base64": base64.b64encode(output.getvalue()).decode("ascii"),
            },
        )
        self.assertEqual(201, status)
        paper_id = data["paper"]["paper_id"]
        self.assertEqual("测试论文.pdf", data["paper"]["file_name"])
        request = urllib.request.Request(
            self.base + "/api/reading/papers/{}/file".format(paper_id),
            headers={"Range": "bytes=0-3"},
        )
        with urllib.request.urlopen(request, timeout=3) as response:
            self.assertEqual(206, response.status)
            self.assertEqual(b"%PDF", response.read())

    def test_paper_question_endpoint_updates_outline_and_history(self):
        paper = self.state.reading_store.add_paper(
            "问答测试",
            "测试摘要",
            outline=["研究问题：原问题"],
            extracted_text="论文正文说明主动提醒可以减少遗忘。",
        )
        self.state.agent.mode = "llm"
        response = {
            "answer": "主动提醒可以减少遗忘。",
            "outline": ["研究问题：原问题", "主要结果：减少遗忘"],
        }
        with mock.patch(
            "web_server.llm_features.answer_paper_question",
            return_value=response,
        ):
            status, data = self.request(
                "/api/reading/papers/{}/ask".format(paper["paper_id"]),
                "POST",
                {"question": "结论是什么？"},
            )
        self.assertEqual(200, status)
        self.assertIn("减少遗忘", data["paper"]["outline"])
        self.assertEqual(
            1,
            len(self.state.reading_store.list_turns(paper["paper_id"])),
        )

    def test_conversation_history_persists(self):
        self.request("/api/chat", "POST", {"message": "我叫刘浩彬"})
        _, data = self.request("/api/conversation")
        self.assertEqual("user", data["messages"][0]["role"])
        self.assertIn("刘浩彬", data["messages"][0]["content"])
        self.assertEqual("assistant", data["messages"][1]["role"])

    def test_schedule_import_updates_query_and_conflict_check(self):
        status, data = self.request(
            "/api/schedule/import",
            "POST",
            {"text": "周一 09:00-10:30 数据结构 @实验楼 101"},
        )
        self.assertEqual(201, status)
        self.assertEqual(1, data["count"])
        _, overview = self.request("/api/time/overview")
        self.assertEqual("数据结构", overview["schedule"][0]["name"])
        _, reply = self.request(
            "/api/chat",
            "POST",
            {"message": "周一有什么课"},
        )
        self.assertIn("数据结构", reply["reply"])
        _, conflict = self.request(
            "/api/conflicts",
            "POST",
            {"remind_at": "2026-11-23 09:30"},
        )
        self.assertEqual("course", conflict["conflicts"][0]["type"])

    def test_focus_session_endpoints(self):
        status, created = self.request(
            "/api/time/focus/start",
            "POST",
            {"title": "复习数据库", "planned_minutes": 45},
        )
        self.assertEqual(201, status)
        focus_id = created["focus"]["focus_id"]
        _, paused = self.request(
            "/api/time/focus/{}/pause".format(focus_id),
            "POST",
            {"reason": "回复消息"},
        )
        self.assertEqual("paused", paused["focus"]["status"])
        _, resumed = self.request(
            "/api/time/focus/{}/resume".format(focus_id),
            "POST",
            {},
        )
        self.assertEqual("running", resumed["focus"]["status"])
        _, finished = self.request(
            "/api/time/focus/{}/finish".format(focus_id),
            "POST",
            {},
        )
        self.assertEqual("completed", finished["focus"]["status"])

    def test_mistake_endpoint_creates_weak_point(self):
        status, created = self.request(
            "/api/knowledge/mistakes",
            "POST",
            {
                "question": "事务的原子性是什么？",
                "correct_answer": "全部成功或全部失败",
                "my_answer": "部分成功",
                "course": "数据库",
                "topic": "事务",
            },
        )
        self.assertEqual(201, status)
        mistake_id = created["mistake"]["mistake_id"]
        _, overview = self.request("/api/knowledge/overview")
        self.assertEqual("事务", overview["weak_points"][0]["topic"])
        _, reviewed = self.request(
            "/api/knowledge/mistakes/{}/review".format(mistake_id),
            "POST",
            {"mastered": True},
        )
        self.assertEqual("mastered", reviewed["mistake"]["status"])
        _, after_review = self.request("/api/knowledge/overview")
        self.assertEqual([], after_review["weak_points"])


if __name__ == "__main__":
    unittest.main()
