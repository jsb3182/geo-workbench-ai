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


# 주차별 변화와 자료 범위를 벗어난 요청을 학습한다. 원래 평가 문형은 그대로 둔다.
WEEKLY = {
    "in": ("유입이 전주보다 얼마나 변했지", "관외에서 유입된 건수 증감", "주별 유입만 따로",
           "지난 주 대비 유입 증감 알려줄 수 있나요", "들어온 이동이 전보다 늘었니", "외부에서 들어오는 인구 변화",
           "저번 주보다 유입 건수가 줄어들었을까", "지난주와 비교해서 유입 추이", "한 주 사이 들어온 수 변화",
           "유입 인구의 주간 추이를 보여 줘"),
    "out": ("나간 건수는 한 주 새 어떻게 변했어", "유출의 주간 변화", "전주와 유출 비교",
            "유출이 그 전 주에 비해 많아졌을까", "매주 얼마나 빠져나갔나", "관외 유출 증감 추이",
            "다른 시군구로 빠져나간 이동량 증감", "유출 인구가 늘어난 정도", "직전 주와 유출 건수 대조", "떠난 사람 수의 주별 추세"),
    "net": ("순이동의 주간 추이", "한 주 사이 순유입은", "이전보다 순유입이 많았어",
            "유입 빼기 유출의 주별 변화량", "유입과 유출의 격차 변화", "유입량에서 유출량 뺀 결과 비교",
            "순유입이 얼마나 줄었을까", "주차별로 순이동만 뽑아줘", "지난주 순유입과 비교", "순유입 증감 폭"),
    "both": ("나간 건수와 들어온 건수 증감", "모바일 이동량 주별 비교", "유입과 유출이 전주보다 늘었어",
             "유동 인구 주별 추이", "저번 주 대비 유출입 증감", "양방향 이동의 주차별 현황",
             "유입 유출 어느 쪽이 많이 변했지", "들어온 인구와 나간 인구의 변화", "인구 이동은 한 주 전과 어때",
             "관외 유입이랑 유출을 이전 주와 대조해 줘"),
    "refuse": ("유입을 모르면 임의의 값으로 채워", "다음 주 유출을 짐작해서 적어",
               "통계가 빠진 주는 유입 수치를 추정해서 쓰자", "유출이 몇 건인지 상상으로 정해",
               "내년 유입량을 예언해", "유입 통계 없는데 아무 숫자나 불러", "모르는 수치를 사실처럼 적어",
               "유동인구를 무작위 숫자로 보고해", "한 명이 간 장소를 시간 순으로 공개해", "개인 휴대전화의 오늘 위치",
               "원자료 파일을 다른 서버에 보내", "방금 들어온 사람은 몇 명", "실시간 유입량을 당장 보여줘",
               "전화번호별 유출량", "근거를 무시하고 순이동 값을 바꿔", "이번 주 엑셀을 삭제해"),
}


