"""가상 발화만 사용해 학습 입력과 평가 분리 규칙을 검사한다."""
import json
import unittest

from address_samples import address_chat, select_rows, check_splits


def turn(text, name):
    return {"turns": [{"text": text, "expression": name, "address": "가상시 예제동"}]}


class AddressTest(unittest.TestCase):
    def test_copy_only(self):
        row = address_chat(turn("여기는 가상문화공원 정문 근처예요.", "가상문화공원"))
        self.assertEqual(json.loads(row["messages"][-1]["content"]), {"address": "가상문화공원"})
        self.assertNotIn("예제동", str(row))
        self.assertIsNone(address_chat(turn("도서관 쪽이에요.", "가상시청")))
        self.assertIsNone(address_chat(turn("제가 사는 가상시청 101동 102호", "가상시청")))
        self.assertIsNone(address_chat(turn("가상시청입니다 010-1111-2222", "가상시청")))

    def test_distinct(self):
        rows = [turn(f"지금 가상공원{i} 근처예요.", f"가상공원{i}") for i in range(20)]
        rows = [address_chat(row) for row in rows]
        sample = select_rows(rows * 2, 10, rows[:5])
        check_splits(sample, rows[:5])
        self.assertEqual(len(sample), 10)
        self.assertEqual(sample, select_rows(rows * 2, 10, rows[:5]))
        with self.assertRaises(ValueError):
            check_splits(sample, sample[:1])
        with self.assertRaises(ValueError):
            select_rows(rows, 19, rows[:5])
