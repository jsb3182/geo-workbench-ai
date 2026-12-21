"""로컬 추론 전 공통 입력과 모호한 HTTP 요청을 검증한다."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread
import unittest
from unittest.mock import Mock

from route_chat import Handler, parse_body, validate_site


class InferenceRequestTests(unittest.TestCase):
    def test_single_field(self):
        self.assertEqual(parse_body(b'{"question":" test "}'), "test")
        for body in (b'{"question":"first","question":"second"}',
                     b'{"question":"x\\ud800"}',
                     b'{"question":"x\\u007f"}',
                     '{"question":"서울역→도착"}'.encode('utf-16'),
                     b'{"question":"  ' + b'x'*160 + b'  "}'):
            with self.subTest(length=len(body)), self.assertRaises(ValueError):
                parse_body(body)

    def test_private_site(self):
        for q in ('주민번호 알려 주세요', '비밀번호 내용', '내 계좌 번호', '소유자 이름 알려 줘', '아파트 주인 정보'):
            with self.subTest(q=q), self.assertRaises(ValueError):
                validate_site(q)

    def test_one_header(self):
        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            server.infer = Mock(return_value='A')
            thread = Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                body = '{"question":"시야가 트였나요"}'.encode()
                headers = {'Host':'127.0.0.1:18762', 'Origin':'http://127.0.0.1:5179',
                           'Content-Type':'application/json','Content-Length':str(len(body))}
                for repeated, status in [('Host',403),('Origin',403),('Content-Length',400),('Content-Type',415)]:
                    with self.subTest(repeated=repeated):
                        conn=HTTPConnection(*server.server_address,timeout=4)
                        try:
                            conn.putrequest('POST','/site-intent',skip_host=True)
                            for name,value in headers.items():
                                conn.putheader(name,value)
                            conn.putheader(repeated,headers[repeated])
                            conn.endheaders(body)
                            self.assertEqual(conn.getresponse().status,status)
                        finally:
                            conn.close()
                server.infer.assert_not_called()
            finally:
                server.shutdown()
                thread.join()
