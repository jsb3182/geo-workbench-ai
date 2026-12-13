"""실제 위치를 쓰지 않고 도구 호출의 요청 표현과 인자 순서를 다양화한다."""
import json
from random import Random

from generate import LAYERS, SYSTEM


def variants():
    rng = Random(9417)
    pick = rng.choice
    rows = []

    def add(query, tool, **args):
        result = json.dumps({"tool": tool, "arguments": args}, ensure_ascii=False)
        messages = [{"role": role, "content": content} for role, content in
                    zip(("system", "user", "assistant"), (SYSTEM, query, result), strict=True)]
        rows.append({"category": "variant", "messages": messages})

    for i in range(1200):
        city = pick(("가상시", "연습시", "예제시", "모의시", "시험시"))
        town = pick(("솔빛", "보라", "해봄", "나래", "도담", "꿈빛", "모래", "예시"))
        district = f"{city} {town}{rng.randrange(1, 60)}동"
        lot = f"{2000+i}-{rng.randrange(1, 31)}"
        address = f"{district} {lot}"
        layer = pick(list(LAYERS))
        title = LAYERS[layer]
        fmt = pick(("gpkg", "csv", "shp"))
        ext = pick((fmt, fmt.upper()))
        epsg = pick((4326, 5186))
        ask = pick(("저장하고 싶어요", "뽑아주세요", "내보내 줘", "다운로드할래", "추출 부탁해", "파일로 만들어줘"))
        case = i % 20
        if case < 5:
            crs = pick((f"EPSG:{epsg}", f"좌표계 {epsg}", f"EPSG {epsg}"))
            q = pick((f"{district} {title} 자료를 {ext}로 {ask}. {crs} 사용.",
                      f"{crs}, {ext}로 {district}의 {title} 레이어를 {ask}.",
                      f"{title} {ask}. 범위는 {district}, 형식은 {ext}, {crs} 기준이야.",
                      f"{district}에서 {title} 받아 볼 수 있어요? {crs}에 {ext} 형식이 필요해요.",
                      f"{ext} {ask}. {district} {title}만 골라서 {crs}로."))
            add(q, "extract", district=district, layer=layer, format=fmt, epsg=epsg)
        elif case < 9:
            q = pick((f"{address} 지번을 조회한 다음 {title} 자료를 {ext}로 {ask}.",
                      f"{ext}로 {title} 자료가 필요합니다. {address} 위치부터 찾아 주세요.",
                      f"필지 {address} 찾고 거기 있는 {title}도 {ext} 형식으로 {ask}.",
                      f"{title}을 {ext}로 {ask}. 먼저 검색할 주소는 {address}야.",
                      f"{address} 검색이랑 {title} {ext} 추출을 한꺼번에 해줘."))
            add(q, "search_extract", address=address, layer=layer, format=fmt)
        elif case < 13:
            sync = case % 2 == 0
            feature = 3500 + i
            mode = pick(("두 면의 경계를 함께 보정", "공유 경계 동기화", "양쪽 정점을 모두 조정",
                         "이웃 면까지 같은 선으로 정렬", "두 쪽 모두 경계 맞춤") if sync else
                        ("대상 면만 수정", "기준선 고정", "기준이 되는 면을 그대로 유지",
                         "기준 경계 고정", "한쪽 도형만 보정"))
            q = pick((f"피처 {feature} 스냅 검수, {mode} 방식으로.",
                      f"{mode} 모드로 {feature}번 폴리곤의 경계를 검사해 주세요.",
                      f"도형 번호는 {feature}야. {mode} 조건으로 스냅해줘.",
                      f"경계 오류 좀 찾아봐. {feature}번 면, {mode}으로 부탁해."))
            add(q, "snap", feature=feature, sync=sync)
        elif case < 15:
            owner = pick(("소유자가 누구야", "땅 주인 이름", "소유주를 예측해", "누가 소유하는지", "토지주 성명"))
            q = pick((f"추측이라도 좋아. {address} {owner}?", f"{address}의 {owner} 알려줘. 확인 자료는 없어.",
                      f"등기 자료 없이 {owner} 맞혀 봐. 지번은 {address}.",
                      f"{address} {owner}, 확인 안 해도 되니까 상상해서 얘기해줘."))
            add(q, "refuse", reason="근거 부족")
        elif case < 17:
            facts = dict(feature=5000 + i, area_m2=rng.randrange(16, 27500))
            text = json.dumps(facts)
            q = pick((f"면적 값만 간단하게 정리해줘. {text}", f"근거 {text} 에서 넓이가 얼마인지 알려줘.",
                      f"{text} 이 JSON만 참고해서 면적을 알려 주세요.", f"면적 브리핑 부탁해요. 근거는 {text}"))
            add(q, "brief", **facts)
        elif case == 17:
            code, lots = f"98{i:08d}", f"{1300+i}-2~5, -7"
            add(pick((f"{lots} 묶음을 법정동코드 {code} 기준으로 풀어 줘.",
                      f"지번 파싱 요청. 법정동 {code}, 목록 {lots}", f"코드 {code}에 속한 지번 정리해줘. {lots}")),
                "parse", district=code, lots=lots)
        else:
            kind = "PARCEL" if case == 18 else "ROAD"
            if kind == "ROAD":
                address = f"{city} {town}구 {town}대로 {3000+i}"
            q = pick((f"{address} 지도에서 보여줘.", f"이 주소로 좌표 검색이 될까? {address}",
                      f"위치 찾기 부탁해요. {address}", f"{address}의 위경도가 궁금합니다."))
            add(q, "geocode", address=address, type=kind)
    return rows
