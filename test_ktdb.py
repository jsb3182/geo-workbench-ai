"""KTDB 기준망 적재, 방향, 실제 경로 기반 학습 분리를 검증한다."""
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from ktdb import baseline_bytes
from ktdb import parse_emme, shortest, split_routes, route_questions

EXAMPLE = """t nodes
a* 1 0 0 0 0 0
a 100100 100 300 0 0 11010
a 100200 200 400 0 0 11010
a 100300 300 500 0 0 11020
a 100400 300 500 0 0 11030
t links
a 1 100100 .01 c 999 9.9 0
a 100100 100300 1.7 c 101 2 1
a 100100 100300 .01 p 103 1 1
a 100100 100200 .35 cp 103 1 1
a 100100 100200 .46 c 103 1 1
a 100200 100300 .8 c 107 2 3
a 100300 100400 .25 c 107 2 3
"""


class KTDBTest(unittest.TestCase):
    def test_year_and_copy(self):
        with ZipFile(BytesIO(), "w") as archive, TemporaryDirectory() as temp:
            raw = EXAMPLE.encode()
            name = "2024-2035/2024_JUNKUK_도로.in"
            planned = "2024-2035/2030_JUNKUK_도로.in"
            archive.writestr(name, raw)
            archive.writestr(planned, raw)
            copy = Path(temp) / "2024_JUNKUK_도로.in"
            copy.write_bytes(raw)
            self.assertEqual(baseline_bytes(archive, name, copy), raw)
            with self.assertRaises(ValueError):
                baseline_bytes(archive, planned)
            copy.write_bytes(raw.replace(b"100200", b"100210"))
            with self.assertRaises(ValueError):
                baseline_bytes(archive, name, copy)

    def test_direction(self):
        graph = parse_emme(EXAMPLE)
        self.assertNotIn("1", graph)
        distance, path = shortest(graph, "100100", "100300")
        self.assertEqual((distance, path), (1150, ["100100", "100200", "100300"]))
        self.assertEqual(shortest(graph, "100300", "100300"), (0, ["100300"]))
        with self.assertRaises(ValueError):
            shortest(graph, "100300", "100100")
        with self.assertRaises(ValueError):
            shortest(graph, "1", "100100")

    def test_corrupt(self):
        for text in [EXAMPLE.replace(".35", "-1"), EXAMPLE.replace("100200 .35", "123456 .35"),
                     EXAMPLE.replace("a 100200 100300", "d 100200 100300"), EXAMPLE.split("t links")[0]]:
            with self.assertRaises(ValueError):
                parse_emme(text)

    def test_separation(self):
        graph = {str(i): {str(i+1): 10} for i in range(200)}
        graph["200"] = {}
        train, test = split_routes(graph, 10, 5)
        self.assertEqual((len(train), len(test)), (10, 5))
        self.assertFalse(set(n for r in train for n in r["path"]) & set(n for r in test for n in r["path"]))
        for row in train + test:
            self.assertGreaterEqual(len(row["path"]), 3)
            self.assertEqual(row["meters"], (len(row["path"]) - 1) * 10)
        self.assertEqual(len(route_questions(train, False)), 10)
