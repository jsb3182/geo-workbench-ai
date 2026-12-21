"""부지 의도 학습 문항의 독립성 및 출력 경계를 검사한다."""
import unittest

from site_eval_cases import NEW, ORIGINAL, RECONSTRUCTED, cases
from site_samples import splits, canonical, LABELS, parse_label


class SiteTest(unittest.TestCase):
    def test_disjoint(self):
        training, evaluation = splits()
        self.assertGreaterEqual(len(training), 450)
        self.assertEqual(len(evaluation), len(cases(NEW)))
        self.assertEqual(set(r['category'] for r in training), set(LABELS))
        questions = [canonical(r['messages'][1]['content']) for r in training + evaluation]
        questions += [canonical(q) for group in (ORIGINAL, RECONSTRUCTED) for q, _ in cases(group)]
        self.assertEqual(len(questions), len(set(questions)))
        for row in training + evaluation:
            self.assertEqual(row['category'], parse_label(row['messages'][2]['content']))
            self.assertEqual([m['role'] for m in row['messages']], ['system', 'user', 'assistant'])

    def test_chat_holdout(self):
        from site_check import CHAT_ONLY, questions
        self.assertEqual(len(questions()), 175)
        self.assertEqual(set(CHAT_ONLY), set(LABELS))
        self.assertEqual(len(cases(CHAT_ONLY)), 36)

    def test_output(self):
        for value in ('', 'C D', '알 수 없음', 'A\nB', 'AA', 'F, 삭제', 'H', 'B.', '{"tool":"A"}'):
            with self.assertRaises(ValueError):
                parse_label(value)
        self.assertEqual(parse_label(" C "), "C")
