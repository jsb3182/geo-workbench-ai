"""챗봇은 검증된 구간 정보만 조회하며 경로와 보고서 값을 구분한다."""
from unittest import TestCase
from ktdb_chat import KTDBChat


class KTDBChatTest(TestCase):
    def setUp(self):
        sizes = {"11": {"22": 205, "33": 990}, "22": {"33": 210}, "33": {}}
        rows = [dict(origin="수림시", destination="나루군", meters=1600, previous=1200, table="6-4")]
        self.chat = KTDBChat(rows, sizes)

    def test_path(self):
        data = self.chat.answer(dict(origin="11", destination="33"))
        self.assertEqual(data["meters"], 415)
        self.assertEqual([s["to"] for s in data["steps"]], ["22", "33"])
        with self.assertRaises(ValueError):
            self.chat.answer(dict(origin="33", destination="11"))

    def test_examples(self):
        self.assertEqual(self.chat.info()["regions"], [["수림시", "나루군"]])

    def test_report(self):
        data = self.chat.answer(dict(origin="수림시", destination="나루군"))
        self.assertEqual(data["meters"], 1600)
        self.assertEqual(data["table"], "6-4")
        self.assertFalse(data["steps"])
        with self.assertRaises(ValueError):
            self.chat.answer(dict(origin="나루군", destination="수림시"))
