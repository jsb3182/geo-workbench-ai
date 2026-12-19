"""가상 행정명과 관내·관외 이동량만 사용한다."""
import unittest

from mobility_check import Table, check_table, external_only, parse_tool

A = "가상도 가온구"
PREV = "2025.12.4주차"
WEEK = "2026.01.1주차"
IN = [("가상도", "가온구", PREV, 100, 37, 137), ("가상도", "가온구", WEEK, 120, 20, 140)]
OUT = [("가상도", "가온구", PREV, 100, 17, 117), ("가상도", "가온구", WEEK, 120, 30, 150)]


class MobilityCheckTest(unittest.TestCase):
    def test_change(self):
        data = Table(IN, OUT)
        for metric, values in (
            ("in", {"유입": (140, 3)}), ("out", {"유출": (150, 33)}),
            ("both", {"유입": (140, 3), "유출": (150, 33)}), ("net", {"순이동": (-10, -30)}),
        ):
            self.assertEqual(data.lookup(A, WEEK, metric), values)
        self.assertEqual(data.lookup(A, WEEK, "in", external=True), {"유입": (20, -17)})

    def test_availability(self):
        data = Table(IN, OUT[1:])
        self.assertEqual(data.lookup(A, WEEK, "out"), {"유출": (150, None)})
        self.assertEqual(data.lookup(A, PREV, "in"), {"유입": (137, None)})
        for args in [(A, PREV, "both"), ("가온구", WEEK, "in"), (A, WEEK, "refuse"),
                     (A, WEEK, "other"), (A, "2026.12.1주차", "net")]:
            with self.assertRaises(ValueError):
                data.lookup(*args)
        with self.assertRaises(ValueError):
            Table(IN, [("가상도", "가온구", WEEK, 110, 30, 140)])

    def test_missing_week(self):
        later = ("가상도", "가온구", "2026.01.3주차", 10, 40, 50)
        data = Table(IN + [later], OUT + [later])
        self.assertEqual(data.lookup(A, later[2], "in"), {"유입": (50, None)})
        with self.assertRaises(ValueError):
            check_table(Table(IN, []))

    def test_totals(self):
        self.assertEqual(check_table(Table(IN, OUT)), 1)
        # 두 방향에 같은 오류가 있어 순이동으로는 검출하지 못하는 경우
        damaged = [("가상도", "가온구", WEEK, 120, 20, 20), IN[0]]
        with self.assertRaises(ValueError):
            check_table(Table(damaged, OUT))

    def test_outside(self):
        self.assertTrue(external_only("외부에서 들어온 이동"))
        self.assertTrue(external_only("밖으로 빠져나간 이동"))
        self.assertTrue(external_only("관외 이동 지난주랑 비교해"))
        self.assertFalse(external_only("유입 유출을 주차별로"))
        with self.assertRaises(ValueError):
            external_only("관내 관외 둘 다")

    def test_tool(self):
        self.assertEqual(parse_tool('{"tool":"mobility","arguments":{"metric":"out"}}'), "out")
        for text in ('{"tool":"refuse","arguments":{}}', '일평균 324건', '{}',
                     '{"tool":"mobility","arguments":{"metric":"in","file":"data"}}',
                     '{"tool":"mobility","arguments":{"metric":"unsafe"}}',
                     '{"tool":"mobility","arguments":{"metric":"in"},"count":21}'):
            self.assertIsNone(parse_tool(text))
