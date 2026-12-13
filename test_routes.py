"""학습·평가 분리와 경로 요청의 입출력 계약."""
import json
import unittest

from route_samples import route_rows


class RouteSamplesTest(unittest.TestCase):
    def test_route_samples(self):
        train, test = route_rows(), route_rows(evaluation=True)
        self.assertEqual((len(train), len(test)), (480, 60))
        prompts = set()
        groups = []
        for rows in (train, test):
            endpoints = set()
            for row in rows:
                messages = row["messages"]
                text = messages[1]["content"]
                self.assertNotIn(text, prompts)
                prompts.add(text)
                answer = json.loads(messages[2]["content"])
                if row["category"] == "route":
                    self.assertEqual(answer["tool"], "shortest_path")
                    args = answer["arguments"]
                    self.assertEqual(set(args), {"origin", "destination"})
                    self.assertLess(text.index(args["origin"]), text.index(args["destination"]))
                    endpoints.update(args.values())
                else:
                    self.assertEqual(answer["tool"], "refuse")
            groups.append(endpoints)
        self.assertFalse(groups[0] & groups[1])
