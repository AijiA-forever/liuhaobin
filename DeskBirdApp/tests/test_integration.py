import datetime
import os
import shutil
import tempfile
import unittest
from unittest import mock

from app import create_agent
from planner import OfflinePlanner
from reminder_planner import ReminderPlanner


class IntegrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.agent = create_agent(
            db_path=os.path.join(self.tmp, "deskbird.db"),
            memory_path=os.path.join(self.tmp, "memory.json"),
            schedule_path=os.path.join(self.tmp, "schedule.json"),
            clock=lambda: datetime.datetime(2026, 11, 23, 10, 0),
            offline=True,
        )

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_add_then_list_reminder(self):
        reply = self.agent.chat("提醒我 明天 22:00 交软工作业")
        self.assertTrue(reply["actions"][0]["ok"])
        listing = self.agent.chat("今天有什么提醒")
        self.assertIn("交软工作业", listing["text"])

    def test_old_calculator_still_works(self):
        reply = self.agent.chat("帮我算一下 (3+5)*2")
        self.assertEqual("16", reply["text"])

    def test_fullwidth_calculator_expression(self):
        reply = self.agent.chat("帮我算一下 （３＋５）＊２")
        self.assertEqual("16", reply["text"])

    def test_schedule_query(self):
        reply = self.agent.chat("明天有什么课")
        self.assertIn("课表", reply["text"])
        self.assertEqual("schedule_query", reply["actions"][0]["tool"])

    def test_chinese_ordinal_is_equivalent_to_arabic_number(self):
        self.agent.chat("记一下 买牛奶")
        reply = self.agent.chat("完成第一条")
        self.assertIn("已完成第 1 条", reply["text"])

    def test_tool_count_stays_at_ten(self):
        names = [item["function"]["name"] for item in self.agent.toolbox.schemas()]
        self.assertEqual(10, len(names))
        self.assertIn("schedule_query", names)

    def test_api_key_switches_agent_to_llm_planner(self):
        with mock.patch.dict(
            "os.environ",
            {
                "DESKBIRD_LLM_API_KEY": "test-key",
                "DESKBIRD_LLM_MODEL": "test-model",
            },
        ):
            agent = create_agent(
                db_path=os.path.join(self.tmp, "llm.db"),
                memory_path=os.path.join(self.tmp, "llm-memory.json"),
                schedule_path=os.path.join(self.tmp, "llm-schedule.json"),
            )
        self.assertEqual("llm", agent.mode)
        self.assertEqual("LLMPlanner", agent.planner.base.__class__.__name__)

    def test_failed_model_request_falls_back_to_offline_rules(self):
        class FailedModel:
            def respond(self, _text, _memory):
                return {"text": "调用大模型失败: 网络错误", "actions": []}

        planner = ReminderPlanner(
            self.agent.toolbox,
            base_planner=FailedModel(),
            fallback_planner=OfflinePlanner(self.agent.toolbox),
        )
        reply = planner.respond("帮我算一下 2+2", self.agent.memory)
        self.assertIn("已切换到离线模式", reply["text"])
        self.assertIn("4", reply["text"])

    def test_due_reminder_returns_notification(self):
        self.agent.chat("提醒我 明天 22:00 交软工作业")
        sent = []
        self.agent.scheduler.tick(
            datetime.datetime(2026, 11, 24, 22, 0), notify=sent.append
        )
        self.assertEqual("交软工作业", sent[0]["content"])


if __name__ == "__main__":
    unittest.main()
