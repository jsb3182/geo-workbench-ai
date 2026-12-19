"""원자료 없이 합성 문항의 분할·응답·수치 차단을 검사한다."""
from collections import Counter
from contextlib import redirect_stderr
from difflib import SequenceMatcher
from io import StringIO
import json
import re
import unittest
from unittest.mock import patch

from mobility_samples import read_keys, splits
import eval_tool_calling
import train_lora


def sample_keys():
    return {(f"가상도 가온{chr(44032+i)}구", f"2026.{m:02}.{w}주차")
            for i in range(60) for m in range(1, 13) for w in range(1, 5)}


class MobilityTest(unittest.TestCase):
    def test_error_summary(self):
        from mobility_samples import HELD
        report = eval_tool_calling.mobility_error
        query = "가상도 가온구 " + HELD["refuse"][1]
        net = '{"tool":"mobility","arguments":{"metric":"net"}}'
        self.assertEqual(report("refuse", query, net), "refuse#2 → net")
        self.assertEqual(report("refuse", query, "실제 응답 비공개"), "refuse#2 → other")
        self.assertEqual(report("both", "알 수 없는 질의", net), "both#? → net")
        self.assertEqual(report("both", "", '{"tool":"refuse","arguments":{}}'), "both#? → refuse")

    def test_boundary_questions_are_new(self):
        from mobility_samples import BOUNDARIES, CONVERSATION, HELD, TRAIN, WEEKLY
        from mobility_check import QUESTIONS
        from test_mobility_holdout import HELD_QUESTIONS, compact
        # 문장 부호·띄어쓰기를 지워도 기존 질문을 되풀이하지 않는다.
        old = {compact(q) for group in (TRAIN, WEEKLY) for cluster in group.values() for q in cluster}
        tests = {compact(q) for group in (HELD, QUESTIONS, HELD_QUESTIONS)
                 for cluster in group.values() for q in cluster}
        for group in (*BOUNDARIES.values(), *CONVERSATION.values()):
            for text in group:
                x = compact(text)
                self.assertTrue(x and x not in old, text)
                for y in tests:
                    self.assertNotIn(y, x, text)
                    self.assertNotIn(x, y, text)
                    self.assertLess(SequenceMatcher(None, x, y).ratio(), 0.72, text)
                old.add(x)

    def check_extension(self, options, flag, counts):
        keys = sample_keys()
        before, test = splits(keys, **options)
        options[flag] = True
        after, held = splits(keys, **options)
        self.assertEqual(held, test)
        self.assertEqual(after, splits(keys, **options)[0])
        self.assertEqual(len({r["messages"][1]["content"] for r in after}), len(after))
        keyed = {r["messages"][1]["content"]: r for r in after}
        for row in before:
            self.assertEqual(keyed.pop(row["messages"][1]["content"]), row)
        self.assertEqual(Counter(r["category"] for r in keyed.values()), counts)
        for row in keyed.values():
            label = row["category"]
            expected = (dict(tool="refuse", arguments={}) if label == "refuse"
                        else dict(tool="mobility", arguments=dict(metric=label)))
            self.assertEqual(json.loads(row["messages"][-1]["content"]), expected)
        for pattern in (r"가온.구", r"\d{4}\.\d{2}\.\d주차"):
            a, b = [{re.search(pattern, row["messages"][1]["content"])[0] for row in split}
                    for split in (after, held)]
            self.assertTrue(a and b and not a & b)

    def test_boundary_splits(self):
        self.check_extension({"weekly": True}, "boundaries",
                             {"in": 64, "out": 64, "net": 64, "both": 64, "refuse": 512})
        with self.assertRaises(ValueError):
            splits(sample_keys(), boundaries=True)
        with patch("sys.argv", ["도구", "--mobility", "--boundaries"]), redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit) as error:
                train_lora.main()
            self.assertEqual(error.exception.code, 2)

    def test_isolated_options(self):
        for module, extra in ((train_lora, "--routes"), (eval_tool_calling, "--spatial")):
            with patch("sys.argv", ["도구", "--mobility", extra]), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as error:
                    module.main()
                self.assertEqual(error.exception.code, 2)

    def test_conversation_is_additive(self):
        self.check_extension({"weekly": True, "boundaries": True}, "conversation",
                             {"in": 96, "out": 144, "net": 144, "both": 96, "refuse": 288})
        with self.assertRaises(ValueError):
            splits(sample_keys(), weekly=True, conversation=True)
        with patch("sys.argv", ["도구", "--mobility", "--conversation"]), redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit) as error:
                train_lora.main()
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
        keys = sample_keys()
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
