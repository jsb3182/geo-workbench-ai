"""KTDB 교통분석용 네트워크 구축 보고서 표 6-4, 6-5의 방향별 통행거리."""
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
import os
import re
from urllib.request import urlopen

from generate import DATA, ROOT, SYSTEM

URL = "https://www.ktdb.go.kr/DATA/pblcte/20261020050440656.pdf"
DIGEST = "912eebc3658a814f3a06ca5cb23ff393e2eca1f3537ebe9ec8fe23d834b3d9ca"
PATH = DATA / "ktdb-report-2024-6-4-6-5.jsonl"


def extract_rows(text, table):
    result = []
    for line in text.splitlines():
        labels, *nums = line.strip().rsplit(None, 4) or [""]
        if len(nums) != 4 or not all(re.fullmatch(r"[+-]?\d+\.\d+", n) for n in nums):
            continue
        areas = re.split(r"\s+(?=[가-힣]+(?:도|광역시|특별시|특별자치시)\s)", labels)
        if len(areas) != 2:
            raise ValueError("시도 구분 오류")
        a, b = areas
        old, km, delta, pct = map(Decimal, nums)
        # 반올림 오차 밖의 차이와 보고서의 도·군 불일치를 보정하지 않고 제외한다.
        if (old <= 0 or km <= 0 or abs(km - old - delta) > Decimal("0.1") or
                abs(100 * delta / old - pct) > Decimal("0.2") or
                "전라북도 함평군" in (a, b)):
            continue
        result.append(dict(origin=a, destination=b, meters=int(km * 1000), previous=int(old * 1000),
                           table=table, source=URL, year=2024))
    return result


def collect():
    import pdfplumber
    with urlopen(URL, timeout=90) as response:
        pdf = response.read(8_000_000)
    if sha256(pdf).hexdigest() != DIGEST:
        raise ValueError("공식 보고서가 변경되어 표 위치를 다시 확인해야 합니다.")
    rows = []
    with pdfplumber.open(BytesIO(pdf)) as doc:
        for page, table in [(187, "6-4"), (188, "6-5")]:
            text = doc.pages[page].extract_text()
            if f"표 {table}" not in text or len(doc.pages[page].extract_table()) != 22:
                raise ValueError("보고서 표 머리글 또는 행 수 오류")
            rows.extend(extract_rows(text, table))
    if not 32 <= len(rows) <= 40 or len({(r["origin"], r["destination"]) for r in rows}) != len(rows):
        raise ValueError("표 추출 검증 실패")
    return rows


def load_report():
    if os.environ.get("HF_HOME") != str(ROOT / "cache") or PATH.resolve() != PATH:
        raise ValueError("데이터 폴더 초기화 필요")
    with PATH.open(encoding="utf-8") as src:
        rows = [json.loads(line) for line in src]
    if any(row["source"] != URL or row["year"] != 2024 for row in rows):
        raise ValueError("공식 보고서와 다른 출처 또는 연도")
    return rows


def lookup(rows, start, end):
    def resolve(name):
        names = {r[key] for r in rows for key in ("origin", "destination")}
        matches = {n for n in names if n == name or n.endswith(" " + name)}
        return next(iter(matches)) if len(matches) == 1 else None
    a, b = resolve(start), resolve(end)
    return next((r for r in rows if (r["origin"], r["destination"]) == (a, b)), None)


def report_questions(rows):
    train, test = [], []
    groups = {}
    for row in rows:
        a, b = row["origin"], row["destination"]
        held = groups.setdefault(tuple(sorted((a, b))), len(groups) % 5 == 4)
        forms = ("{}에서 {}까지 도로 통행거리는 얼마야?", "국가교통DB {} → {} 거리 알려줘") if held else (
            "{}에서 {}까지 최단거리 알려줘", "KTDB {}에서 {}까지 통행거리 조회",
            "출발지 {} 도착지 {} 최단 경로", "{} → {}", "{}에서 {}까지 몇 km야?",
            "국가교통DB에서 {}부터 {}까지 거리 알려줘")
        for form in forms:
            answer = dict(tool="shortest_path", arguments=dict(origin=a, destination=b))
            (test if held else train).append(dict(category="ktdb_region", messages=[
                dict(role="system", content=SYSTEM), dict(role="user", content=form.format(a, b)),
                dict(role="assistant", content=json.dumps(answer, ensure_ascii=False))]))
    return train, test


if __name__ == "__main__":
    if os.environ.get("HF_HOME") != str(ROOT / "cache") or PATH.resolve() != PATH:
        raise SystemExit("데이터 초기화가 필요합니다.")
    rows = collect()
    if not PATH.exists():
        with PATH.open("x", encoding="utf-8", newline="\n") as file:
            for row in rows:
                file.write(json.dumps(row, ensure_ascii=False) + "\n")
    if load_report() != rows:
        raise ValueError("기존 파일과 다릅니다.")
    print("검증된 구간", len(rows), "제외", 40 - len(rows), "질문 수", list(map(len, report_questions(rows))))
