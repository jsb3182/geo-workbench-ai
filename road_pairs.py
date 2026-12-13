"""국가교통정보센터 ITS 표준노드링크 또는 사용자가 확보한 KTDB의 방향별 노드 번호를 표본 추출한다."""
import argparse
import csv
import io
import json
import os
from pathlib import Path
from random import Random
import re
from struct import unpack_from
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, ZipFile

from generate import DATA, ROOT, SYSTEM

SOURCE = "https://www.its.go.kr/opendata/nodelinkFileSDownload/DF_223/0"
NAMES = {"its": "its-20261201-pairs.jsonl", "ktdb": "ktdb-pairs.jsonl"}


def local_archive(folder, sizes=(168648557, 340404616)):
    """고정 버전의 DBF 두 개만 메모리에서 묶는다. 도형은 포함하지 않는다."""
    buf = io.BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED, compresslevel=1) as z:
        for name, size in zip(("MOCT_NODE.dbf", "MOCT_LINK.dbf"), sizes, strict=True):
            path = folder / name
            if path.resolve() != path or path.stat().st_size != size:
                raise ValueError("표준노드링크 원본 확인 필요")
            z.write(path, name)
    return buf.getvalue()


def its_archive():
    folder = ROOT / "[2026-12-01]NODELINKDATA"
    if folder.is_dir():
        return local_archive(folder)
    # 국가교통정보센터 2026-12-01 전국 표준노드링크. 원본은 메모리에서만 읽는다.
    req = Request(SOURCE, headers={"Referer": "https://www.its.go.kr/nodelink/nodelinkRef"})
    with urlopen(req, timeout=180) as response:
        archive = response.read(259967681)
    if len(archive) != 259967680:
        raise ValueError("공개 자료 버전과 크기를 다시 확인하세요.")
    return archive


def its_pairs():
    with ZipFile(io.BytesIO(its_archive())) as z:
        if z.getinfo("MOCT_LINK.dbf").file_size != 340404616:
            raise ValueError("표준노드링크 형식이 변경되었습니다.")
        with z.open("MOCT_LINK.dbf") as dbf:
            count, header, width = unpack_from("<IHH", dbf.read(32), 4)
            fields = dbf.read(header - 32)
            if width != 215 or fields[32:38] != b"F_NODE" or fields[64:70] != b"T_NODE":
                raise ValueError("필드 정의 확인 필요")
            for i in range(count):
                row = dbf.read(width)
                if row[:1] == b" " and i % 113 == 0:
                    yield row[11:21].decode("ascii").strip(), row[21:31].decode("ascii").strip()


def ktdb_pairs(path):
    with path.open(encoding="utf-8-sig", newline="") as src:
        for record in csv.DictReader(src):
            row = {k.lower().strip(): v.strip() for k, v in record.items()}
            if row.get("type") != "999" and "c" in row.get("modes", "c").lower():
                yield row["i"], row["j"]


def samples(pairs):
    choices = list(pairs)
    Random(3182).shuffle(choices)
    seen, selected = set(), []
    for a, b in choices:
        if a == b or a in seen or b in seen or not all(re.fullmatch(r"[0-9]{1,15}", s) for s in (a, b)):
            continue
        seen.update([a, b])
        selected.append((a, b))
        if len(selected) == 360:
            return selected
    raise ValueError("서로 겹치지 않는 방향별 노드 쌍이 360개 필요합니다.")


def training_rows(pairs):
    if len(pairs) != 360 or len({n for pair in pairs for n in pair}) != 720:
        raise ValueError("학습과 평가 노드가 중복됩니다.")
    train = ("노드 {}에서 노드 {}까지 링크 길이 합이 최소인 경로", "노드 {}에서 노드 {}까지 최단 경로",
             "{}에서 {}까지 최단거리 알려줘", "출발 노드 {} 도착 노드 {} 최단거리", "{} → {}",
             "{}번 노드에서 {}번 노드까지 최단 경로")
    test = ("노드 {}에서 노드 {}까지 제일 짧은 길 알려줘", "{}에서 {}까지 링크 거리 계산해줘",
            "{}번 노드에서 {}번 노드까지 몇 km야?")
    rows = []
    for index, (a, b) in enumerate(pairs):
        if not all(isinstance(n, str) and re.fullmatch(r"[0-9]{1,15}", n) for n in (a, b)):
            raise ValueError("숫자 노드 ID만 허용합니다.")
        forms = train if index < 300 else test
        query = forms[index % len(forms)].format(a, b)
        answer = dict(tool="shortest_path", arguments=dict(origin=a, destination=b))
        rows.append(dict(category="link_nodes", messages=[
            dict(role="system", content=SYSTEM), dict(role="user", content=query),
            dict(role="assistant", content=json.dumps(answer, ensure_ascii=False))]))
    return rows[:300], rows[300:]


def dataset(source):
    path = DATA / NAMES[source]
    if os.environ.get("HF_HOME") != str(ROOT / "cache") or path.resolve() != path or not DATA.is_dir():
        raise ValueError("데이터 폴더 초기화 필요")
    return path


def load_pairs(source):
    with dataset(source).open(encoding="utf-8") as src:
        return training_rows([json.loads(line)["nodes"] for line in src])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ktdb", type=Path, help="학습 권한이 있는 KTDB의 I,J 열이 있는 UTF-8 CSV")
    args = parser.parse_args()
    source = "ktdb" if args.ktdb else "its"
    output = dataset(source)
    if not output.exists():
        selected = samples(ktdb_pairs(args.ktdb) if args.ktdb else its_pairs())
        training_rows(selected)
        with output.open("x", encoding="utf-8", newline="\n") as out:
            for pair in selected:
                out.write(json.dumps(dict(nodes=pair)) + "\n")
    print(source, "노드 쌍 학습·평가", [len(group) for group in load_pairs(source)])
