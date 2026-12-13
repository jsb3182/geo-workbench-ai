import json
import unittest

from spatial_samples import examples, make_pair


class SpatialTest(unittest.TestCase):
    def test_splits(self):
        fit, held = make_pair({"train": ["가상시 하동"], "eval": ["모의시 북동"]})
        self.assertEqual((len(fit), len(held)), (1200, 200))
        seen = set()
        for rows in (fit, held):
            for row in rows:
                q = row["messages"][1]["content"]
                self.assertNotIn(q, seen)
                seen.add(q)
                a = json.loads(row["messages"][2]["content"])
                self.assertIn(a["tool"], ("parcels", "refuse"))
                self.assertNotIn("모의시" if rows is fit else "가상시", q)
                if a["tool"] == "refuse":
                    self.assertEqual(a["arguments"], {})
                else:
                    args = a["arguments"]
                    self.assertIn(args["metric"], ("count", "sum", "mean", "max"))
                    if "radius" in args:
                        self.assertTrue(10 <= args["radius"] <= 50000)
                        self.assertIn(args["relation"], ("within", "intersect"))
                        if args["scope"] == "place":
                            self.assertIn(args["place"], q)
                    self.assertFalse("min" in args and "max" in args)

    def test_source(self):
        with self.assertRaises(ValueError):
            make_pair({"train": ["가상시 중동"], "eval": ["모의시 중동"]})
        with self.assertRaises(ValueError):
            examples([], False)
    def test_metres(self):
        rows = examples(["가상시 수림동"], True)
        self.assertTrue(any("km" in r["messages"][1]["content"] and
                            json.loads(r["messages"][2]["content"])["arguments"].get("radius", 0) >= 1000
                            for r in rows))
        self.assertEqual(sum(r["category"] == "spatial_refuse" for r in rows), 40)
