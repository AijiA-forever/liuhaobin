import os
import shutil
import tempfile
import unittest

from schedule import ScheduleError, ScheduleStore, parse_schedule_text


class ScheduleStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = ScheduleStore(os.path.join(self.tmp, "schedule.json"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_import_text_and_reload(self):
        self.store.import_text(
            "\ufeff星期,开始,结束,课程,地点\n"
            "周二 14:00-15:30 线性代数 @教学楼 201\n"
            "周四,10:00,11:30,英语,外语楼 105"
        )
        reloaded = ScheduleStore(os.path.join(self.tmp, "schedule.json"))
        self.assertEqual(2, len(reloaded.list_courses()))
        self.assertEqual("线性代数", reloaded.courses_for_day("周二")[0][2])

    def test_rejects_invalid_time_order(self):
        with self.assertRaises(ScheduleError):
            parse_schedule_text("周一 10:00-09:00 错误课程")

    def test_reset_restores_sample_schedule(self):
        self.store.import_text("周一 09:00-10:00 临时课程")
        self.store.reset()
        self.assertGreater(len(self.store.list_courses()), 1)


if __name__ == "__main__":
    unittest.main()
