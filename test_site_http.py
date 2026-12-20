"""부지 의도는 개발 서버에서만 쓸 수 있고, 좌표·키·명령을 모델에 넘기지 않는다."""
import json
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread
import unittest
from unittest.mock import Mock

from route_chat import Handler, choose_adapter


class SiteHttpTest(unittest.TestCase):
    def test_isolation(self):
        model = Mock(peft_config={'site': {}, 'default': {}, 'spatial': {}})
        for spatial, site, expected in [(False, True, 'site'), (False, False, 'default'), (True, False, 'spatial')]:
            choose_adapter(model, spatial, site)
            model.set_adapter.assert_called_with(expected)
        del model.peft_config['site']
        with self.assertRaises(ValueError):
            choose_adapter(model, False, True)

    def test_endpoint(self):
        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            server.infer = Mock(return_value='A')
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def post(data, origin='http://127.0.0.1:5179', expected=400):
                conn = HTTPConnection(*server.server_address, timeout=5)
                try:
                    conn.request('POST', '/site-intent', json.dumps(data).encode(), {
                        'Host': '127.0.0.1:18762', 'Origin': origin, 'Content-Type': 'application/json'})
                    response = conn.getresponse()
                    self.assertEqual(response.status, expected)
                    if expected == 200:
                        self.assertIn('no-store', response.getheader('Cache-Control'))
                        return json.loads(response.read())
                finally:
                    conn.close()

            try:
                question = {'question': '멀리까지 눈에 들어오나'}
                for origin in ('https://geo-workbench-33r.pages.dev', 'http://127.0.0.1:51790', 'null'):
                    post(question, origin, 403)
                for text in ('연락처', '127.123,37.123', '１２７，３７', '010-0000-0000', '인증 키', '비\u200b번',
                             'API_KEY', '돌려봐@example.org', '위치 전송', '본인 주소', 'x'*151, '<script>'):
                    post({'question': text})
                post(dict(**question, x=1))
                server.infer.assert_not_called()
                self.assertEqual(post(question, expected=200), {'intent': 'A'})
                server.infer.assert_called_once_with(question['question'], site=True)
                server.infer.return_value = 'X'
                self.assertEqual(post(question, expected=200), {'intent': 'X'})
                server.infer.return_value = 'A:변경'
                post(question, expected=422)
            finally:
                server.shutdown()
                thread.join()
