"""가상 구간으로 자료 필터, API 경계, 로컬 파일 우선 사용을 검증한다."""
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from traffic import fetch, context, ice_rows, fog_rows, summarize, flows
from road_pairs import local_archive


class TrafficTest(TestCase):
    def test_csv(self):
        row = ["1", "관할", "도로", "가온시", "나루로", "2", "37", "127", "37.01", "127", "", "", ""]
        records = [row, row[:8] + ["37", "127"] + row[10:], row[:5] + ["0.01"] + row[6:], row[:4]]
        self.assertEqual(len(ice_rows(records)), 1)
        self.assertEqual(fog_rows([["가온선", "2~8", "가~나(6km)"], ["가온선", "8~2", "가~나(6km)"]]),
                         [dict(road="가온선", marker="2~8", section="가~나(6km)")])

    def test_limit(self):
        for body in [None, {}, {"topic": "flow", "url": "test"}, {"topic": "ice", "center": [127, 0]},
                     {"topic": "flow", "center": [127.001, 37]}, {"topic": "flow", "center": [127, True]}]:
            with self.assertRaises(ValueError):
                context(body)

    def test_minimal(self):
        row = dict(roadName="가온길", linkId="100", speed="31", createdDate="20260302090410", secret="비공개")
        data = {"header": {"resultCode": 0}, "body": {"items": [row, {**row, "speed": "NaN"}]}}
        result = summarize(data)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["items"][0]["speed"], 31)
        self.assertNotIn("secret", str(result))
        with self.assertRaises(OSError):
            summarize({"header": {"resultCode": 1}, "body": {"items": []}})

    def test_redirect_and_secret(self):
        with patch.dict("os.environ", {"GEO_ITS_KEY": "a" * 32}), patch("traffic.HTTPSConnection") as connection:
            conn = connection.return_value
            conn.getresponse.return_value.status = 302
            with self.assertRaises(OSError) as error:
                fetch(127, 37)
            self.assertNotIn("a" * 32, str(error.exception))
            connection.assert_called_once_with("openapi.its.go.kr", 9443, timeout=8)
            conn.request.assert_called_once()
            conn.close.assert_called_once()

    def test_cache(self):
        with patch("traffic.fetch", return_value={"items": []}) as api:
            self.assertEqual(flows(126.81, 35), flows(126.81, 35))
            with self.assertRaises(BlockingIOError):
                flows(126.82, 35)
            api.assert_called_once()

    def test_dbf_only(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            for name in ("MOCT_NODE.dbf", "MOCT_LINK.dbf", "MOCT_LINK.shp"):
                (base / name).write_bytes(b"test")
            with ZipFile(io.BytesIO(local_archive(base, [4, 4]))) as z:
                self.assertEqual(set(z.namelist()), {"MOCT_NODE.dbf", "MOCT_LINK.dbf"})
            with self.assertRaises(ValueError):
                local_archive(base, [3, 3])
