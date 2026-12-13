"""로컬 KTDB 질의 전용. 응답에 전체 도로망이나 좌표는 넣지 않는다."""
from ktdb import read_network, shortest
from ktdb_report import load_report, lookup


class KTDBChat:
    def __init__(self, rows, graph, example=""):
        self.rows = rows
        self.graph = graph
        self.example = example

    @classmethod
    def load(cls, national):
        rows = load_report()
        if not national:
            return cls(rows, {})
        graph, _, test = read_network()
        path = test[0]["path"]
        return cls(rows, graph, f'{path[0]}에서 {path[-1]}까지 최단거리 알려줘')

    def info(self):
        first = self.rows[0]
        regions = [[r["origin"], r["destination"]] for r in self.rows]
        return dict(areas=len(self.rows), regions=regions, nodes=len(self.graph), links=sum(map(len, self.graph.values())),
                    example=self.example, report=f'{first["origin"]}에서 {first["destination"]}까지 최단거리 알려줘')

    def answer(self, pair):
        a, b = pair["origin"], pair["destination"]
        if a.isdecimal() and b.isdecimal():
            meters, path = shortest(self.graph, a, b)
            steps = [dict(id=x + " → " + y, to=y, name=y, meters=self.graph[x][y])
                     for x, y in zip(path, path[1:])]
            return dict(**pair, meters=meters, start=dict(id=a, name=a), end=dict(id=b, name=b), steps=steps)
        row = lookup(self.rows, a, b)
        if not row:
            raise ValueError("표에 해당 방향 구간이 없습니다.")
        return dict(**pair, meters=row["meters"], previous=row["previous"], table=row["table"],
                    regionStart=row["origin"], regionEnd=row["destination"], steps=[])
