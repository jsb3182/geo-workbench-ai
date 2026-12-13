"""실제 도로망 없이 한국어 최단거리 도구 호출을 학습한다."""
import json
from random import Random

from generate import SYSTEM

TRAIN = (
    "{}에서 {}까지 최단거리 알려줘", "{}에서 {}까지 최단 경로 분석해줘",
    "{} → {} 최단거리", "{}부터 {}까지 제일 짧은 길은?",
    "도로망 기준 {}에서 {}까지 몇 km야?", "{}에서 {} 가는 가장 짧은 경로 찾아 줘",
    "노드 {}에서 노드 {}까지 링크 길이 합이 최소인 경로", "출발지 {} 도착지 {} 최단 경로",
    "{} 에서 {} 까지 거리", "{}에서 {}까지 도로 거리 좀 계산해 줘",
    "{} -> {}", "{}에서 {}까지 얼마나 멀어?", "{}에서 {}까지 가는 길",
    "KTDB {}에서 {}까지 최단거리 분석", "{}에서 {}까지 최소 거리로 가고 싶어",
    "{}와 {} 사이 최단거리",
)
TEST = (
    "{}에서 {}까지 도로로 제일 짧게 가면 몇 킬로야?", "{} → {} 링크 합계가 가장 짧은 길 좀",
    "출발 {} 도착 {} 최단거리 계산 부탁해", "노드 {}에서 {}까지 거리 분석해 봐",
    "{}에서 {}까지 가는 최단 경로가 궁금해",
)


def route_rows(evaluation=False):
    rng = Random(763 if evaluation else 3182)
    roots = ("노을", "다래", "수풀", "바람", "미르", "동백", "금빛", "구름") if evaluation else (
        "다온", "봄빛", "해솔", "누리", "마루", "별빛", "가온", "새봄", "은하", "새롬", "솔빛", "나래")
    names = [a + b for a in roots for b in ("사거리", "역", "교차로", "시청", "삼거리", "공원", " 터미널", "대교")]
    ids = [str((7200000000 if evaluation else 3100000000) + i * 100) for i in range(80)]
    rows, seen = [], set()
    while len(rows) < (60 if evaluation else 480):
        i = len(rows)
        a, b = rng.sample(ids if i % 3 == 0 else names, 2)
        negative = i % 6 == 5
        if negative:
            template = rng.choice(("{}에서 {}까지 실시간 교통 알려줘", "{}에서 출발할게",
                                   "{}에서 {}까지 도착시간 예측해 줘", "{}까지 최단거리"))
            tool, args = "refuse", {"reason": "근거 부족"}
        else:
            template = rng.choice(TEST if evaluation else TRAIN)
            tool, args = "shortest_path", {"origin": a, "destination": b}
        query = template.format(a, b)
        if query in seen:
            continue
        seen.add(query)
        rows.append(dict(category="route_refusal" if negative else "route", messages=[
            dict(role="system", content=SYSTEM), dict(role="user", content=query),
            dict(role="assistant", content=json.dumps(dict(tool=tool, arguments=args), ensure_ascii=False))]))
    return rows
