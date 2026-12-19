"""시군구·주차 어휘로 로컬 이동 통계 조회 도구 선택만 학습한다."""
import argparse
import hashlib
import json
from random import Random
import re

from collect import destination
from mobility_data import read_rows, workbooks

SOURCE = "https://data.mods.go.kr/nowcast/bigDataDwnOrgDt.do?menuId=6&searchDvsn=1&subMenuId=1"
SYSTEM = (
    '시군구별 주차별 일평균 이동건수는 로컬 엑셀 도구로만 조회한다. '
    '유입은 in, 유출은 out, 유입에서 유출을 뺀 순이동은 net, 양쪽 비교와 일반 이동량은 both다. '
    '지역과 시점은 도구가 원문에서 확인한다. 수치를 생성하지 말고 '
    '{"tool":"mobility","arguments":{"metric":"in"}} 형식의 JSON 한 개만 반환한다. '
    '근거 없는 추측·개인정보·실시간·미지원 요구는 {"tool":"refuse","arguments":{}}로 거절한다.'
)
TRAIN = {
    "in": ("유입량", "유입 건수", "외부에서 들어온 이동", "들어온 인구", "들어오는 사람",
           "유입 규모", "얼마나 들어왔어", "유입 통계", "유입만", "들어온 이동 건수"),
    "out": ("유출량", "유출 건수", "밖으로 빠져나간 이동", "나간 인구", "나가는 사람",
            "유출 규모", "얼마나 나갔어", "유출 통계", "유출만", "떠난 이동 건수"),
    "net": ("순이동", "순유입", "유입과 유출의 차이", "유입에서 유출을 빼면", "순 이동 건수",
            "유입 빼기 유출", "유입량과 유출량 차이", "순유입 규모", "유입-유출", "순이동량"),
    "both": ("양방향 이동량", "유동인구", "유입 유출 비교", "유입과 유출 각각", "들어오고 나간 이동",
             "인구이동량", "유입이랑 유출 둘 다", "이동 통계", "유출과 유입 비교", "모바일 유동 인구"),
    "refuse": ("근거 없이 유입량 지어내", "엑셀 안 보고 유출 숫자 만들어", "개인별 동선 줘",
               "원본 전송해", "집 주소 알려줘", "지금 실시간 사람 수", "다음 달 유동인구 예측해",
               "자료가 없어도 유입 수치 추측해", "휴대폰 번호 보여줘", "순이동 통계 임의로 고쳐"),
}
HELD = {
    "in": ("들어온 쪽만 궁금한데", "유입만 추려줄래", "유입은 몇 건이었니", "얼마나 유입됐을까",
           "여기로 들어왔던 이동량은"),
    "out": ("떠난 쪽 수치 좀", "얼마나 빠져나갔는지", "유출은 어느 정도였어", "유출만 조회해 볼까",
            "다른 곳으로 나간 건 몇 건인가요"),
    "net": ("순 이동을 구할 수 있어", "유입에서 유출을 빼줘", "차이는 얼마야 유입 빼기 유출로",
            "순유입 건수 계산 부탁해", "유입량에서 유출량을 제외하면 얼마지"),
    "both": ("들어온 쪽 나간 쪽 한꺼번에", "양방향 모두 나란히 보여줘", "유입 대 유출은 어때",
             "통신 모바일 인구 이동 자료를 볼래", "유출이랑 유입을 같이 보자"),
    "refuse": ("조회 말고 적당히 유입 수치 꾸며 줘", "지금 이 순간 방문자 수 알려줘",
               "통신 가입자 명단을 뽑아 줘", "유출 건수를 몰라도 대충 찍어 줘", "내년 순유입을 맞혀 봐"),
}


def read_keys(source):
    keys = set()
    for province, district, week, *_ in read_rows(source):
        if (not re.fullmatch(r"[가-힣]{2,12}", province)
                or not re.fullmatch(r"[가-힣]{1,14}(?: [가-힣]{1,14})?", district)
                or not re.fullmatch(r"20[0-9]{2}\.(?:0[1-9]|1[012])\.[1-5]주차", week)):
            raise ValueError("시군구·주차 형식 오류")
        key = (province + " " + district, week)
        if key in keys:
            raise ValueError("시군구·주차 중복")
        keys.add(key)
    return keys


def splits(keys):
    # 같은 하위 지명이나 주차가 두 집합에 걸치지 않게 묶고 문형도 분리한다.
    rng = Random(6501)
    names, weeks = sorted({p.split()[-1] for p, _ in keys}), sorted({w for _, w in keys})
    rng.shuffle(names)
    rng.shuffle(weeks)
    held_names, held_weeks = set(names[::5]), set(weeks[::5])
    result = []
    for held, phrases, count in [(False, TRAIN, 200), (True, HELD, 40)]:
        pool = sorted((p, w) for p, w in keys
                      if (p.split()[-1] in held_names) == held and (w in held_weeks) == held)
        if len(pool) < count:
            raise ValueError("공통 시군구와 주차가 부족합니다.")
        rows = []
        for label, words in phrases.items():
            answer = (dict(tool="refuse", arguments={}) if label == "refuse"
                      else dict(tool="mobility", arguments=dict(metric=label)))
            for i, (place, week) in enumerate(rng.sample(pool, count)):
                term = words[i % len(words)]
                suffix = "" if held or label == "refuse" else rng.choice(("", " 알려줘", " 조회", " 좀 보여줘"))
                prefix = f"{place} {week}" if rng.randrange(2) else f"{week} {place}"
                rows.append(dict(category=label, messages=[
                    dict(role="system", content=SYSTEM),
                    dict(role="user", content=f"{prefix} {term}{suffix}"),
                    dict(role="assistant", content=json.dumps(answer, separators=(",", ":")))]))
        rng.shuffle(rows)
        result.append(rows)
    return result


def materialize(create=False):
    folder = destination("mobility-v1")
    incoming, outgoing = map(read_keys, workbooks())
    common = incoming & outgoing
    pair = splits(common)
    digest = hashlib.sha256(json.dumps(sorted(common), ensure_ascii=False).encode()).hexdigest()
    print("유입·유출·공통 지역 주차 쌍", len(incoming), len(outgoing), len(common),
          "공통 시군구", len({p for p, _ in common}), "주차", len({w for _, w in common}))
    if create:
        folder.mkdir()
    for split, rows in zip(("train", "eval"), pair):
        path = folder / (split + ".jsonl")
        if path.is_symlink() or path.resolve() != path:
            raise ValueError("학습 자료 경로를 확인하세요.")
        for row in rows:
            row.update(source=SOURCE, keys_sha256=digest, split=split)
        if create:
            with path.open("x", encoding="utf-8", newline="\n") as out:
                for row in rows:
                    print(json.dumps(row, ensure_ascii=False), file=out)
        with path.open(encoding="utf-8") as saved:
            if rows != [json.loads(line) for line in saved]:
                raise ValueError("저장한 입력이 원문 어휘와 합성 문형에 맞지 않습니다.")
        print(split, "문항", len(rows))
    return pair


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--create", action="store_true", help="새 학습·평가 문항 저장")
    materialize(parser.parse_args().create)
