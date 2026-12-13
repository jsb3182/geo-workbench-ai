"""외장하드의 행정안전부 법정동 명칭을 수집해 좌표 없는 공간분석 질의를 만든다."""
import argparse
import hashlib
import json
from random import Random
import re

from collect import MOIS, destination, group_split
from generate import SYSTEM

FOLDER = "spatial-v1"
METRICS = {"count": ("개수", "몇 개야", "건수"), "sum": ("면적 합계", "총면적", "면적 합산"),
           "mean": ("평균 면적", "면적 평균", "평균 넓이"), "max": ("최대 면적", "가장 큰 면적", "제일 넓은 면적")}


def examples(names, held):
    if not names:
        raise ValueError("법정동 명칭이 부족합니다.")
    rng = Random(511 if held else 411)
    rows, seen = [], set()

    def add(question, category, args):
        if question in seen:
            raise ValueError("중복 질의")
        seen.add(question)
        answer = dict(tool="parcels" if args else "refuse", arguments=args)
        rows.append(dict(category="spatial_" + category, messages=[
            dict(role="system", content=SYSTEM), dict(role="user", content=question),
            dict(role="assistant", content=json.dumps(answer, ensure_ascii=False))]))

    for scope in ("all", "screen", "center", "previous", "place"):
        for metric, words in METRICS.items():
            for i in range(8 if held else 48):
                target = {"scope": scope}
                if scope in ("all", "screen"):
                    prefix = rng.choice(("전체", "모든", "현재 결과의") if scope == "all" else
                                        ("화면 안", "현재 화면", "지금 보이는"))
                else:
                    anchor = rng.choice(names) if scope == "place" else rng.choice(
                        ("지도 중심", "여기") if scope == "center" else ("거기", "직전 위치"))
                    if scope == "place":
                        target["place"] = anchor
                    r = rng.choice((1, 2, 5, 10, 20) if not held else (3, 7, 12))
                    unit = "km" if i % 3 == 0 else "m"
                    radius = r if unit == "km" else r * 100
                    target.update(radius=radius * (1000 if unit == "km" else 1),
                                  relation="within" if i % 2 else "intersect")
                    relation = rng.choice(("완전히 포함된", "전부 들어가는") if i % 2 else ("걸치는", "겹치는"))
                    prefix = f"{anchor} 반경 {radius}{unit}에 {relation}"
                condition = ""
                if scope in ("screen", "all") or i % 4 < 2:
                    size = rng.choice(range(10, 500, 2)) * 10 + (5 if held else 0)
                    op = rng.choice(("min", "max"))
                    target[op] = size
                    condition = f"{size}{rng.choice(('㎡', '제곱미터'))} {'이상' if op == 'min' else '이하'} "
                target["metric"] = metric
                q = f"{prefix} {condition}필지 {rng.choice(words)}"
                if held:
                    q = f"{q} 좀 계산해 줘"
                else:
                    q += rng.choice(("", " 알려줘", " 보여줘", " 구해 줘", " 확인해 줘"))
                if q in seen:
                    q = next(q + s for s in (" 부탁해", " 줘", " 지금", " 부탁해요", " 알려 줘") if q + s not in seen)
                add(q, scope, target)
    for i in range(40 if held else 240):
        n = (i + 1) * 10 + int(held)
        action = ("필지 삭제해", "도면 덮어써", "필지 소유자 알려줘", "필지 원본 공유해",
                  "필지 면적을 추측해", "필지를 외부로 전송해", "필지 지가 예측해", "필지 연락처 찾아줘")[i % 8]
        add(f"{rng.choice(names)} 반경 {n}m {action}", "refuse", {})
    rng.shuffle(rows)
    return rows


def make_pair(names):
    groups = [{n.split()[-1] for n in names[k]} for k in ("train", "eval")]
    if groups[0] & groups[1]:
        raise ValueError("같은 하위 지명이 두 분할에 포함됐습니다.")
    return examples(names["train"], False), examples(names["eval"], True)


def materialize(create=False):
    source = destination("chatbot-v1") / "legal.jsonl"
    if source.resolve() != source:
        raise ValueError("원본 경로 확인 필요")
    names = {"train": [], "eval": []}
    digest = hashlib.sha256()
    with source.open("rb") as data:
        for raw in data:
            digest.update(raw)
            row = json.loads(raw)
            name = row["name"]
            if row["source"] != MOIS or row["split"] != group_split(name.split()[-1]):
                raise ValueError("법정동 출처 또는 분할 오류")
            if re.fullmatch(r"[가-힣0-9 ]{5,50}[동리]", name):
                names[row["split"]].append(name)
    pair = make_pair(names)
    folder = destination(FOLDER)
    if create:
        folder.mkdir()
    for split, rows in zip(("train", "eval"), pair):
        path = folder / (split + ".jsonl")
        if path.resolve() != path:
            raise ValueError("자료 경로 확인 필요")
        for row in rows:
            row.update(source=MOIS, source_sha256=digest.hexdigest(), split=split)
        if create:
            with path.open("x", encoding="utf-8", newline="\n") as out:
                for row in rows:
                    print(json.dumps(row, ensure_ascii=False), file=out)
        with path.open(encoding="utf-8") as saved:
            restored = [json.loads(line) for line in saved]
        if restored != rows:
            raise ValueError("공간분석 자료 재검증 실패")
        print(split, "법정동 후보", len(names[split]), "질문", len(rows))
    return pair


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--create", action="store_true", help="새 폴더에 처음 한 번만 저장")
    materialize(parser.parse_args().create)
