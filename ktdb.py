"""국가교통DB 전국 지역간 도로망에서 좌표 없는 경로 학습·검증 자료를 만든다."""
import argparse
from decimal import Decimal
from hashlib import sha256
from heapq import heappop, heappush
import json
import os
from pathlib import Path
from random import Random
import re
from zipfile import ZipFile

from generate import DATA, ROOT, SYSTEM

SOURCE = "국가교통DB(KTDB) 2025년 배포 (도로)전국 지역간 네트워크(2024-2035)"
FILE = DATA / "ktdb-trnt-ro-00-2024.jsonl"


def parse_emme(text):
    """방향을 보존하고 자동차가 다니는 실도로만 채택한다."""
    nodes, centroids, graph = set(), set(), {}
    section = None
    for index, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line[0].lower() == "c":
            continue
        if line.lower().startswith("t "):
            section = line.lower().split()[1]
            continue
        if section not in {"nodes", "links"}:
            continue
        if not re.match(r"^a\*?\s*\d", line, re.I):
            raise ValueError(f"{index}행에 전체망 추가 자료 이외의 레코드가 있습니다.")
        fields = re.sub(r"^a\*?\s*", "", line, flags=re.I).split()
        if section == "nodes":
            n = fields[0]
            if not n.isdecimal() or n in nodes:
                raise ValueError(f"{index}행의 노드 번호 중복 또는 형식 오류")
            nodes.add(n)
            if line.startswith(("a*", "A*")):
                centroids.add(n)
            continue
        if len(fields) < 5:
            raise ValueError(f"{index}행의 링크 필드 부족")
        a, b, km, modes, kind = fields[:5]
        if a not in nodes or b not in nodes:
            raise ValueError(f"{index}행의 노드 없음")
        if "c" not in modes.lower() or kind == "999" or a in centroids or b in centroids:
            continue
        if not re.fullmatch(r"(?:\d+\.?\d*|\.\d+)", km):
            raise ValueError(f"{index}행의 링크 길이 형식 오류")
        meters = Decimal(km) * 1000
        if not 0 < meters <= 10_000_000 or meters != int(meters):
            raise ValueError(f"{index}행의 링크 길이를 미터 정수로 변환할 수 없습니다.")
        edges = graph.setdefault(a, {})
        edges[b] = min(int(meters), edges.get(b, int(meters)))
        graph.setdefault(b, {})
    if not graph:
        raise ValueError("도로망의 t nodes, t links 영역을 확인하세요.")
    return graph


def shortest(graph, start, end=None, *, limit=None):
    """양의 가중치만 사용한다. 표본 수집 때만 가까운 여러 후보를 반환한다."""
    if start not in graph or (limit is None and end not in graph):
        raise ValueError("해당 번호의 도로 노드가 없습니다.")
    queue, best, prev, routes = [(0, start)], {start: 0}, {}, []
    while queue:
        d, n = heappop(queue)
        if d != best[n]:
            continue
        if n == end or limit:
            path = [n]
            while path[-1] != start:
                path.append(prev[path[-1]])
            path.reverse()
            if n == end:
                return d, path
            if 3 <= len(path) <= 12:
                routes.append({"path": path, "meters": d})
            if len(best) >= limit:
                break
        for dest, length in graph[n].items():
            if d + length < best.get(dest, float("inf")):
                best[dest], prev[dest] = d + length, n
                heappush(queue, (d + length, dest))
    if limit:
        return routes
    raise ValueError("해당 방향으로 연결된 경로가 없습니다.")


def split_routes(graph, train_count=600, eval_count=100):
    rng = Random(3182)
    starts = sorted(graph)
    rng.shuffle(starts)
    selected, used = [], set()
    for start in starts:
        if start in used:
            continue
        options = [r for r in shortest(graph, start, limit=50) if used.isdisjoint(r["path"])]
        if not options:
            continue
        row = rng.choice(options)
        used.update(row["path"])
        selected.append(row)
        if len(selected) == train_count + eval_count:
            return selected[:train_count], selected[train_count:]
    raise ValueError("서로 겹치지 않는 다중 링크 경로가 부족합니다.")


