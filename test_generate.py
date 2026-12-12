import json
import unittest
from collections import Counter
from generate import generate, validate


class DatasetTest(unittest.TestCase):
    def test_distribution(self):
        train, test = generate()
        validate(train, test)
        self.assertEqual([800, 200], [len(train), len(test)])
        for rows, unit in [(train, 40), (test, 10)]:
            counts = Counter(row["category"] for row in rows)
            self.assertEqual(sorted(counts.values()), [unit * n for n in (2, 3, 4, 5, 6)])
        self.assertEqual(1000, len({r["messages"][1]["content"] for r in train + test}))

    def test_corruption(self):
        train, test = generate()
        train[0]["messages"][2]["content"] = "{}"
        with self.assertRaises(ValueError):
            validate(train, test)

    def test_no_coordinates(self):
        data = json.dumps(generate())
        for key in ('"lon"', '"lat"', '"coordinates"'):
            self.assertNotIn(key, data)


if __name__ == "__main__":
    unittest.main()
