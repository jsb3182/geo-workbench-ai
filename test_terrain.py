"""지형 명령 예문의 분할과 계산값을 만들지 않는 응답 계약을 검사한다."""
import json
import unittest
from collections import Counter
from terrain_samples import splits, parse
from terrain_check import extra


class TerrainTest(unittest.TestCase):
    def test_examples(self):
        train, held = splits()
        self.assertEqual(len(extra()), 25)
        self.assertEqual((len(train), len(held)), (1000, 100))
        self.assertEqual((train, held), splits())
        self.assertEqual(Counter(x['category'] for x in held),
                         dict(elevation=20, slope=20, profile=20, climb=20, refuse=20))
        questions = set()
        for row in train + held:
            _, query, answer = row['messages']
            self.assertNotRegex(query['content'] + answer['content'], r'\d')
            self.assertNotIn(query['content'], questions)
            questions.add(query['content'])
            self.assertEqual(parse(answer['content']), row['category'])

    def test_unknown_and_extra_arguments(self):
        for raw in ('', 'null', '[]', '워딩', 'null{}',
                    json.dumps(dict(tool='terrain', arguments=dict(mode='download'))),
                    json.dumps(dict(tool='terrain', arguments=dict(mode='slope', lat=35))),
                    json.dumps(dict(tool='terrain', arguments=dict(mode='profile'), more=1))):
            self.assertIsNone(parse(raw))
