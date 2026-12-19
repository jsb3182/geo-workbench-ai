"""공식 형식의 가상 엑셀로 수치와 보안 경계를 검사한다."""
import unittest
from io import BytesIO
from zipfile import ZipFile

from mobility_data import read_rows


def workbook(values=(20, 30, 50), name="가온구", repeat=False, formula="", extra=""):
    contents = BytesIO()
    labels = ["시도", "시군구", "주차구분", "관내", "관외", "합계", "가상도", name, "2026.01.1주차"]
    rows = ""
    for n in range(1, 4 if repeat else 3):
        row = ""
        for i, col in enumerate("ABCDEF"):
            kind = ' t="s"' if n == 1 or i < 3 else ""
            v = i if n == 1 else i+6 if i < 3 else values[i-3]
            row += f'<c r="{col}{n}"{kind}>{formula}<v>{v}</v></c>'
        rows += f'<row r="{n}">{row}</row>'
    with ZipFile(contents, "w") as z:
        z.writestr("xl/sharedStrings.xml", extra + "<sst>" + "".join(
            f"<si><t>{v}</t></si>" for v in labels) + "</sst>")
        z.writestr("xl/worksheets/sheet4.xml", f"<worksheet><sheetData>{rows}</sheetData></worksheet>")
    contents.seek(0)
    return contents


class MobilityDataTest(unittest.TestCase):
    def test_read(self):
        self.assertEqual(list(read_rows(workbook())), [
            ("가상도", "가온구", "2026.01.1주차", 20, 30, 50)])

    def test_invalid(self):
        for kwargs in (dict(values=(1, 2, 4)), dict(values=(-1, 2, 1)), dict(name="=CMD"),
                       dict(repeat=True), dict(formula="<f>2</f>"), dict(extra="<!DOCTYPE sst>")):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                list(read_rows(workbook(**kwargs)))
