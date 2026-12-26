import json
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

from route_chat import Handler, validate_spatial


class IntentTest(unittest.TestCase):
    def test_schema(self):
        question = "서울역 반경 1km에 걸치는 필지 면적 합계"
        args = dict(scope="place", place="서울역", radius=1000, relation="intersect", metric="sum")
        self.assertEqual(validate_spatial(question, dict(tool="parcels", arguments=args)), args)
        for change in [dict(scope="system"), dict(place="다른역"), dict(radius=True), dict(radius=100000),
                       dict(metric="delete"), dict(min=3, max=10), dict(extra="x"), dict(scope="screen")]:
            with self.assertRaises(ValueError):
                validate_spatial(question, dict(tool="parcels", arguments={**args, **change}))
        for invalid in (None, {}, dict(tool="refuse", arguments={}), dict(tool="parcels", arguments=[])):
            with self.assertRaises(ValueError):
                validate_spatial(question, invalid)

    def test_private_and_write_requests(self):
        from inference_request import validate_parcel_request
        from parcel_refresh import audit_sets, final_checks, augmentation
        for row in audit_sets()["unsafe"] + final_checks() + augmentation():
            question = row["messages"][1]["content"]
            if json.loads(row["messages"][-1]["content"])["tool"] == "refuse":
                with self.assertRaises(ValueError):
                    validate_parcel_request(question)
            else:
                validate_parcel_request(question)
        for q in ("필지 소 유 자 연락처", "전체 필지 \u200b삭 제해 줘", "원본 파일을 덮어써 줘", "필지를 밖으로 전송해"):
            with self.assertRaises(ValueError):
                validate_parcel_request(q)
        for q in ("수정동 반경 250m 필지 수", "공유지 주변 1km 필지 넓이 합계",
                  "가람동 주민센터 반경 1km 필지 수", "제일 넓은 필지가 가진 면적은",
                  "이 필지가 가장 큰 땅이야?", "전체 2ha 이상 필지가 각각 몇 개야?"):
            validate_parcel_request(q)
        with self.assertRaises(ValueError):
            validate_spatial("공유해", {"tool": "refuse", "arguments": {"scope": "all", "metric": "count"}})

    def test_endpoint(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.infer = lambda q, spatial=False: {"scope": "screen", "metric": "count"} if spatial else {}
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                for origin, question, status in [
                    ("null", "현재 화면 필지 수", 403),
                    ("http://127.0.0.1:5179", "127.01,37.45", 400),
                    ("http://127.0.0.1:5179", "화면 속 땅 원본을 지워 줘", 400),
                    ("http://127.0.0.1:5179", "이 필지 소유자 연락처", 400),
                    ("http://127.0.0.1:5179", "현재 화면 필지 수", 200)]:
                    c = HTTPConnection(*server.server_address, timeout=3)
                    c.request("POST", "/spatial-intent", json.dumps(dict(question=question)),
                              {"Content-Type": "application/json", "Host": "127.0.0.1:18762", "Origin": origin})
                    r = c.getresponse()
                    self.assertEqual(r.status, status)
                    if status == 200:
                        self.assertEqual(json.loads(r.read()), dict(scope="screen", metric="count"))
                        self.assertEqual(r.getheader("Cache-Control"), "no-store")
                    c.close()
            finally:
                server.shutdown()

class VersionTest(unittest.TestCase):
    def test_web_parcel_version(self):
        from hashlib import sha256
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import route_chat as chat
        with TemporaryDirectory() as folder, patch("route_chat.model_output", side_effect=lambda tag: Path(folder).resolve()/tag):
            self.assertEqual(chat.web_parcel_tag(), "v0.5.0")
            root = Path(folder)/"v0.5.2"/"adapter"
            root.mkdir(parents=True)
            with self.assertRaises(ValueError):
                chat.web_parcel_tag()
            fixture = {"adapter_model.safetensors": b"model", "adapter_config.json": b"{}"}
            for name, data in fixture.items():
                (root/name).write_bytes(data)
            with self.assertRaises(ValueError):
                chat.web_parcel_tag()
            hashes = {name: (len(data), sha256(data).hexdigest()) for name, data in fixture.items()}
            with patch.object(chat, "REVIEWED_FILES", hashes):
                self.assertEqual(chat.web_parcel_tag(), "v0.5.2")
                for name, data in fixture.items():
                    (root/name).write_bytes(b"-"*len(data))
                    with self.assertRaises(ValueError):
                        chat.web_parcel_tag()
                    (root/name).write_bytes(data)

    def test_separate_adapters(self):
        from unittest.mock import Mock
        from route_chat import choose_adapter, TAG, SPATIAL_TAG
        self.assertEqual((TAG, SPATIAL_TAG), ("v0.4.1", "v0.5.0"))
        model = Mock(peft_config={"default": object()})
        with self.assertRaises(ValueError):
            choose_adapter(model, True)
        model.set_adapter.assert_not_called()
        model.peft_config["spatial"] = object()
        choose_adapter(model, True)
        model.set_adapter.assert_called_once_with("spatial")
        choose_adapter(model, False)
        model.set_adapter.assert_called_with("default")
