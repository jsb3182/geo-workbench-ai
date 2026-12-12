"""수집 자료의 출처 구분, 동명 지역, 원본 보존을 검사한다."""
import io
import os
import unittest
from unittest.mock import patch
import zipfile
import tempfile
from pathlib import Path

import collect as c


class CollectionTests(unittest.TestCase):
    def test_active_and_ambiguous(self):
        lines = ["1111111100\t가상시 북구 중앙동\t존재", "2222222200\t예시시 서구 중앙동\t존재",
                 "3333333300\t예시시 옛동\t폐지", "4444444400\t예시시 서구 남동\t존재"]
        rows = list(c.legal_rows(lines))
        self.assertEqual(len(rows), 3)
        first, second = rows[:2]
        self.assertEqual(first["split"], second["split"])
        self.assertEqual([m["role"] for m in first["messages"]],
                         ["user", "assistant", "user", "assistant"])
        self.assertIn("1111111100", first["messages"][-1]["content"])
        self.assertNotIn("1111111100", first["messages"][1]["content"])
        self.assertEqual(len({r["messages"][0]["content"] for r in rows}), 3)
        for bad in [lines + lines, ["형식 오류"], ["1111111100\t가상시\t미확인"]]:
            with self.assertRaises(ValueError):
                list(c.legal_rows(bad))

    def test_place(self):
        row = ["123", "Example", "", "예시산,예시산", "0", "0", "T", "MT", "KR"] + [""] * 10
        result = list(c.place_rows(["\t".join(row)]))
        self.assertEqual(result[0]["names"], ["예시산"])
        self.assertNotIn("latitude", result[0])
        row[8] = "JP"
        self.assertFalse(list(c.place_rows(["\t".join(row)])))

    def test_topic_and_privacy(self):
        def ok(q, a="지도를 확인해 보세요."):
            return c.relevant([{"role": "user", "content": q}, {"role": "assistant", "content": a}])
        self.assertTrue(ok("등산로 지도를 어디서 봐?"))
        self.assertTrue(ok("버스 정류장 위치 좀 알려 줘."))
        self.assertFalse(ok("그럴지도 몰라."))
        self.assertFalse(ok("주소를 알려줘", "연락처 010-0000-0000"))
        self.assertFalse(ok("이메일 주소가 뭐야?"))
        self.assertFalse(ok("집 주소 알려줘."))
        self.assertFalse(ok("비가 올까?"))

    @patch.dict(os.environ, {}, clear=True)
    def test_no_fallback(self):
        with self.assertRaises(ValueError):
            c.destination("chatbot-v1")

    def test_zip_limit(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            archive.writestr("a.txt", b"12345")
        self.assertEqual(c.member(buf.getvalue(), "a.txt", 5), b"12345")
        with self.assertRaises(ValueError):
            c.member(buf.getvalue(), "a.txt", 4)

    def test_klue(self):
        row = {"guid": "예시", "domains": ["택시"], "dialogue": [
            {"role": "user", "text": "역 근처 택시 연락처 알려줘."},
            {"role": "sys", "text": "010-0000-0000입니다."}]}
        sample = c.wos_row(row, "validation")
        self.assertEqual(sample["split"], "validation")
        self.assertEqual(sample["messages"][-1], {"role": "assistant", "content": "[번호 생략]입니다."})

    def test_publish_only_after_verification(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(c, "DATA", root), patch.object(c, "destination", side_effect=lambda n: root / n):
                with self.assertRaises(ValueError):
                    c.run("sample", lambda p: None, lambda p: int("실패"), False)
                self.assertEqual(list(root.iterdir()), [])
                (root / "sample").mkdir()
                with self.assertRaises(FileExistsError):
                    c.run("sample", lambda p: self.fail(), lambda p: self.fail(), False)
