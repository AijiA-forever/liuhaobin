import datetime
import unittest

from notice_parser import NoticeParser


class NoticeParserTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime.datetime(2026, 11, 30, 10, 0)
        self.parser = NoticeParser()

    def test_parses_multiple_notices(self):
        text = (
            "周五 23:59 前提交数据库实验报告\n"
            "12月3日 10:00 软件测试考试"
        )
        result = self.parser.parse(text, self.now)
        self.assertEqual(2, len(result["items"]))
        self.assertEqual("提交数据库实验报告", result["items"][0]["content"])
        self.assertEqual("2026-12-04 23:59", result["items"][0]["remind_at"])
        self.assertEqual("软件测试考试", result["items"][1]["content"])

    def test_parses_daily_statement(self):
        result = self.parser.parse("每天 21:00 背单词", self.now)
        self.assertEqual("daily", result["items"][0]["repeat_type"])

    def test_reports_unparsed_line(self):
        result = self.parser.parse("请同学们认真复习", self.now)
        self.assertEqual([], result["items"])
        self.assertEqual(["请同学们认真复习"], result["unparsed"])


if __name__ == "__main__":
    unittest.main()
