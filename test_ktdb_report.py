"""통행거리 표에서 방향, 연도, 품질 기준과 질의 분리를 점검한다."""
import json
import unittest

from ktdb_report import extract_rows, report_questions, lookup


class ReportTest(unittest.TestCase):
    def test_rows(self):
        rows = extract_rows("""가상도 새봄시 다온도 은하군 85.0 83.8 -1.2 -1.4
다온도 은하군 가상도 새봄시 86.0 84.0 -2.0 -2.3
새봄도 해별시 가온도 바다군 120.0 115.6 -20.8 -2.3""", "6-4")
        self.assertEqual(len(rows), 2)
        self.assertEqual(lookup(rows, "새봄시", "은하군")["meters"], 83800)
        self.assertEqual(lookup(rows, "은하군", "새봄시")["meters"], 84000)
        self.assertIsNone(lookup(rows, "수림시", "은하군"))

    def test_held(self):
        rows = extract_rows("\n".join(f"서울특별시 예제{i}구 테스트도 연습군 12.0 13.0 +1.0 8.3" for i in range(15)), "6-5")
        train, test = report_questions(rows)
        def pairs(group):
            return {tuple(json.loads(x["messages"][2]["content"])["arguments"].values()) for x in group}
        self.assertTrue(train and test)
        self.assertFalse(pairs(train) & pairs(test))
