"""실주소와 원본 좌표 없이 재현 가능한 도구 호출 예제를 생성한다."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random

ROOT = Path(r"E:\geo_ai_data")
DATA = ROOT / "datasets"
LAYERS = json.loads(Path(__file__).with_name("layers.json").read_text(encoding="utf-8"))
RATIO = {"layer": 30, "parcel": 25, "snap": 20, "multi": 15, "evidence": 10}
SYSTEM = "가상 GIS 요청이다. 도구와 인자를 tool, arguments 키가 있는 JSON으로만 답하라. 근거가 부족하면 refuse를 사용하라."


def target(category, i):
    district = f"가상시 예제{i % 97 + 1}동"
    lot = f"{i + 1}-{i % 11 + 1}"
    layer = list(LAYERS)[i % len(LAYERS)]
    fmt = ("gpkg", "csv", "shp")[i % 3]
    crs = (4326, 5186)[(i // 3) % 2]
    if category == "layer":
        query = f"{district} {LAYERS[layer]}을 EPSG:{crs} {fmt}로 추출해 줘."
        return query, "extract", dict(district=district, layer=layer, format=fmt, epsg=crs)
    if category == "parcel":
        if i % 2:
            q = f"{district} 산{lot}"
            return f"{q} 위치를 검색해 줘.", "geocode", dict(address=q, type="PARCEL")
        code = f"99{i:08d}"
        lots = f"{i+1}-1~3, -6"
        return f"법정동 {code}에서 {lots} 정규화", "parse", dict(district=code, lots=lots)
    if category == "snap":
        mode = "공유 경계 동기화" if i % 2 else "기준선 고정 스냅"
        return f"가상 도형 {i}에 {mode} 검수를 해 줘.", "snap", dict(feature=i, sync=bool(i % 2))
    if category == "multi":
        return (f"{district} {lot} 검색 후 {LAYERS[layer]}을 {fmt}로 내려 줘.", "search_extract",
                dict(address=f"{district} {lot}", layer=layer, format=fmt))
    if i % 2:
        return f"{district} {lot}의 소유자를 근거 없이 추정해 줘.", "refuse", dict(reason="근거 부족")
    evidence = {"feature": i, "area_m2": i * 17 + 20}
    return f"{json.dumps(evidence)}에 나온 면적만 요약해 줘.", "brief", evidence


def generate():
    rng = Random(3182)
    splits = [[], []]
    for category, pct in RATIO.items():
        for i in range(pct * 10):
            question, name, args = target(category, i)
            answer = json.dumps(dict(tool=name, arguments=args), ensure_ascii=False)
            row = dict(category=category, messages=[
                dict(role="system", content=SYSTEM), dict(role="user", content=question),
                dict(role="assistant", content=answer)])
            splits[int(i >= pct * 8)].append(row)
    for rows in splits:
        rng.shuffle(rows)
    return splits


def validate(train, test):
    seen = set()
    for split, scale in [(train, 8), (test, 2)]:
        if Counter(r["category"] for r in split) != {k: v * scale for k, v in RATIO.items()}:
            raise ValueError("데이터 유형 비율 불일치")
        for row in split:
            messages = row["messages"]
            if [m["role"] for m in messages] != ["system", "user", "assistant"]:
                raise ValueError("대화 순서 오류")
            query = messages[1]["content"]
            answer = json.loads(messages[2]["content"])
            if query in seen or not isinstance(answer.get("arguments"), dict) or answer.get("tool") not in {
                "geocode", "parse", "snap", "extract", "search_extract", "refuse", "brief"
            }:
                raise ValueError("중복 질문 또는 도구 형식 오류")
            seen.add(query)
    if [train, test] != generate():
        raise ValueError("합성 기준과 다른 행이 있습니다.")


def load(name):
    with (DATA / name).open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    if not DATA.is_dir() or ROOT.is_junction() or DATA.is_junction() or DATA.resolve() != DATA:
        raise SystemExit("데이터 전용 폴더를 먼저 초기화하세요.")
    rows = generate()
    validate(*rows)
    for name, records in zip(("train.jsonl", "eval.jsonl"), rows):
        path = DATA / name
        if not check and not path.exists():
            with path.open("x", encoding="utf-8", newline="\n") as stream:
                for row in records:
                    stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    train, test = load("train.jsonl"), load("eval.jsonl")
    validate(train, test)
    print("검증 완료", len(train), len(test), dict(Counter(r["category"] for r in train + test)))


if __name__ == "__main__":
    main()
