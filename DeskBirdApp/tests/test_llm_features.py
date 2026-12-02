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

    def test_note_analysis_keeps_importance_and_focus_levels(self):
        response = {
            "content": (
                '{"summary":"事务摘要","keywords":["原子性"],'
                '"focus_points":["原子性与隔离性"],"optional_points":["发展历史"],'
                '"cards":[{"question":"问题","answer":"答案",'
                '"importance":"high","reason":"核心定义"}]}'
            )
        }
        with mock.patch.object(llm_features.llm, "chat", return_value=response):
            result = llm_features.analyze_note("事务", "原子性内容")
        self.assertEqual("high", result["cards"][0]["importance"])
        self.assertEqual(["原子性与隔离性"], result["focus_points"])
        self.assertEqual(["发展历史"], result["optional_points"])

    def test_extracts_only_complete_mistakes(self):
        response = {
            "content": (
                '{"mistakes":[{"topic":"事务","question":"原子性是什么？",'
                '"my_answer":"部分成功","correct_answer":"全部成功或失败",'
                '"explanation":"原子性要求不可分割"},'
                '{"topic":"空题"}]}'
            )
        }
        with mock.patch.object(llm_features.llm, "chat", return_value=response):
            result = llm_features.extract_mistakes("错题材料", course="数据库")
        self.assertEqual(1, len(result))
        self.assertEqual("全部成功或失败", result[0]["correct_answer"])

    def test_paper_question_returns_answer_and_updated_outline(self):
        response = {
            "content": (
                '{"answer":"核心创新是动态提醒。",'
                '"outline":["研究问题：易被忽略","核心方法：主动提醒"]}'
            )
        }
        with mock.patch.object(llm_features.llm, "chat", return_value=response):
            result = llm_features.answer_paper_question(
                "报时鸟",
                "论文正文",
                "研究问题：提醒容易被忽略",
                [],
                "核心创新是什么？",
            )
        self.assertIn("动态提醒", result["answer"])
        self.assertIn("核心方法", result["outline"][1])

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
