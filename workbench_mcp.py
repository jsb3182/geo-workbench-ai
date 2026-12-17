"""OpenMausBot용 표준 입출력 MCP 서버. 별도 웹 서버나 인증키를 쓰지 않는다."""
import json
import os
from pathlib import Path
import sys
from threading import Lock, Thread

if __name__ == "__main__":
    # -I 실행 시 현재 작업 폴더 대신 이 저장소의 모듈만 추가한다.
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from gis_conditions import Conditions, PARCEL, ROUTE, parse_question

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MAX_FRAME = 64 * 1024
DESCRIPTIONS = {
    ROUTE: "공공장소 사이의 최단경로 질문에서 출발지·도착지 위치를 확인합니다. 거리 계산은 하지 않습니다.",
    PARCEL: "필지 집계 질문에서 범위, 반경(m), 면적 조건(㎡), 집계 방식을 확인합니다. 실제 필지를 조회하지 않습니다.",
}
TOOLS = [{
    "name": name,
    "description": description + " *_span은 앞뒤 공백을 뺀 질문의 문자 위치 [시작, 끝)이며 0부터 셉니다. 조건을 사용자에게 확인하세요.",
    "inputSchema": {
        "type": "object", "required": ["question"], "additionalProperties": False,
        "properties": {"question": {"type": "string", "minLength": 1, "maxLength": 160,
                                     "description": "한국어 한 문장. 좌표, 상세 주소, 지번, 개인정보, 인증키는 제외하세요."}},
    },
    "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
} for name, description in DESCRIPTIONS.items()]


def tool_result(text, failed=False):
    return {"content": [{"type": "text", "text": text}], "isError": failed}


class Server:
    def __init__(self, output):
        self.output = output
        self.ready = False
        self.version = None
        self.model = Conditions()
        self.lock = Lock()
        self.active = None
        self.cancelled = False

    def reply(self, number, **payload):
        data = json.dumps(dict(jsonrpc="2.0", id=number, **payload), ensure_ascii=True, allow_nan=False)
        self.output.write(data.encode("ascii") + b"\n")
        self.output.flush()

    def error(self, number, code, message):
        self.reply(number, error=dict(code=code, message=message))

    def call(self, number, name, question):
        try:
            answer = self.model.run(name, question, cancelled=lambda: self.cancelled)
            result = tool_result(json.dumps(answer, ensure_ascii=False, allow_nan=False))
            if self.version in ("2025-11-25", "2025-06-18"):
                result["structuredContent"] = answer
        except ValueError:
            result = tool_result("질문의 출발지·도착지 또는 필지 조건을 확인할 수 없습니다.", True)
        except (Exception, SystemExit):
            result = tool_result("로컬 모델을 사용할 수 없습니다. GPU와 두 어댑터의 준비 상태를 확인하세요.", True)
        with self.lock:
            if not self.cancelled:
                self.reply(number, result=result)
            self.active = None

    def receive(self, msg):
        with self.lock:
            if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
                return self.error(None, -32600, "잘못된 요청입니다.")
            method, params = msg["method"], msg.get("params", {})
            if "id" not in msg:
                if method == "notifications/initialized" and self.version:
                    self.ready = True
                if method == "notifications/cancelled" and isinstance(params, dict) and params.get("requestId") == self.active:
                    self.cancelled = True
                return
            number = msg["id"]
            if type(number) not in (int, str):
                return self.error(None, -32600, "요청 번호를 확인하세요.")
            if not isinstance(params, dict):
                return self.error(number, -32602, "인자를 확인하세요.")
            if method == "ping":
                return self.reply(number, result={})
            if method == "initialize" and self.version is None:
                requested = params.get("protocolVersion")
                if not isinstance(requested, str):
                    return self.error(number, -32602, "프로토콜 버전을 확인하세요.")
                self.version = requested if requested in VERSIONS else VERSIONS[0]
                return self.reply(number, result=dict(protocolVersion=self.version, capabilities={"tools": {}},
                                                      serverInfo=dict(name="geo-workbench", version="1.0.0")))
            if not self.ready:
                return self.error(number, -32002, "서버 초기화를 완료하세요.")
            if method == "tools/list":
                return self.reply(number, result={"tools": TOOLS})
            if method != "tools/call":
                return self.error(number, -32601, "지원하지 않는 요청입니다.")
            name = params.get("name")
            if not isinstance(name, str) or name not in DESCRIPTIONS:
                return self.error(number, -32602, "지원하지 않는 도구입니다.")
            try:
                question = parse_question(params.get("arguments"))
            except ValueError:
                return self.error(number, -32602, "민감정보를 제외한 한국어 질문 한 문장만 입력하세요.")
            # 한 모델에서 어댑터를 바꾸므로 동시 추론은 받지 않는다. 준비 중에도 ping과 취소는 처리한다.
            if self.active is not None:
                return self.reply(number, result=tool_result("이전 분석이 진행 중입니다. 잠시 후 다시 시도하세요.", True))
            if self.model.infer is None:
                # Windows에서 표준 입력 대기와 NumPy의 첫 DLL 로딩이 겹치지 않게 한다.
                try:
                    os.environ["OPENBLAS_NUM_THREADS"] = "1"
                    import numpy  # noqa: F401
                except (ImportError, OSError):
                    return self.reply(number, result=tool_result("CUDA 전용 Python 환경을 확인하세요.", True))
            self.active, self.cancelled = number, False
            Thread(target=self.call, args=(number, name, question), daemon=True).start()


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def serve(source, output):
    server = Server(output)
    while line := source.readline(MAX_FRAME + 1):
        try:
            if len(line) > MAX_FRAME:
                while line and not line.endswith(b"\n"):
                    line = source.readline(MAX_FRAME + 1)
                raise ValueError
            message = json.loads(line.decode("utf-8"), object_pairs_hook=unique_fields)
        except (ValueError, RecursionError):
            with server.lock:
                server.error(None, -32700, "JSON 요청을 확인하세요.")
            continue
        server.receive(message)


if __name__ == "__main__":
    # 모델 라이브러리의 일반 출력이 프로토콜에 섞이지 않도록 전용 파이프를 둔다.
    with os.fdopen(os.dup(sys.stdout.fileno()), "wb") as protocol:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
        serve(sys.stdin.buffer, protocol)
