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

    def test_endpoint(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.infer = lambda q, spatial=False: {"scope": "screen", "metric": "count"} if spatial else {}
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                for origin, question, status in [
                    ("null", "현재 화면 필지 수", 403),
                    ("http://127.0.0.1:5179", "127.01,37.45", 400),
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
