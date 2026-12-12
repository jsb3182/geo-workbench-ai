"""주소 음성 자료 대신 가상 전사만 사용한다."""
import io
import json
import unittest
import zipfile

import aihub


class LabelTests(unittest.TestCase):
    def test_transcript(self):
        source = {"Info": {"region": "가상시"}, "speakers": [{"gender": "비공개"}],
                  "dialogs": [{"speakerID": "01", "textOrigin": "가상역 근처야.",
                               "ex_add": "가상역", "originAddress": "가상시 예시동"},
                              {"speakerID": "02", "text": "알겠어."}]}
        record = aihub.normalize(source, "train")
        self.assertEqual(record["turns"][0]["expression"], "가상역")
        self.assertEqual(record["turns"][0]["address"], "가상시 예시동")
        self.assertEqual(record["turns"][1]["text"], "알겠어.")
        self.assertNotIn("speaker", str(record))
        self.assertNotIn("비공개", str(record))

    def test_synonym(self):
        data = {"Info": {"addresstext": "가상역"}, "synonyms": ["예시역", "시험역"]}
        self.assertEqual(aihub.normalize(data, "synonyms")["term"], "가상역")
        with self.assertRaises(ValueError):
            aihub.normalize(data, "train")

    def test_json_only(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            archive.writestr("가상/라벨.json", json.dumps({"dialogs": [{"text": "가상 질문"}]}))
            archive.writestr("음성.wav", b"")
        with zipfile.ZipFile(buf) as archive:
            self.assertEqual(len(list(aihub.labels(archive, "validation"))), 1)

    def test_parts(self):
        self.assertEqual(aihub.part("TL_01.수도권_경기도.zip"), "train")
        self.assertEqual(aihub.part("VL_01.수도권_서울특별시;.zip"), "validation")
        self.assertEqual(aihub.part("주소_동의어_데이터.zip"), "synonyms")
        self.assertIsNone(aihub.part("TS_01.수도권_경기도.zip"))
