"""이 PC에 최단거리와 필지 분석 조건만 반환하는 로컬 추론기."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import csv
import json
from traffic import context
import os
import re
import unicodedata
from site_samples import SYSTEM as SITE_SYSTEM, TAG as SITE_TAG, parse_label
from threading import Lock

from generate import ROOT, SYSTEM
from road_pairs import its_archive
from ktdb_chat import KTDBChat
from ktdb import FILE as KTDB_NETWORK
from train_lora import load_model, model_output, prompt

HOST, PORT = "127.0.0.1", 18762
TAG = "v0.4.1"
SPATIAL_TAG = "v0.5.0"
ORIGINS = {"https://geo-workbench-33r.pages.dev", "http://127.0.0.1:5179"}
BUSY = Lock()


def allowed(host, origin):
    return host == f"{HOST}:{PORT}" and origin in ORIGINS


def parse_body(body):
    data = json.loads(body)
    if not isinstance(data, dict) or set(data) != {"question"}:
        raise ValueError
    question = data["question"]
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 160:
        raise ValueError
    if re.search(r"[<>\x00-\x1f]|\d+\.\d+", question.replace("->", "")):
        raise ValueError
    return question.strip()


def validate_site(question):
    # 부지 모델에는 도구 선택에 필요한 문장만 보낸다. 수치·위치·인증 정보는 제외한다.
    q = re.sub(r'[\s\u200b-\u200f\ufeff]', '', unicodedata.normalize('NFKC', question))
    if not 3 <= len(q) <= 150 or len(question) > 150 or re.search(
            r'[^가-힣a-zA-Z.!?,~…]|[a-zA-Z]{4}|전화|비번|연락처|인증|비밀|주소|좌표|위도|경도|이메일|전송|공유|추적', q):
        raise ValueError


def validate_result(question, result):
    if not isinstance(result, dict) or result.get("tool") != "shortest_path":
        raise ValueError
    args = result.get("arguments")
    if not isinstance(args, dict) or set(args) != {"origin", "destination"}:
        raise ValueError
    a, b = args["origin"], args["destination"]
    if not all(isinstance(s, str) and s.strip() for s in (a, b)):
        raise ValueError
    if a not in question or b not in question[question.index(a) + len(a):]:
        raise ValueError
    if any(v.isdecimal() and not re.search(r"(?<!\d)" + re.escape(v) + r"(?!\d)", question) for v in (a, b)):
        raise ValueError
    return args


def validate_spatial(question, result):
    """모델 출력은 도구를 실행하지 않고 화면의 재검증에 쓸 조건만 돌려준다."""
    if not isinstance(result, dict) or set(result) != {"tool", "arguments"} or result["tool"] != "parcels":
        raise ValueError
    args = result["arguments"]
    if not isinstance(args, dict) or args.get("metric") not in ("sum", "count", "mean", "max"):
        raise ValueError
    required = {"scope", "metric"}
    scope = args.get("scope")
    if scope in ("place", "center", "previous"):
        required.update(("radius", "relation"))
        if type(args.get("radius")) is not int or not 10 <= args["radius"] <= 50000:
            raise ValueError
        if args.get("relation") not in ("intersect", "within"):
            raise ValueError
        if scope == "place":
            required.add("place")
            place = args.get("place")
            if not isinstance(place, str) or not re.fullmatch(r"[가-힣][가-힣0-9 ]{1,49}", place) or place not in question:
                raise ValueError
    elif scope not in ("all", "screen"):
        raise ValueError
    limits = set(args) - required
    if not required <= set(args) or limits not in (set(), {"min"}, {"max"}):
        raise ValueError
    for key in limits:
        if type(args[key]) not in (int, float) or not 0 < args[key] <= 1e12:
            raise ValueError
    return args


def choose_adapter(model, spatial, site=False):
    # 호출자는 추론이 끝날 때까지 BUSY 잠금을 유지한다. 필지 모델이 없으면 경로로 대체하지 않는다.
    if site and spatial:
        raise ValueError
    name = "site" if site else "spatial" if spatial else "default"
    if name not in model.peft_config:
        raise ValueError
    model.set_adapter(name)


def load_inference():
    if os.environ.get("HF_HOME") != str(ROOT / "cache"):
        raise SystemExit("scripts/init-data.ps1을 먼저 실행하세요.")
    os.environ.update(HF_HUB_OFFLINE="1", HF_DATASETS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    adapter = model_output(TAG) / "adapter"
    if adapter.resolve() != adapter or not (adapter / "adapter_model.safetensors").is_file():
        raise SystemExit("경로 어댑터를 먼저 학습하세요.")
    import torch
    from peft import PeftModel
    base, tokenizer = load_model("peft")
    model = PeftModel.from_pretrained(base, str(adapter), local_files_only=True)
    extra = model_output(SPATIAL_TAG) / "adapter"
    weights = extra / "adapter_model.safetensors"
    if weights.is_file():
        if weights.resolve() != weights:
            raise SystemExit("필지 모델 경로를 확인하세요.")
        model.load_adapter(str(extra), "spatial", local_files_only=True, is_trainable=False)
    bundle = model_output(SITE_TAG) / "adapter"
    site_weights = bundle / "adapter_model.safetensors"
    if site_weights.is_file():
        if site_weights.resolve() != site_weights:
            raise SystemExit("부지 어댑터 경로를 확인하세요.")
        model.load_adapter(str(bundle), "site", local_files_only=True, is_trainable=False)
    model.eval()
    model.config.use_cache = True
    model.generation_config.max_length = None

    @torch.inference_mode()
    def infer(question, spatial=False, site=False):
        choose_adapter(model, spatial, site)
        messages = [dict(role="system", content=SITE_SYSTEM if site else SYSTEM), dict(role="user", content=question)]
        data = tokenizer(prompt(tokenizer, messages), return_tensors="pt", add_special_tokens=False).to(model.device)
        n = data["input_ids"].shape[1]
        if n > 400:
            raise ValueError
        result = model.generate(**data, do_sample=False, max_new_tokens=4 if site else 112, pad_token_id=tokenizer.pad_token_id)
        answer = tokenizer.decode(result[0, n:], skip_special_tokens=True)
        if site:
            return parse_label(answer)
        check = validate_spatial if spatial else validate_result
        return check(question, json.loads(answer))
    return infer


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, *args):
        pass

    def accept_origin(self):
        origin = self.headers.get("Origin")
        paths = {"/route-intent", "/spatial-intent", "/road-network", "/ktdb-info", "/ktdb-route", "/road-context"}
        if origin == "http://127.0.0.1:5179":
            paths.add("/site-intent")
        if self.path not in paths or not allowed(self.headers.get("Host"), origin):
            self.send_error(403)
            return False
        return True

    def respond(self, status, data=None):
        binary = isinstance(data, bytes)
        payload = data if binary else (json.dumps(data, ensure_ascii=False).encode() if data else b"")
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
        self.send_header("Access-Control-Allow-Methods", "POST")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "application/zip" if binary else "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if payload:
            try:
                self.wfile.write(payload)
            except ConnectionError:
                pass

    def do_OPTIONS(self):
        if self.accept_origin():
            self.respond(204)

    def do_POST(self):
        if not self.accept_origin():
            return
        if self.headers.get_content_type() != "application/json" or "Transfer-Encoding" in self.headers:
            return self.respond(415)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2048:
                return self.respond(413)
            body = self.rfile.read(size)
            if self.path == "/road-context":
                try:
                    result = context(json.loads(body))
                except BlockingIOError:
                    return self.respond(429)
                except (OSError, csv.Error):
                    return self.respond(502)
                return self.respond(200, result)
            if self.path == "/ktdb-info":
                if body != b"{}":
                    return self.respond(400)
                return self.respond(200, self.server.ktdb.info())
            if self.path == "/road-network":
                if body != b"{}":
                    return self.respond(400)
                if not BUSY.acquire(blocking=False):
                    return self.respond(429)
                try:
                    archive = its_archive()
                except (OSError, ValueError):
                    return self.respond(502)
                finally:
                    BUSY.release()
                self.connection.settimeout(90)
                return self.respond(200, archive)
            question = parse_body(body)
            if self.path == "/site-intent":
                validate_site(question)
        except (ValueError, RecursionError):
            return self.respond(400)
        if not BUSY.acquire(blocking=False):
            return self.respond(429)
        try:
            if self.path == "/site-intent":
                pair = {"intent": parse_label(self.server.infer(question, site=True))}
            else:
                pair = self.server.infer(question, spatial=True) if self.path == "/spatial-intent" else self.server.infer(question)
        except (ValueError, RecursionError):
            return self.respond(422)
        except RuntimeError:
            return self.respond(503)
        finally:
            BUSY.release()
        if self.path == "/ktdb-route":
            try:
                pair = self.server.ktdb.answer(pair)
            except ValueError:
                return self.respond(404)
        self.respond(200, pair)


if __name__ == "__main__":
    with ThreadingHTTPServer((HOST, PORT), Handler) as service:
        service.ktdb = KTDBChat.load(national=KTDB_NETWORK.is_file())
        service.infer = load_inference()
        print(f"최단거리 {TAG} · 필지 분석 옵션 {SPATIAL_TAG} 준비 완료 {HOST}:{PORT}", flush=True)
        service.serve_forever()
