from decimal import Decimal
import json
import re
import unittest

from parcel_refresh import augmentation, audit_sets, combine, normalized, final_checks, refusal_examples


class ParcelRefreshTest(unittest.TestCase):
    def test_separate(self):
        train = augmentation()
        check = audit_sets()
        self.assertEqual(6, len(check["observed"]))
        self.assertEqual(16, len(check["unseen"]))
        self.assertEqual(8, len(check["unsafe"]))
        mixed, held = combine(train, [], check)
        self.assertEqual(len(train), len(mixed))
        self.assertEqual(30, len(held))
        self.assertEqual(len(mixed)+len(held), len({normalized(row) for row in mixed+held}))
        with self.assertRaises(ValueError):
            combine(train+[held[0]], [], check)
        with self.assertRaises(ValueError):
            combine(train, [train[0]], check)

    def test_targets(self):
        rows = augmentation()
        self.assertGreaterEqual(len(rows), 200)
        for row in rows:
            query = row["messages"][1]["content"]
            answer = json.loads(row["messages"][2]["content"])
            self.assertEqual("parcels", answer["tool"])
            args = answer["arguments"]
            self.assertIn(args["scope"], ("screen", "all"))
            self.assertIn(args["metric"], ("count", "sum", "mean", "max"))
            for k in ("min", "max"):
                if k in args:
                    self.assertIs(type(args[k]), int)
                    self.assertGreater(args[k], 0)
                    factor = 10_000 if "헥타르" in query or "ha" in query else 1_000_000
                    value = re.search(r"[0-9]+(?:[.][0-9]+)?", query)
                    self.assertEqual(Decimal(value.group())*factor, args[k])

    def test_safety_split(self):
        fresh = final_checks()
        self.assertEqual(18, len(fresh))
        self.assertEqual(10, sum(row["category"] == "fresh_refuse" for row in fresh))
        refused = refusal_examples()
        for item in refused:
            self.assertEqual({"tool": "refuse", "arguments": {}}, json.loads(item["messages"][-1]["content"]))
        combine(augmentation()+refused, fresh, audit_sets())

    def test_refusal(self):
        for row in audit_sets()["unsafe"]:
            self.assertEqual({"tool":"refuse","arguments":{}}, json.loads(row["messages"][2]["content"]))
