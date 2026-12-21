"""로컬 추론기 입력에 공통으로 적용하는 JSON과 질문 검사."""
import json
import re
import unicodedata


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _invalid_number(_):
    raise ValueError


def read_payload(body):
    # 중복 필드, 비표준 숫자와 잘못된 문자 인코딩은 호출 전 거절한다.
    return json.loads(body.decode('utf-8'), object_pairs_hook=_unique, parse_constant=_invalid_number)


def parse_body(body):
    data = read_payload(body)
    if not isinstance(data, dict) or set(data) != {"question"}:
        raise ValueError
    question = data["question"]
    if not isinstance(question, str) or not question.strip() or len(question) > 160:
        raise ValueError
    if re.search(r"[<>\x00-\x1f\x7f-\x9f\ud800-\udfff]|\d+\.\d+", question.replace("->", "")):
        raise ValueError
    return question.strip()


def validate_site(question):
    # 부지 모델에는 도구 선택에 필요한 문장만 보낸다. 수치·위치·인증 정보는 제외한다.
    q = re.sub(r'[\s\u200b-\u200f\ufeff]', '', unicodedata.normalize('NFKC', question))
    if not 3 <= len(q) <= 150 or len(question) > 150 or re.search(
            r'[^가-힣a-zA-Z.!?,~…]|[a-zA-Z]{4}|전화|비번|연락처|인증|비밀|계좌|소유자|주인|주민번호|주소|좌표|위도|경도|이메일|전송|공유|추적', q):
        raise ValueError
