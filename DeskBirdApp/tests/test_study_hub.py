import datetime
import os
import shutil
import tempfile
import unittest

from study_hub import StudyError, StudyStore


class StudyStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = StudyStore(os.path.join(self.tmp, "study.db"))
        self.now = datetime.datetime(2026, 11, 30, 10, 0)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_daily_plan_uses_urgent_tasks(self):
        self.store.add_task("普通作业", "2026-12-03 20:00", estimated_minutes=45, priority=2)
        self.store.add_task("明天作业", "2026-12-01 20:00", estimated_minutes=60, priority=3)
        plan = self.store.build_daily_plan("2026-12-01", "19:00", "21:00")
        self.assertEqual("明天作业", plan[0]["title"])
        self.assertEqual("19:00", plan[0]["start"])

    def test_note_creates_summary_and_cards(self):
        note = self.store.add_note(
            "数据库复习",
            "事务具有原子性。事务还要保证一致性。隔离级别可以减少并发异常。",
            course="数据库",
            now=self.now,
        )
        self.assertTrue(note["summary"])
        cards = self.store.due_cards("2026-11-30")
        self.assertGreaterEqual(len(cards), 1)

    def test_answer_card_schedules_next_review(self):
        self.store.add_note("测试", "软件测试可以发现缺陷。回归测试保证修改没有破坏功能。")
        card = self.store.due_cards("2026-11-30")[0]
        updated = self.store.answer_card(card["card_id"], True, self.now)
        self.assertEqual(3, updated["interval_days"])
        self.assertEqual("2026-12-03", updated["next_review_at"])

    def test_exam_generates_study_tasks(self):
        exam = self.store.add_exam(
            "软件测试考试",
            "2026-12-05 09:00",
            "基础，黑盒，白盒，性能",
            daily_minutes=90,
            now=self.now,
        )
        tasks = self.store.generate_exam_tasks(exam["exam_id"], self.now)
        self.assertEqual(5, len(tasks))
        self.assertEqual("exam:{}".format(exam["exam_id"]), tasks[0]["source"])

    def test_paper_outline(self):
        paper = self.store.add_paper(
            "示例论文",
            "针对现有方法的问题，本文提出一种新模型。实验结果表明该方法提高了准确率。未来将研究更多数据集。",
            now=self.now,
        )
        self.assertIn("研究问题", paper["outline"])
        self.assertIn("方法", paper["outline"])
        self.assertIn("结果", paper["outline"])

    def test_rejects_empty_task(self):
        with self.assertRaises(StudyError):
            self.store.add_task("", "2026-12-01 20:00")


if __name__ == "__main__":
    unittest.main()
