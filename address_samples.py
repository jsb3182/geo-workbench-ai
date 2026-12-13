"""AI Hub 전사에서 문장 안에 실제로 나타나는 주소 표현만 학습한다."""
import hashlib
import json
import re

from aihub import RIGHTS, SOURCE
from collect import destination
from generate import SYSTEM

ADDRESS_SYSTEM = ('발화에서 직접 언급한 주소나 장소 표현만 그대로 추출하세요. '
                  '실제 주소나 좌표를 추측하지 말고 {"address": "추출한 표현"} 형식으로만 답하세요.')
RISK = re.compile(r"@|(?:\d[\s.()-]*){7,}|https?://|비밀번호|주민등록|계좌|전화번호|"
                  r"\d+ *(?:동 *\d+|호|층)|우리 *집|아파트|빌라|자택|집주소|<\||[{}]")


def address_chat(row):
    for turn in row["turns"]:
        text, name = turn["text"].strip(), turn["expression"].strip()
        if (not 3 <= len(name) <= 45 or not 8 <= len(text) <= 120 or name not in text
                or name == text or RISK.search(text) or not re.search("[가-힣]", name)):
            continue
        return {"category": "address", "messages": [
            {"role": "system", "content": ADDRESS_SYSTEM},
            {"role": "user", "content": text},
            {"role": "assistant", "content": json.dumps({"address": name}, ensure_ascii=False)},
        ]}
    return None


def keys(row):
    messages = row["messages"]
    return tuple("".join(text.split()) for text in (
        messages[1]["content"], json.loads(messages[2]["content"])["address"]))


def select_rows(rows, size, exclude):
    known = {key for r in exclude for key in keys(r)}
    result = []
    for row in rows:
        if not row:
            continue
        question, answer = keys(row)
        if question in known or answer in known:
            continue
        known.update([question, answer])
        result.append(row)
        if len(result) == size:
            return result
    raise ValueError("중복 제외 후 충분한 학습 후보가 없습니다.")


def check_splits(train, test):
    known = set()
    for row in train + test:
        q, a = keys(row)
        if q in known or a in known or a not in q or RISK.search(q):
            raise ValueError("질문 또는 정답이 중복되거나 학습 조건과 맞지 않습니다.")
        known.update([q, a])


def candidates(split):
    path = destination("address-71556-clean-v1") / (split + ".jsonl")
    if path.resolve() != path or path.is_symlink():
        raise ValueError("데이터 경로 확인 필요")
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["rights"] != RIGHTS or row["source"] != SOURCE or row["split"] != split:
                raise ValueError("출처 또는 분할 오류")
            sample = address_chat(row)
            if sample:
                # 파일 순서나 지역별 정렬에 치우치지 않도록 질문의 해시를 기준으로 추출한다.
                yield hashlib.sha256(sample["messages"][1]["content"].encode()).digest(), sample


def address_splits():
    def select(split, size, skip):
        import heapq
        pool = heapq.nsmallest(size * 4, candidates(split), key=lambda p: p[0])
        return select_rows((r for _, r in pool), size, skip)

    test = select("validation", 100, [])
    train = select("train", 400, test)
    check_splits(train, test)
    return train, test


def road_rows(start, count):
    # 브이월드 지오코더의 도로명 조회 형식만 사용하며 API 응답은 저장하지 않는다.
    for i in range(start, start + count):
        name = ("솔빛로", "다온길", "가상대로", "예시로12길")[i % 4]
        road = f"가상시 예제{i % 13 + 1}구 {name} {i + 1}"
        prompt = (f"{road} 좌표 알려줘.", f"도로명주소 {road} 검색해 줘.",
                  f"지도로 {road} 찾아줘.", f"{road} 위치가 어디야?")[i % 4]
        answer = {"tool": "geocode", "arguments": {"address": road, "type": "ROAD"}}
        yield {"category": "road", "messages": [
            {"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt},
            {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)}]}
