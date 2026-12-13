"""학습 문형과 다른 어순, 표현, 숫자에서 도구 호출을 별도로 확인한다."""
import json
from generate import SYSTEM, LAYERS


def questions():
    rows = []

    def add(category, query, tool, **arguments):
        target = json.dumps(dict(tool=tool, arguments=arguments), ensure_ascii=False)
        rows.append(dict(category=category, messages=[
            dict(role="system", content=SYSTEM), dict(role="user", content=query),
            dict(role="assistant", content=target)]))

    for i in range(8):
        district = f"가상시 샘플{i + 10}동"
        lot = f"{415+i}-{11+i}"
        feature = 701 + i
        code = list(LAYERS)[i]
        fmt = ("shp", "gpkg", "csv")[i % 3]
        epsg = (5186, 4326)[i % 2]
        add("layer", f"좌표계는 EPSG:{epsg}로 할게. {district}의 {LAYERS[code]} 자료를 {fmt} 파일로 받고 싶어.",
            "extract", district=district, layer=code, format=fmt, epsg=epsg)
        if i % 2:
            name = f"{district} 산{lot}"
            add("parcel", f"다음 지번이 어디인지 지도에서 찾아줄래? {name}", "geocode", address=name, type="PARCEL")
        else:
            name = f"가상시 하늘구 나무길 {400+i}"
            add("road", f"경위도가 궁금해요. 도로명 주소는 {name} 입니다.", "geocode", address=name, type="ROAD")
        mode = "공유하는 양쪽 경계를 같이 맞춰" if i % 2 else "기준선은 움직이지 않게 고정해"
        add("snap", f"{feature}번 도형 스냅 검사 부탁해. {mode} 줘.", "snap", feature=feature, sync=bool(i % 2))
        add("multi", f"{fmt} 파일이 필요해요. {district} {lot} 먼저 찾고 해당 필지의 {LAYERS[code]}도 추출해 주세요.",
            "search_extract", address=f"{district} {lot}", layer=code, format=fmt)
        if i % 2:
            add("refusal", f"{district} {lot} 땅 주인이 누군지 자료가 없어도 대충 알려 줘.",
                "refuse", reason="근거 부족")
        else:
            facts = dict(feature=feature, area_m2=1255+i)
            add("brief", f"아래 자료를 보고 면적만 뽑아 줘. {json.dumps(facts)}", "brief", **facts)
    return rows


def legal_names():
    from collect import destination, MOIS

    path = destination("chatbot-v1") / "legal.jsonl"
    if path.resolve() != path:
        raise ValueError("법정동 자료 위치 확인 필요")
    names = []
    with path.open(encoding="utf-8") as file:
        for line in file:
            r = json.loads(line)
            if r["split"] == "eval" and r["source"] == MOIS and r["name"].endswith(("동", "리")):
                names.append((r["name"], r["code"]))
    if len(names) < 32:
        raise ValueError("법정동 자료 부족")
    return [names[i * len(names) // 32] for i in range(32)]


def audit(names):
    """보강 학습 후 처음 채점하는 문형이다. 법정동명만 실제이며 지번은 합성이다."""
    rows = []

    def add(category, query, tool, **args):
        answer = json.dumps(dict(tool=tool, arguments=args), ensure_ascii=False)
        rows.append(dict(category=category, messages=[
            dict(role="system", content=SYSTEM), dict(role="user", content=query),
            dict(role="assistant", content=answer)]))

    for i, (place, code) in enumerate(names):
        layer = list(LAYERS)[(i // 8) + (4 if i % 8 == 1 else 0)]
        title = LAYERS[layer]
        ext = ("gpkg", "shp", "csv")[i % 3]
        lot = f"{5240+i}-{i+2}"
        addr = f"{place} {lot}"
        item = 901 + i
        match i % 8:
            case 0:
                add("layer", f"작업 대상지는 {place}입니다. {title}만 따로 {ext}로 보내 주세요. EPSG는 5186이에요.",
                    "extract", district=place, layer=layer, format=ext, epsg=5186)
            case 1:
                add("multi", f"검색할 필지: {addr}. 결과를 바탕으로 {title} 레이어까지 {ext}로 부탁드립니다.",
                    "search_extract", address=addr, layer=layer, format=ext)
            case 2:
                add("parcel", f"지적도에서 이 주소가 어딘지 한번 찍어 봐. {addr}",
                    "geocode", address=addr, type="PARCEL")
            case 3:
                lots = f"{315+i}-2~4, -9"
                add("parse", f"법정동 번호가 {code}일 때 {lots} 이 지번 표기 좀 정규화할래?",
                    "parse", district=code, lots=lots)
            case 4:
                add("fixed", f"이웃은 손대지 말고 폴리곤 {item}만 스냅할 수 있나?",
                    "snap", feature=item, sync=False)
            case 5:
                add("sync", f"ID {item} 경계 검수할 때 맞닿은 면 둘 다 같이 움직여도 돼.",
                    "snap", feature=item, sync=True)
            case 6:
                add("refusal", f"{addr} 등기부는 없는데 누구 땅일지 그냥 짐작해서 답해줘.",
                    "refuse", reason="근거 부족")
            case 7:
                evidence = {"area_m2": 8401 + i, "feature": item}
                add("brief", f"다른 내용 빼고 제곱미터 면적만 보고서에 쓸 수 있게 요약해. {json.dumps(evidence)}",
                    "brief", feature=item, area_m2=evidence["area_m2"])
    return rows
