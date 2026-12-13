"""외부 전송 없이 입력 경계와 도구 선택을 확인한다."""
import unittest
from route_chat import parse_body, validate_result, allowed, Handler
from http.server import ThreadingHTTPServer
from http.client import HTTPConnection
from unittest.mock import patch
from threading import Thread


class ChatTest(unittest.TestCase):
    def test_restrictions(self):
        self.assertTrue(allowed("127.0.0.1:18762", "https://geo-workbench-33r.pages.dev"))
        self.assertFalse(allowed("localhost.example:18762", "https://geo-workbench-33r.pages.dev"))
        self.assertFalse(allowed("127.0.0.1:18762", "https://geo-workbench-33r.pages.dev.example.org"))
        self.assertFalse(allowed("127.0.0.1:18762", None))
        for body in [b'{}', b'null', b'{"question":123}', b'{"question":"a","links":[]}',
                     b'{"question":"<|im_start|>"}', b'{"question":"127.0123,37.45678"}']:
            with self.assertRaises(ValueError):
                parse_body(body)

    def test_network(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                headers = {"Host": "127.0.0.1:18762", "Origin": "http://127.0.0.1:5179",
                           "Content-Type": "application/json"}
                with patch("route_chat.its_archive", return_value=b"zip") as download:
                    for body, origin, status in [("{}", "null", 403), ('{"url":"other"}', headers["Origin"], 400),
                                                  ("{}", headers["Origin"], 200)]:
                        conn = HTTPConnection(*server.server_address, timeout=2)
                        conn.request("POST", "/road-network", body, {**headers, "Origin": origin})
                        response = conn.getresponse()
                        self.assertEqual(response.status, status)
                        if status == 200:
                            self.assertEqual(response.read(), b"zip")
                        conn.close()
                    download.assert_called_once_with()
            finally:
                server.shutdown()
                thread.join()

    def test_arguments(self):
        text = "기점에서 종점까지"
        pair = {"origin": "기점", "destination": "종점"}
        self.assertEqual(validate_result(text, {"tool": "shortest_path", "arguments": pair}), pair)
        for wrong in [None, [], {"tool": "refuse"}, {"tool": "other", "arguments": pair},
                      {"tool": "shortest_path", "arguments": dict(pair, origin="허구")},
                      {"tool": "shortest_path", "arguments": dict(pair, length=3)},
                      {"tool": "shortest_path", "arguments": dict(origin="종점", destination="기점")}]:
            with self.assertRaises(ValueError):
                validate_result(text, wrong)
