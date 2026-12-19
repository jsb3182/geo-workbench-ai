"""원자료 없이 합성 문항의 분할·응답·수치 차단을 검사한다."""
from collections import Counter
from contextlib import redirect_stderr
from io import StringIO
import json
import re
import unittest
from unittest.mock import patch

from mobility_samples import read_keys, splits
import eval_tool_calling
import train_lora


class MobilityTest(unittest.TestCase):
    def test_isolated_options(self):
        for module, extra in ((train_lora, "--routes"), (eval_tool_calling, "--spatial")):
            with patch("sys.argv", ["도구", "--mobility", extra]), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as error:
                    module.main()
                self.assertEqual(error.exception.code, 2)

    def test_keys(self):
        record = ("가상도", "가온구", "2026.01.1주차")
        with patch("mobility_samples.read_rows", return_value=[(*record, 7, 8, 15)]):
            self.assertEqual(read_keys(None), {("가상도 가온구", "2026.01.1주차")})
        with patch("mobility_samples.read_rows", return_value=[(*record, 123456, 12, 123468)]):
            self.assertEqual(read_keys(None), {("가상도 가온구", "2026.01.1주차")})
        for bad in [(*record, 0, 0, 0), ("비밀123", "가온구", record[-1], 0, 0, 0),
                    ("가상도", "가온구", "2026.14.7주차", 0, 0, 0)]:
            with patch("mobility_samples.read_rows", return_value=[(*record, 1, 1, 2), bad]):
                with self.assertRaises(ValueError):
                    read_keys(None)

    def test_splits(self):
        keys = {(f"가상도 가온{chr(44032+i)}구", f"2026.{m:02}.{w}주차")
                for i in range(60) for m in range(1, 13) for w in range(1, 5)}
        train, held = splits(keys)
        self.assertEqual([train, held], list(splits(set(reversed(sorted(keys))))))
        extra, same = splits(keys, weekly=True)
        self.assertEqual(held, same)
        self.assertEqual(len(extra), 1800)
        self.assertEqual(extra, splits(keys, weekly=True)[0])
        questions = {row["messages"][1]["content"] for row in extra}
        self.assertEqual(len(questions), len(extra))
        self.assertTrue({row["messages"][1]["content"] for row in train} <= questions)
        for row in held:
            self.assertNotIn(row["messages"][1]["content"], questions)
        for pattern in (r"가온.구", r"\d{4}\.\d{2}\.\d주차"):
            a, b = [{re.search(pattern, row["messages"][1]["content"])[0] for row in split}
                    for split in (train, held)]
            self.assertTrue(a and b and not a & b)
        for rows, n in [(train, 200), (held, 40)]:
            self.assertEqual(Counter(row["category"] for row in rows),
                             {key: n for key in ("in", "out", "net", "both", "refuse")})
            self.assertEqual(len(set(r["messages"][1]["content"] for r in rows)), len(rows))
            for row in rows:
                reply = json.loads(row["messages"][-1]["content"])
                metric = row["category"]
                if metric == "refuse":
                    self.assertEqual(reply, dict(tool="refuse", arguments={}))
                else:
                    self.assertEqual(reply, dict(tool="mobility", arguments=dict(metric=metric)))
        with self.assertRaises(ValueError):
            splits({("가상도 가온구", "2026.01.1주차")})
