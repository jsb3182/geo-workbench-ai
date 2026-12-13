"""실제 자료를 읽지 않고 응답 손실과 평가를 검사한다."""
import json
import unittest

from address_samples import road_rows
from train_lora import encode, model_output
from eval_tool_calling import score


class ChatTemplate:
    eos_token_id = 7

    def apply_chat_template(self, msgs, **opts):
        return "질문" + msgs[-1]["content"]

    def encode(self, text, add_special_tokens):
        return list(text.encode())


class TrainingTest(unittest.TestCase):
    def test_answer_only(self):
        row = next(road_rows(0, 1))
        encoded = encode(ChatTemplate(), row["messages"])
        answer = list(row["messages"][-1]["content"].encode()) + [7]
        n = len(encoded["input_ids"]) - len(answer)
        self.assertGreater(n, 0)
        self.assertEqual(encoded["labels"], [-100] * n + answer)
        self.assertEqual(encoded["input_ids"][n:], answer)

    def test_road(self):
        train = list(road_rows(0, 96))
        test = list(road_rows(200, 24))
        self.assertEqual(len({r["messages"][1]["content"] for r in train + test}), 120)
        for row in train + test:
            answer = json.loads(row["messages"][2]["content"])
            self.assertEqual(answer["arguments"]["type"], "ROAD")
            self.assertIn(answer["arguments"]["address"], row["messages"][1]["content"])

    def test_version(self):
        for bad in ["v1/../v0.1.2", "", "vtest", "v0.1.0/adapter"]:
            with self.assertRaises(ValueError):
                model_output(bad)

    def test_scoring(self):
        expected = {"tool": "geocode", "arguments": {"type": "ROAD"}}
        self.assertEqual(score(expected, json.dumps(expected)), (True, True))
        self.assertEqual(score(expected, '{"tool":"geocode"}'), (True, False))
        self.assertEqual(score(expected, '[]'), (False, False))
        self.assertEqual(score(expected, '잘못된 응답'), (False, False))

    def test_paraphrases(self):
        from challenge import questions
        from generate import generate
        rows = questions()
        prior = {row["messages"][1]["content"] for split in generate() for row in split}
        self.assertEqual(len(rows), 40)
        prompts = {r["messages"][1]["content"] for r in rows}
        self.assertEqual(len(prompts), 40)
        self.assertFalse(prompts & prior)
        for r in rows:
            self.assertIn("tool", json.loads(r["messages"][-1]["content"]))
