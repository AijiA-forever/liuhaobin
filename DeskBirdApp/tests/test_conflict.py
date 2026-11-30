import datetime
import os
import shutil
import tempfile
import unittest

from conflict import ConflictChecker
from reminder_scheduler import ReminderScheduler


class ConflictCheckerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.scheduler = ReminderScheduler(os.path.join(self.tmp, "test.db"))
        self.checker = ConflictChecker(self.scheduler)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_no_conflict(self):
        result = self.checker.check("2026-12-01 20:00")
        self.assertEqual([], result["conflicts"])
        self.assertIsNone(result["suggested_time"])

    def test_reminder_conflict_and_suggestion(self):
        self.scheduler.add("开会", "2026-12-01 20:00")
        result = self.checker.check("2026-12-01 20:00")
        self.assertEqual("reminder", result["conflicts"][0]["type"])
        self.assertEqual("2026-12-01 20:30", result["suggested_time"])

    def test_course_conflict(self):
        result = self.checker.check("2026-12-02 09:00")
        self.assertEqual("course", result["conflicts"][0]["type"])
        self.assertIsNotNone(result["suggested_time"])

    def test_conflict_between_imported_items(self):
        extra = [{"content": "交作业", "remind_at": "2026-12-01 20:00"}]
        result = self.checker.check("2026-12-01 20:00", extra)
        self.assertEqual("交作业", result["conflicts"][0]["title"])


if __name__ == "__main__":
    unittest.main()
