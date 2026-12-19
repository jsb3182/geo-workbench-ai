"""로컬 전용 통신 모바일 이동량 시군구 표. 엑셀 수식이나 외부 연결을 실행하지 않는다."""
from io import BytesIO
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from generate import ROOT

HEADER = ("시도", "시군구", "주차구분", "관내", "관외", "합계")


def workbooks():
    files = []
    for direction in ("유입", "유출"):
        found = list(ROOT.glob(f"{direction})*인구이동량*시군구*.xlsx"))
        if len(found) != 1 or not found[0].is_file() or found[0].resolve().parent != ROOT:
            raise ValueError(f"데이터 루트에 원본 {direction} 시군구 엑셀 한 개가 필요합니다.")
        files.append(found[0])
    return tuple(files)


def _part(z, name, limit):
    parts = [p for p in z.infolist() if p.filename == name]
    if len(parts) != 1 or parts[0].file_size > limit:
        raise ValueError("엑셀 구성 또는 크기 초과")
    data = z.read(parts[0])
    if b"\0" in data or b"<!" in data:
        raise ValueError("특수 XML 선언을 사용할 수 없습니다.")
    data.decode("utf-8")
    return data


def read_rows(source):
    with ZipFile(source) as z:
        if len(z.infolist()) > 128:
            raise ValueError("비정상 엑셀 구성")
        strings = ET.fromstring(_part(z, "xl/sharedStrings.xml", 1 << 20))
        labels = ["".join(s.itertext()).strip() for s in strings.findall("{*}si")]
        data = _part(z, "xl/worksheets/sheet4.xml", 56 << 20)
    seen = set()
    number = 0
    for _, row in ET.iterparse(BytesIO(data)):
        if row.tag.split("}")[-1] != "row":
            continue
        number += 1
        if number > 150001 or len(row) != 6 or row.get("r") != str(number):
            raise ValueError("시군구 표의 행 구성을 확인하세요.")
        fields = []
        for i, (letter, cell) in enumerate(zip("ABCDEF", row)):
            raw = cell.findtext("{*}v") or ""
            if (cell.get("r") != f"{letter}{number}" or len(cell) != 1
                    or not re.fullmatch("[0-9]{1,9}", raw)):
                raise ValueError("빈 칸·수식·잘못된 값이 있습니다.")
            value = int(raw)
            if number == 1 or i < 3:
                if cell.get("t") != "s" or value >= len(labels):
                    raise ValueError("문자열 참조 오류")
                value = labels[value]
            elif cell.get("t", "n") != "n":
                raise ValueError("이동량은 숫자여야 합니다.")
            fields.append(value)
        row.clear()
        if number == 1:
            if tuple(fields) != HEADER:
                raise ValueError("시군구 표의 열 제목 오류")
            continue
        area, city, week, inside, outside, total = fields
        key = area, city, week
        if (not all(re.fullmatch(r"[가-힣]+(?: [가-힣]+)?", x) and len(x) <= 24 for x in key[:2])
                or not re.fullmatch(r"20[0-9]{2}\.(?:0[1-9]|1[0-2])\.[1-5]주차", week)
                or inside + outside != total or key in seen):
            raise ValueError(f"시군구·주차·합계·중복 확인 필요 ({number}행)")
        seen.add(key)
        yield (*key, inside, outside, total)
    if not seen:
        raise ValueError("시군구 자료가 없습니다.")
