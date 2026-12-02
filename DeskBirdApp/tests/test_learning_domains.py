import datetime
import os
import shutil
import tempfile
import unittest

from study_common import DomainError
from knowledge_hub import KnowledgeStore
from reading_hub import ReadingStore
from time_hub import TimeStore


class LearningDomainsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        db_path = os.path.join(self.tmp, "study.db")
        self.time_store = TimeStore(db_path)
        self.knowledge_store = KnowledgeStore(db_path)
        self.reading_store = ReadingStore(db_path)
        self.now = datetime.datetime(2026, 11, 30, 10, 0)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_daily_plan_uses_urgent_tasks(self):
        self.time_store.add_task(
            "普通作业", "2026-12-03 20:00", estimated_minutes=45, priority=2
        )
        self.time_store.add_task(
            "明天作业", "2026-12-01 20:00", estimated_minutes=60, priority=3
        )
        plan = self.time_store.build_daily_plan("2026-12-01", "19:00", "21:00")
        self.assertEqual("明天作业", plan[0]["title"])
        self.assertEqual("19:00", plan[0]["start"])

    def test_note_creates_summary_and_cards(self):
        note = self.knowledge_store.add_note(
            "数据库复习",
            "事务具有原子性。事务还要保证一致性。隔离级别可以减少并发异常。",
            course="数据库",
            now=self.now,
        )
        self.assertTrue(note["summary"])
        cards = self.knowledge_store.due_cards("2026-11-30")
        self.assertGreaterEqual(len(cards), 1)

    def test_note_accepts_validated_model_analysis(self):
        note = self.knowledge_store.add_note(
            "数据库事务",
            "事务具有原子性。",
            course="数据库",
            now=self.now,
            analysis={
                "summary": "模型摘要",
                "keywords": ["原子性", "事务"],
                "cards": [
                    {"question": "事务的原子性是什么？", "answer": "全部成功或失败"}
                ],
            },
        )
        self.assertEqual("模型摘要", note["summary"])
        cards = self.knowledge_store.due_cards("2026-11-30")
        self.assertEqual("事务的原子性是什么？", cards[0]["question"])

    def test_note_keeps_focus_levels_on_review_cards(self):
        note = self.knowledge_store.add_note(
            "数据库事务",
            "事务具有原子性和隔离性。",
            analysis={
                "summary": "事务重点",
                "keywords": ["事务", "隔离性"],
                "focus_points": ["原子性与隔离性的区别"],
                "optional_points": ["数据库发展历史"],
                "cards": [
                    {
                        "question": "事务的原子性是什么？",
                        "answer": "全部成功或全部失败",
                        "importance": "high",
                        "reason": "核心定义",
                    },
                    {
                        "question": "事务有哪些扩展背景？",
                        "answer": "补充材料",
                        "importance": "low",
                        "reason": "了解即可",
                    },
                ],
            },
            now=self.now,
        )
        self.assertIn("原子性", note["focus_points"])
        cards = self.knowledge_store.due_cards("2026-11-30")
        self.assertEqual("high", cards[0]["importance"])
        self.assertEqual("核心定义", cards[0]["importance_reason"])

    def test_answer_card_schedules_next_review(self):
        self.knowledge_store.add_note(
            "测试",
            "软件测试可以发现缺陷。回归测试保证修改没有破坏功能。",
            now=self.now,
        )
        card = self.knowledge_store.due_cards("2026-11-30")[0]
        updated = self.knowledge_store.answer_card(card["card_id"], True, self.now)
        self.assertEqual(3, updated["interval_days"])
        self.assertEqual("2026-12-03", updated["next_review_at"])

    def test_exam_generates_study_tasks(self):
        exam = self.time_store.add_exam(
            "软件测试考试",
            "2026-12-05 09:00",
            "基础，黑盒，白盒，性能",
            daily_minutes=90,
            now=self.now,
        )
        tasks = self.time_store.generate_exam_tasks(exam["exam_id"], self.now)
        self.assertEqual(5, len(tasks))
        self.assertEqual("exam:{}".format(exam["exam_id"]), tasks[0]["source"])

    def test_paper_outline(self):
        paper = self.reading_store.add_paper(
            "示例论文",
            "针对现有方法的问题，本文提出一种新模型。实验结果表明该方法提高了准确率。未来将研究更多数据集。",
            now=self.now,
        )
        self.assertIn("研究问题", paper["outline"])
        self.assertIn("方法", paper["outline"])
        self.assertIn("结果", paper["outline"])

    def test_paper_accepts_validated_model_outline(self):
        paper = self.reading_store.add_paper(
            "模型论文",
            "摘要内容。",
            outline=["研究问题：问题", "方法：方法"],
            now=self.now,
        )
        self.assertEqual("研究问题：问题\n方法：方法", paper["outline"])

    def test_paper_turns_and_outline_updates_are_saved(self):
        paper = self.reading_store.add_paper(
            "动态阅读卡",
            "摘要",
            outline=["研究问题：原问题"],
            now=self.now,
        )
        self.reading_store.add_turn(
            paper["paper_id"],
            "ask",
            "核心方法是什么？",
            "核心方法是图神经网络。",
            now=self.now,
        )
        updated = self.reading_store.set_outline(
            paper["paper_id"],
            ["研究问题：原问题", "核心方法：图神经网络"],
        )
        self.assertIn("图神经网络", updated["outline"])
        turns = self.reading_store.list_turns(paper["paper_id"])
        self.assertEqual("核心方法是什么？", turns[0]["question"])

    def test_rejects_empty_task(self):
        with self.assertRaises(DomainError):
            self.time_store.add_task("", "2026-12-01 20:00")

    def test_focus_pauses_resumes_and_tracks_interruptions(self):
        focus = self.time_store.start_focus(
            "复习数据库", planned_minutes=45, now=self.now
        )
        paused = self.time_store.pause_focus(
            focus["focus_id"],
            "回复消息",
            now=self.now + datetime.timedelta(minutes=10),
        )
        self.assertEqual("paused", paused["status"])
        self.assertEqual(600, paused["actual_seconds"])
        resumed = self.time_store.resume_focus(
            focus["focus_id"], now=self.now + datetime.timedelta(minutes=20)
        )
        self.assertEqual("running", resumed["status"])
        completed = self.time_store.finish_focus(
            focus["focus_id"], now=self.now + datetime.timedelta(minutes=40)
        )
        self.assertEqual(1800, completed["actual_seconds"])
        self.assertEqual(1, completed["interruption_count"])

    def test_focus_rejects_a_second_active_session(self):
        self.time_store.start_focus("第一轮", now=self.now)
        with self.assertRaises(DomainError):
            self.time_store.start_focus("第二轮", now=self.now)

    def test_mistakes_and_wrong_cards_form_weak_points(self):
        self.knowledge_store.add_mistake(
            "事务的原子性是什么？",
            "全部成功或全部失败",
            my_answer="部分成功",
            course="数据库",
            topic="数据库复习",
            now=self.now,
        )
        self.knowledge_store.add_note(
            "数据库复习",
            "事务具有原子性。事务还要保证一致性。",
            course="数据库",
            now=self.now,
        )
        card = self.knowledge_store.due_cards("2026-11-30")[0]
        self.knowledge_store.answer_card(card["card_id"], False, self.now)
        weak = self.knowledge_store.weak_points()
        self.assertEqual("数据库复习", weak[0]["topic"])
        self.assertEqual(1, weak[0]["mistake_count"])
        self.assertEqual(1, weak[0]["wrong_card_count"])
        self.assertEqual(3, weak[0]["score"])


if __name__ == "__main__":
    unittest.main()
