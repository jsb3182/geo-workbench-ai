"""공개 원문 없이 두 어댑터의 결과와 거부 동작을 검사한다."""
import json
import unittest
from unittest.mock import Mock, patch

from gis_conditions import Conditions, parse_question, ROUTE, PARCEL


class ConditionsTest(unittest.TestCase):
    def test_question(self):
        for args in [None, [], {}, {"other": "추가"}, {"question": "가상역에서 수림역까지", "key": 1},
                     *({"question": v} for v in [True, " ", "가" * 161, "가상역\n에서 수림역까지",
                     "127.11,37.12까지", "주소 <명령>", "가상로 9876-5432", "전화 010-1234-5678",
                     "위치 1234567890123456789", "https://example.org", "주소 127 38", "a" * 40])]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                parse_question(args)

    def test_adapters_and_redaction(self):
        source = "가상역에서 수림역까지 최단거리"
        nearby = "가상역 반경 1km에 걸치는 필지 면적 합계"
        infer = Mock(side_effect=[
            dict(origin="가상역", destination="수림역"),
            dict(scope="place", place="가상역", relation="intersect", metric="sum", radius=1000),
            dict(scope="screen", metric="count", min=500)
        ])
        with patch("gis_conditions.load_model", return_value=infer) as load:
            tools = Conditions()
            load.assert_not_called()
            first = tools.run(ROUTE, source)
            area = tools.run(PARCEL, nearby)
            screen = tools.run(PARCEL, "현재 화면 500㎡ 이상 필지 수")
            load.assert_called_once_with()
        self.assertEqual([c.kwargs["spatial"] for c in infer.call_args_list], [False, True, True])
        self.assertEqual(first["arguments"], {"origin_span": [0, 3], "destination_span": [6, 9]})
        self.assertEqual(area["arguments"]["place_span"], [0, 3])
        self.assertEqual(area["arguments"]["radius"], 1000)
        self.assertEqual(screen["arguments"], dict(scope="screen", metric="count", min=500))
        for obj in [first, area, screen]:
            self.assertFalse(obj["calculated"])
            self.assertTrue(obj["requires_confirmation"])
            self.assertNotRegex(json.dumps(obj, ensure_ascii=False), "가상역|수림역")

    def test_untrusted_output(self):
        for tool, question, bad in [
            (ROUTE, "가상역에서 수림역까지", dict(origin="수림역", destination="가상역")),
            (ROUTE, "가상역에서 가상역까지", dict(origin="가상역", destination="가상역")),
            (ROUTE, "가상역에서 수림역까지", dict(origin="가상역", destination="다른역")),
            (ROUTE, "가상역에서 수림역까지", dict(origin="가상역", destination="수림역", code="비밀")),
            (PARCEL, "필지 수", dict(scope="screen", metric="delete")),
            (PARCEL, "필지 수", dict(scope="all", metric="count", min=100)),
            (PARCEL, "500m 이내 필지 수", dict(scope="center", metric="sum", radius=50, relation="within")),
            (PARCEL, "필지 수", dict(scope="screen", metric="count", owner="이름")),
        ]:
            with self.subTest(bad=bad), patch("gis_conditions.load_model", return_value=lambda *a, **kw:bad):
                with self.assertRaises(ValueError):
                    Conditions().run(tool, question)

    def test_units_and_direction(self):
        for line in ["반경 500mm 필지 수", "반경 1km² 필지 수", "중심 반경 1mi 필지"]:
            with self.assertRaises(ValueError):
                parse_question({"question": line})
        with patch("gis_conditions.load_model", return_value=lambda *a, **kw: dict(scope="screen", metric="count", min=500)):
            with self.assertRaises(ValueError):
                Conditions().run(PARCEL, "현재 화면에서 500㎡ 이하인 필지 개수")

    def test_loader_error_and_cancellation(self):
        with patch("gis_conditions.load_model", side_effect=ValueError("준비 오류")):
            with self.assertRaises(RuntimeError):
                Conditions().run(PARCEL, "필지 개수")
        infer = Mock()
        with patch("gis_conditions.load_model", return_value=infer):
            with self.assertRaises(InterruptedError):
                Conditions().run(PARCEL, "필지 개수", cancelled=lambda: True)
        infer.assert_not_called()