def route_questions(routes, held):
    train = ("KTDB 도로망에서 {}에서 {}까지 최단거리를 계산해줘", "{}번 노드에서 {}번 노드까지 도로 길이",
             "기점 {} 종점 {} 최단경로", "국가교통DB에서 {}부터 {}까지 제일 짧은 길",
             "{}에서 {}까지 몇 km야?", "출발 노드 {} 도착 노드 {} 최단거리 구해 줘",
             "{} → {}", "노드 {}에서 노드 {}까지 최단 경로")
    test = ("KTDB에서 {}에서 {}까지 도로로 얼마나 멀어?", "노드 {}에서 {}까지 가장 짧은 길 찾아줘",
            "{}번 노드에서 {}번 노드까지 도로로 몇 km야?", "출발 {} 도착 {} 도로 최단거리")
    forms = test if held else train
    rows = []
    for i, row in enumerate(routes):
        start, end = row["path"][0], row["path"][-1]
        args = dict(origin=start, destination=end)
        query = forms[i % len(forms)].format(start, end)
        rows.append(dict(category="ktdb_route", messages=[
            dict(role="system", content=SYSTEM), dict(role="user", content=query),
            dict(role="assistant", content=json.dumps(dict(tool="shortest_path", arguments=args)))]))
    return rows


def check_data():
    if os.environ.get("HF_HOME") != str(ROOT / "cache") or FILE.resolve() != FILE:
        raise ValueError("데이터 전용 폴더 확인 필요")


def save_network(graph, digest):
    check_data()
    train, test = split_routes(graph)
    with FILE.open("x", encoding="utf-8", newline="\n") as out:
        def write(obj):
            out.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
        write(dict(source=SOURCE, year=2024, sha256=digest, nodes=len(graph),
                   links=sum(map(len, graph.values()))))
        for node, edges in graph.items():
            write({"node": node, "out": edges})
        for split, rows in [("train", train), ("eval", test)]:
            for row in rows:
                write(dict(split=split, **row))


def read_network():
    check_data()
    graph, train, test = {}, [], []
    with FILE.open(encoding="utf-8") as src:
        meta = json.loads(next(src))
        if meta["source"] != SOURCE or meta["year"] != 2024:
            raise ValueError("KTDB 기준연도 오류")
        for line in src:
            row = json.loads(line)
            if "node" in row:
                graph[row["node"]] = row["out"]
            else:
                {"train": train, "eval": test}[row.pop("split")].append(row)
    if len(graph) != meta["nodes"] or sum(map(len, graph.values())) != meta["links"]:
        raise ValueError("저장된 노드·링크 수 불일치")
    if any(b not in graph or type(d) is not int or d <= 0 for adj in graph.values() for b, d in adj.items()):
        raise ValueError("잘못된 도로 링크")
    if (train, test) != split_routes(graph):
        raise ValueError("다중 링크 경로 재검증 실패")
    return graph, train, test


def load_training():
    _, train, test = read_network()
    return route_questions(train, False), route_questions(test, True)


def validate_network():
    import networkx as nx
    graph, train, test = read_network()
    oracle = nx.DiGraph()
    oracle.add_weighted_edges_from((a, b, w) for a, edges in graph.items() for b, w in edges.items())
    for row in test:
        path = row["path"]
        if nx.dijkstra_path_length(oracle, path[0], path[-1]) != row["meters"]:
            raise ValueError("NetworkX와 불일치")
    print("KTDB 기준망", len(graph), sum(map(len, graph.values())),
          "학습", len(train), "최단거리 교차검증", len(test))


def baseline_bytes(archive, member, original=None):
    """상위 폴더에는 장래망에도 2024가 들어가므로 내부 파일명을 별도로 확인한다."""
    info = archive.getinfo(member)
    if Path(member).name != "2024_JUNKUK_도로.in" or not 0 < info.file_size <= 256 * 1024 * 1024:
        raise ValueError("2024년 기준 도로망 파일을 선택하세요.")
    data = archive.read(info)
    if original is None:
        return data
    if original.stat().st_size != len(data) or original.read_bytes() != data:
        raise ValueError("압축 해제된 파일과 KTDB 원본이 다릅니다.")
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, help="국가교통DB 공식 신청 자료")
    parser.add_argument("--member", help="2024년 기준 도로망의 정확한 ZIP 내부 경로")
    parser.add_argument("--original", type=Path, help="공식 ZIP과 대조할 압축 해제본")
    args = parser.parse_args()
    if args.original and not (args.archive and args.member):
        parser.error("--original에는 --archive와 --member가 필요합니다.")
    check_data()
    if args.archive:
        with ZipFile(args.archive) as archive:
            if not args.member:
                for m in archive.infolist()[:100]:
                    if not m.is_dir():
                        print(m.filename, m.file_size)
                return
            data = baseline_bytes(archive, args.member, args.original)
        digest = sha256(data).hexdigest()
        graph = parse_emme(data.decode("cp949"))
        if FILE.exists():
            with FILE.open(encoding="utf-8") as src:
                if json.loads(next(src))["sha256"] != digest or read_network()[0] != graph:
                    raise ValueError("기존 학습망과 원본이 다릅니다. 기존 파일은 유지합니다.")
        else:
            save_network(graph, digest)
    validate_network()


if __name__ == "__main__":
    main()
