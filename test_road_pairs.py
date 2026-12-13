"""공개 도로망에서 원본 좌표 없이 학습할 노드 쌍만 선택한다."""
import json
import unittest

from road_pairs import samples, training_rows


class RoadPairTest(unittest.TestCase):
    def test_disjoint(self):
        pairs = [(str(i), str(i + 1)) for i in range(1500)]
        chosen = samples(iter(pairs))
        self.assertEqual(len(chosen), 360)
        self.assertEqual(len({v for pair in chosen for v in pair}), 720)
        train, test = training_rows(chosen)
        self.assertEqual((len(train), len(test)), (300, 60))
        for row, (a, b) in zip(train + test, chosen, strict=True):
            q = row["messages"][1]["content"]
            args = json.loads(row["messages"][2]["content"])["arguments"]
            self.assertEqual(args, {"origin": a, "destination": b})
            self.assertIn(a, q)
            self.assertIn(b, q)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            samples(iter([("1", "1"), ("1", "2"), ("2", "1")]))
        with self.assertRaises(ValueError):
            training_rows([["123", "456"]] * 360)
