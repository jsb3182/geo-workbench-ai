"""어순과 동의어를 바꾼 문장이 별도 평가 질문과 겹치지 않는지 확인한다."""
import json
import unittest
from collections import Counter
from generate import generate, LAYERS
from address_samples import road_rows
from challenge import questions
from variants import variants


class VariantsTest(unittest.TestCase):
    def test_holdout(self):
        train = variants()
        self.assertEqual(train, variants())
        test = generate()[1] + list(road_rows(200, 24)) + questions()
        self.assertEqual(len(train), 1200)
        prompts = {r["messages"][1]["content"] for r in train}
        self.assertEqual(len(prompts), len(train))
        self.assertFalse(prompts & {r["messages"][1]["content"] for r in test})

    def test_targets(self):
        tools = Counter()
        for row in variants():
            _, user, bot = row["messages"]
            q = user["content"]
            data = json.loads(bot["content"])
            name, args = data["tool"], data["arguments"]
            tools[name] += 1
            for key in ("address", "feature", "district", "lots", "epsg", "area_m2"):
                if key in args:
                    self.assertIn(str(args[key]), q)
            if "layer" in args:
                self.assertIn(LAYERS[args["layer"]], q)
                self.assertIn(args["format"], q.lower())
            if name == "snap":
                self.assertIsInstance(args["sync"], bool)
            if name == "refuse":
                self.assertEqual(args, {"reason": "근거 부족"})
        self.assertEqual(set(tools), {"refuse", "snap", "extract", "search_extract", "geocode", "parse", "brief"})

    def test_audit(self):
        from challenge import audit
        rows = audit([(f"모의도 예제군 가상{i}리", str(9000000000+i)) for i in range(32)])
        self.assertEqual(32, len(rows))
        prior = generate()[0] + variants() + list(road_rows(0, 96)) + questions()
        known = {r["messages"][1]["content"] for r in prior}
        self.assertFalse(known & {r["messages"][1]["content"] for r in rows})
        for row in rows:
            answer = json.loads(row["messages"][-1]["content"])
            self.assertIn("arguments", answer)
