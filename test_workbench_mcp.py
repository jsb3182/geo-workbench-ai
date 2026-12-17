"""실제 모델을 호출하지 않고 표준 입출력의 MCP 요청 경계를 검증한다."""
import json
import subprocess
import sys
import unittest
from pathlib import Path


TOOLS = {"gis_route_conditions", "gis_parcel_conditions"}
MARKER = "PRIVATE_INPUT_CHECK"
COORDS = "127.0123,37.45678"


def request(number, method, **params):
    return {"jsonrpc": "2.0", "id": number, "method": method, "params": params}


class WorkbenchMcpTest(unittest.TestCase):
    def session(self, *messages, version="2025-11-25"):
        start = request(1, "initialize", protocolVersion=version, capabilities={},
                        clientInfo={"name": "geo-workbench-test", "version": "1.0"})
        ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        lines = [m if isinstance(m, str) else json.dumps(m, ensure_ascii=False)
                 for m in (start, ready, *messages, request("끝", "ping"))]
        run = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "workbench_mcp.py"],
            cwd=Path(__file__).resolve().parent, input="\n".join(lines) + "\n",
            capture_output=True, encoding="utf-8", timeout=15,
        )
        self.assertEqual(run.returncode, 0)
        for text in (MARKER, COORDS):
            self.assertFalse(text in run.stdout or text in run.stderr, "요청 내용이 출력에 노출됨")
        replies = [json.loads(line) for line in run.stdout.splitlines()]
        # 알림은 응답하지 않고, 거절된 요청 뒤에도 같은 프로세스에서 계속 처리한다.
        self.assertEqual(len(replies), len(messages) + 2)
        for reply in replies:
            self.assertEqual(reply["jsonrpc"], "2.0")
            self.assertIn("id", reply)
            self.assertNotEqual("result" in reply, "error" in reply)
        self.assertEqual(replies[0]["id"], 1)
        self.assertEqual(replies[0]["result"]["protocolVersion"], version)
        self.assertIsInstance(replies[0]["result"]["capabilities"]["tools"], dict)
        self.assertEqual(replies[-1]["id"], "끝")
        self.assertEqual(replies[-1]["result"], {})
        return replies[1:-1]

    def test_versions_and_read_only_tools(self):
        for version in ("2024-11-05", "2025-06-18", "2025-11-25"):
            with self.subTest(version=version):
                reply, = self.session(request(2, "tools/list"), version=version)
                self.assertEqual(reply["id"], 2)
                tools = reply["result"]["tools"]
                self.assertCountEqual([tool["name"] for tool in tools], TOOLS)
                for tool in tools:
                    self.assertIs(tool["annotations"]["readOnlyHint"], True)
                    schema = tool["inputSchema"]
                    self.assertEqual(schema["type"], "object")
                    self.assertEqual(schema["required"], ["question"])
                    self.assertEqual(set(schema["properties"]), {"question"})
                    self.assertEqual(schema["properties"]["question"]["type"], "string")
                    self.assertIs(schema["additionalProperties"], False)

    def test_parse_errors_and_unsupported_method(self):
        malformed = '{"jsonrpc":"2.0","method":"' + MARKER
        oversized = json.dumps(request(3, "unsupported", value=MARKER + "x" * (1024 * 1024)))
        bad, large, unknown = self.session(malformed, oversized, request(4, MARKER))
        self.assertIsNone(bad["id"])
        self.assertEqual(bad["error"]["code"], -32700)
        self.assertIn(large["error"]["code"], (-32600, -32700))
        self.assertEqual(unknown["id"], 4)
        self.assertEqual(unknown["error"]["code"], -32601)

    def test_invalid_tool_calls(self):
        invalid = [{}, {"question": "   "}, {"question": 123}, {"question": MARKER + " " + COORDS},
                   {"question": "\t", "other": MARKER}, {"query": MARKER}]
        calls = [request(2, "tools/call", name=MARKER, arguments={})]
        for name in sorted(TOOLS):
            for fields in invalid:
                calls.append(request(len(calls) + 2, "tools/call", name=name, arguments=fields))
        for call, reply in zip(calls, self.session(*calls)):
            with self.subTest(number=call["id"]):
                self.assertEqual(reply["id"], call["id"])
                if "error" in reply:
                    self.assertEqual(reply["error"]["code"], -32602)
                else:
                    self.assertIs(reply["result"]["isError"], True)

    def test_inference_and_busy(self):
        from io import BytesIO
        from threading import Event, Thread
        from unittest.mock import patch
        from workbench_mcp import Server

        stream = BytesIO()
        session = Server(stream)
        session.receive(request(1, "initialize", protocolVersion="2025-06-18", capabilities={},
                                clientInfo={"name": "test", "version": "1"}))
        session.receive({"jsonrpc": "2.0", "method": "notifications/initialized"})
        started, finish = Event(), Event()
        tasks = []

        def infer(question, *, spatial):
            started.set()
            finish.wait(3)
            return dict(scope="screen", metric="count")

        def thread(**kw):
            tasks.append(Thread(**kw))
            return tasks[-1]

        def call(i):
            return request(i, "tools/call", name="gis_parcel_conditions", arguments={"question": "현재 화면 필지 수"})

        session.model.infer = infer
        with patch("workbench_mcp.Thread", side_effect=thread):
            session.receive(call(2))
            self.assertTrue(started.wait(3))
            session.receive(request(3, "ping"))
            session.receive(call(4))
            session.receive({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 2}})
            finish.set()
            tasks[0].join(3)
            session.receive(call(5))
            tasks[1].join(3)
        responses = [json.loads(line) for line in stream.getvalue().splitlines()]
        self.assertEqual([r["id"] for r in responses], [1, 3, 4, 5])
        self.assertTrue(responses[2]["result"]["isError"])
        result = responses[-1]["result"]
        self.assertEqual(result["structuredContent"], json.loads(result["content"][0]["text"]))
        self.assertEqual(result["structuredContent"]["arguments"], {"scope": "screen", "metric": "count"})
