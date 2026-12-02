import datetime
import unittest
from unittest import mock

from bootstrap import ensure_agent_project_on_path

ensure_agent_project_on_path()

import llm_features  # noqa: E402


class LLMFeaturesTest(unittest.TestCase):
    def test_note_analysis_parses_structured_json(self):
        response = {
            "content": (
                '{"summary":"事务摘要","keywords":["原子性"],'
                '"cards":[{"question":"问题","answer":"答案"}]}'
            )
        }
        with mock.patch.object(llm_features.llm, "chat", return_value=response):
            result = llm_features.analyze_note("事务", "原子性内容")
        self.assertEqual("事务摘要", result["summary"])
        self.assertEqual(["原子性"], result["keywords"])
        self.assertEqual("问题", result["cards"][0]["question"])

    def test_reminder_parser_validates_model_result(self):
        response = {
            "content": (
                '{"content":"交作业","remind_at":"2026-12-03 22:00",'
                '"repeat_type":"once","repeat_interval":0}'
            )
        }
        with mock.patch.object(llm_features.llm, "chat", return_value=response):
            result = llm_features.parse_reminder(
                "下周找时间提醒我交作业",
                datetime.datetime(2026, 12, 1, 10, 0),
            )
        self.assertEqual("2026-12-03 22:00", result["remind_at"])
        self.assertEqual("once", result["repeat_type"])


if __name__ == "__main__":
    unittest.main()