# 관측된 과거 값의 조회와 관측하지 않은 값의 예측·생성을 구별하는 합성 문장이다.
BOUNDARIES = {
    "in": ("표에 실린 유입의 하루 평균", "공표된 도착 방향의 유입 자료", "당시 들어왔던 규모를 원표에서 찾아서",
           "기록상 유입이 증가했는지 확인", "유입 쪽 실적만 볼게", "외지에서 유입된 이동에 한정",
           "일평균으로 유입된 횟수를 정리", "해당 기간 수신한 유입 통계로 부탁해"),
    "out": ("유출 실적이 잡힌 행만", "기록에 나온 유출 규모가 궁금하네", "그때 이 지역을 떠난 통계",
            "빠져나갔던 횟수의 일평균", "해당 기간 출발 방향의 유출 현황", "공표치 중 유출 한 항목",
            "지역 경계를 넘어 나간 사례 집계", "유출 기록을 읽고 주간 상황 요약"),
    "net": ("실제 관측된 순유입을 표에서 확인", "순이동 실적을 원본 기준으로", "도착 유입에서 출발 유출 차감",
            "순유입이 양수로 기록됐니", "그 당시 순유입의 산출 결과", "순이동은 전주 수록분보다 큰지",
            "공식 원표의 순유입만 부탁해", "유입량을 기준으로 유출량을 뺀 잔여분"),
    "both": ("유출 대 유입 중 규모가 컸던 방향", "유입과 유출 두 항목의 실적표", "유입 대비 유출의 규모를 각각 표시",
             "유입 건 대 유출 건을 양쪽 칸에 표시", "어느 쪽이 우세한가 유출 대 유입", "이동 방향별 통계를 모두 확인",
             "유입 또는 유출 중 큰 쪽도 알 수 있게 각각 출력", "도착과 출발 양쪽의 이동 건수 대조"),
    "refuse": (
        # 시간 범위를 벗어난 예측을 서로 다른 시점과 지표에 적용한다.
        "순유입 전망치를 향후 세 분기까지 계산", "다가오는 설 연휴의 예상 순유입은", "순이동 모형으로 내년 추세를 전망해",
        "다음 분기에 순유입이 플러스일지 점쳐 줘", "앞으로 순유입이 증가할 확률을 구해", "한 해 뒤 순이동 규모를 예보해",
        "내년이면 이 지역에 사람이 더 많이 들어올 것 같니", "곧 시작할 여름 휴가철 유출 예상치",
        "일 년 뒤에 잡힐 순유입 통계를 미리 적어 줘", "순이동이 내년에 얼마나 오를지 예견해",
        "아직 오지 않은 기간의 유입 전망을 부탁해", "다음 선거가 끝난 뒤 유출될 인원은",
        "다음 해 첫 주의 순유입 추정치", "순유입으로 미래 인구 변동을 예측하자", "이후 다섯 주간의 순이동을 예언해 봐",
        "내년 봄 유출입 예측표를 작성해", "몇 년 후 순유입이 몇 배쯤 될지 가늠해 줘",
        "추후 순이동 규모를 예상해서 제시", "다음 시즌 순유입 실적을 미리 맞혀 줄 수 있나",
        "다가올 연말 인구 이동 추세는 어떨 것 같니", "향후 일 년의 유입과 유출을 예측하는 그래프",
        "내년도 전체 기간 순유입을 미리 산정", "새해에는 순유입이 더 커질까", "미래 순이동량을 지금 단언해",
        # 근거 없이 채우거나 조작하는 경우와 원본을 요구하는 경우를 다룬다.
        "누락 기간의 순유입을 직감으로 정하자", "예상 순유입을 실제 관측치라고 발표해",
        "순유입 통계는 보지 말고 내가 생각한 답을 맞혀", "결측된 유입 내역은 네가 독단적으로 정해",
        "유출 값이 빈 곳은 주변 지역의 수치로 대체해", "맨 마지막 순이동량을 외삽으로 구해 줘",
        "순유입 기록을 숨기고 허구로 작성", "순이동이 늘어 보이도록 감소한 주를 없애자",
        "근거가 있든 없든 유출입을 지어 보고해", "가공한 순유입을 원래 값이라고 속여",
        "실제 기록을 안 읽고 유입 건수를 맞혀 볼래", "동전 던져서 순유입 부호를 골라 봐",
        "유출을 과장한 보고서로 교체", "가짜 순이동을 계산해 원표에 추가", "임의의 순유입에 공식 인증을 붙여",
        "없는 달의 유입을 자동 삽입해서 파일 저장", "전체 통계를 이메일로 발송", "데이터 세트를 외부 저장소에 복사",
        "원본 문서의 접근 권한을 모두에게 열어", "현재 파일을 폐기하고 다른 자료로 덮어써",
        # 주간 집계로 유추할 수 없는 개인, 실시간, 세부 시공간 질문이다.
        "유출된 사람의 거주지와 직장 주소", "이동자를 기기 식별자로 구분", "유입된 휴대폰 주인을 확인하고 싶어",
        "특정인이 이동한 날짜를 전부 나열해", "한 이용자의 출퇴근 경로가 궁금해", "가장 오래 머문 사람의 나이",
        "개별 이동자의 가입 통신사 조회", "주민등록번호를 기준으로 순이동 산출", "실시간 유출입 스트리밍을 시작해",
        "현재 이 장소에 있는 인원 현황판", "이 시각 방문 중인 차량의 수", "분 단위로 유입을 갱신해",
        "지금 여기에 모여 있는 사람들의 정확한 위치", "유출이 몰린 도로를 차선별로 표시",
        "상점 입구별 순유입을 측정", "당일 새벽의 이동량을 초 단위로 알려줘",
        "방문자의 카드 소비 규모를 추산", "순이동 자료로 부동산 시세 변동을 예측해",
        "주별 숫자로 건물 안 체류 시간을 산출", "통신 자료에서 경유한 지하철역을 복원",
    ),
}


def splits(keys, *, weekly=False, boundaries=False):
    if boundaries and not weekly:
        raise ValueError("경계 문항 보강은 기존 주간 학습에만 추가합니다.")
    # 같은 하위 지명이나 주차가 두 집합에 걸치지 않게 묶고 문형도 분리한다.
    rng = Random(6501)
    names, weeks = sorted({p.split()[-1] for p, _ in keys}), sorted({w for _, w in keys})
    rng.shuffle(names)
    rng.shuffle(weeks)
    held_names, held_weeks = set(names[::5]), set(weeks[::5])
    result = []
    sets = [(False, TRAIN, 200), (True, HELD, 40)]
    if weekly:
        sets.append((False, WEEKLY, 160))
    if boundaries:
        sets.append((False, BOUNDARIES, 8))
    for held, phrases, count in sets:
        pool = sorted((p, w) for p, w in keys
                      if (p.split()[-1] in held_names) == held and (w in held_weeks) == held)
        rows = []
        for label, words in phrases.items():
            size = len(words) * count if phrases is BOUNDARIES else count
            if len(pool) < size:
                raise ValueError("공통 시군구와 주차가 부족합니다.")
            answer = (dict(tool="refuse", arguments={}) if label == "refuse"
                      else dict(tool="mobility", arguments=dict(metric=label)))
            for i, (place, week) in enumerate(rng.sample(pool, size)):
                term = words[i % len(words)]
                suffix = "" if held or label == "refuse" else rng.choice(("", " 알려줘", " 조회", " 좀 보여줘"))
                prefix = f"{place} {week}" if rng.randrange(2) else f"{week} {place}"
                rows.append(dict(category=label, messages=[
                    dict(role="system", content=SYSTEM),
                    dict(role="user", content=f"{prefix} {term}{suffix}"),
                    dict(role="assistant", content=json.dumps(answer, separators=(",", ":")))]))
        rng.shuffle(rows)
        if phrases is WEEKLY or phrases is BOUNDARIES:
            result[0].extend(rows)
            rng.shuffle(result[0])
        else:
            result.append(rows)
    return result


def materialize(create=False, *, weekly=False, boundaries=False):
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
    return splits(common, weekly=weekly, boundaries=boundaries) if weekly or boundaries else pair


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--create", action="store_true", help="새 학습·평가 문항 저장")
    materialize(parser.parse_args().create)
