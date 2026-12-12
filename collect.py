"""GIS 챗봇용 공개 자료를 메모리에서 선별해 별도의 JSONL 묶음으로 보관한다."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import urllib.parse
import urllib.request
import tempfile
import zipfile

from generate import ROOT, DATA

MOIS = "https://www.code.go.kr/etc/codeFullDown.do"
GEO = "https://download.geonames.org/export/dump/KR.zip"
KEURAL = "https://huggingface.co/datasets/mkd-chanwoo/keural-conversation-ko"
REV = "fcb975654651d55ff1a642455d620045b6d3f741"
PARQUET = f"{KEURAL}/resolve/{REV}/data/train-00000-of-00001.parquet"
PARQUET_SHA = "7e1553de8db9300d04916a2386502f8179fd7d88b7e7a59995d1ffb769533158"
TOPIC = re.compile(
    r"(?<![가-힣])(?:지도(?:[를가에상도]|에서|로|앱)?\b|GIS\b|지번|위도|경도|주소(?:가|는|를|로)?\b)|"
    r"지오코딩|공간정보|공간분석|좌표계?|길\s?찾기|내비게이션|네비게이션|카카오맵|네이버\s?지도|"
    r"도로명|법정동|행정구역|대중교통|지하철역|버스\s?정류장|환승역|도보\s?경로|최단\s?경로|"
    r"등산로|둘레길|교통편|찾아가는\s?길|가는\s?방법|주변\s?관광지|근처에?\s?.{0,10}(?:역|정류장|공원|명소)"
)
PRIVATE = re.compile(
    r"@|https?://|(?:\d[\s.-]*){7,}|(?:이?메일|집|거주지|배송|직장|사이트|IP|웹)\s*주소|"
    r"비밀번호|주민등록|전화번호|계좌번호|우리\s?집|(?:로|길)\s*\d+|\d+\s*동\s*\d+\s*호", re.I
)


def destination(name):
    if (os.name != "nt" or Path(os.getenv("GEO_AI_DATA_ROOT", "")) != ROOT
            or Path(os.getenv("GEO_DATASETS_DIR", "")) != DATA
            or not re.fullmatch(r"[a-z0-9-]+", name)):
        raise ValueError("데이터 초기화 및 저장 경로를 확인하세요.")
    folder = DATA / name
    for path in (ROOT, DATA, folder):
        if path.is_symlink() or path.is_junction() or path.resolve() != path or (path / ".git").exists():
            raise ValueError("데이터 경로에 연결 또는 저장소가 있습니다.")
    if not DATA.is_dir():
        raise ValueError("데이터 드라이브를 연결하세요.")
    return folder


def fetch(url, limit, body=None, expected=None):
    with urllib.request.urlopen(url, data=body, timeout=90) as response:
        if not response.url.startswith("https://"):
            raise ValueError("보안 연결 필요")
        raw = response.read(limit + 1)
    digest = hashlib.sha256(raw).hexdigest()
    if not raw or len(raw) > limit or (expected and digest != expected):
        raise ValueError("수신한 자료의 크기 또는 해시 오류")
    return raw, digest


def member(raw, name, limit):
    with zipfile.ZipFile(io.BytesIO(raw), metadata_encoding="cp949") as archive:
        if archive.namelist().count(name) != 1 or archive.getinfo(name).file_size > limit:
            raise ValueError("압축 자료 규격 오류")
        return archive.read(name)


def messages(*turns):
    return [{"role": ("user", "assistant")[i % 2], "content": s} for i, s in enumerate(turns)]


def group_split(term):
    return "eval" if int(hashlib.sha256(term.encode()).hexdigest(), 16) % 10 == 0 else "train"


def legal_rows(lines):
    active = {}
    for line in lines:
        code, label, status = line.split("\t")
        if status == "폐지":
            continue
        if status != "존재" or not re.fullmatch(r"[0-9]{10}", code) or code in active or not label.strip():
            raise ValueError("법정동코드 원문 오류")
        active[code] = " ".join(label.split())
    if len(active) != len(set(active.values())):
        raise ValueError("전체 주소명 중복")
    counts = Counter(name.split()[-1] for name in active.values())
    asked = set()
    for code, name in sorted(active.items()):
        term = name.split()[-1]
        answer = f"행정안전부 법정동코드 자료에서 {name}의 코드는 {code}입니다."
        if counts[term] > 1 and term not in asked:
            asked.add(term)
            chat = messages(f"{term} 법정동코드 알려줘.", "같은 이름의 지역이 여러 곳입니다. 상위 지역을 포함한 전체 명칭을 알려 주세요.",
                            f"{name} 말이야.", answer)
        elif int(code[-4:]) % 2:
            chat = messages(f"법정동코드 {code}에 해당하는 지역은 어디야?", f"행정안전부 법정동코드 자료에서는 {name}입니다.")
        else:
            chat = messages(f"{name}의 법정동코드가 필요해.", answer)
        yield dict(kind="legal_synthetic", code=code, name=name, split=group_split(term), messages=chat)


def place_rows(lines):
    for line in lines:
        fields = line.split("\t")
        if len(fields) != 19:
            raise ValueError("지명 파일 형식 오류")
        if fields[8] != "KR":
            continue
        names = sorted({s for s in (fields[1], *fields[3].split(",")) if re.fullmatch(r"[가-힣][가-힣0-9 ]{0,59}", s)})
        if names:
            yield dict(kind="place_reference", id=fields[0], names=names, feature=fields[7],
                       updated=fields[18], split="reference")


def relevant(chat):
    if len(chat) not in (2, 4) or not all(
        m["role"] == ("user", "assistant")[i % 2] and 0 < len(m["content"].strip()) <= 1500
        for i, m in enumerate(chat)
    ):
        return False
    text = "\n".join(m["content"] for m in chat)
    return not PRIVATE.search(text) and any(TOPIC.search(m["content"]) for m in chat[::2])


def dialogue_rows(raw):
    import pyarrow.parquet as pq

    table = pq.ParquetFile(io.BytesIO(raw))
    seen = set()
    for batch in table.iter_batches(batch_size=2048, columns=["id", "conversation"]):
        for row in batch.to_pylist():
            chat = json.loads(row["conversation"])
            if not relevant(chat):
                continue
            key = "".join(chat[0]["content"].split())
            if key not in seen:
                seen.add(key)
                yield dict(kind="dialogue_synthetic", id=row["id"], messages=chat, split="review")


WOS = "https://huggingface.co/datasets/klue/klue"
WOS_REV = "349481ec73fff722f88e0453ca05c77a447d967c"
WOS_SHA = {
    "train": "36003fc8ef605306180591e708ace9043b30ec8fbc0c657ed1f01d53cd4a8a01",
    "validation": "f5342b51a1565aa9719adcb02125c8719c6ba8d3dda5be5c948e642db451fbdf",
}
CONTACT = re.compile(r"[\w.+-]+@[\w.-]+|(?:\d[ .()-]*){6,}\d")


def wos_row(row, split):
    chat = []
    for i, turn in enumerate(row["dialogue"]):
        if turn["role"] != ("user", "sys")[i % 2]:
            raise ValueError("대화 순서 오류")
        text = CONTACT.sub("[번호 생략]", turn["text"].strip())
        chat.append({"role": ("user", "assistant")[i % 2], "content": text})
    return dict(kind="wos_dialogue", id=row["guid"], split=split,
                domains=row["domains"], messages=chat)


def wos_rows(raw, split):
    import pyarrow.parquet as pq

    table = pq.ParquetFile(io.BytesIO(raw))
    for batch in table.iter_batches(batch_size=512):
        for row in batch.to_pylist():
            yield wos_row(row, split)


def save(folder, name, rows, source, digest, rights):
    date = datetime.now(timezone(timedelta(hours=9))).date().isoformat()
    with (folder / name).open("x", encoding="utf-8", newline="\n") as out:
        for row in rows:
            record = dict(row, source=source, retrieved=date, sha256=digest, rights=rights)
            out.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")


def collect(folder):
    raw, digest = fetch(MOIS, 5_000_000, urllib.parse.urlencode({"codeseId": "법정동코드"}).encode())
    lines = member(raw, "법정동코드 전체자료.txt", 15_000_000).decode("cp949").splitlines()
    if lines[0] != "법정동코드\t법정동명\t폐지여부":
        raise ValueError("법정동 자료의 형식 변경")
    save(folder, "legal.jsonl", legal_rows(lines[1:]), MOIS, digest, "행정안전부 행정표준코드 법정동코드 전체자료 기반 합성")
    raw, digest = fetch(GEO, 20_000_000)
    lines = member(raw, "KR.txt", 100_000_000).decode("utf-8").splitlines()
    save(folder, "places.jsonl", place_rows(lines), GEO, digest, "GeoNames CC BY 4.0 한국 지명 발췌")
    for split, sha in WOS_SHA.items():
        url = f"{WOS}/resolve/{WOS_REV}/wos/{split}-00000-of-00001.parquet"
        raw, digest = fetch(url, 10_000_000, expected=sha)
        save(folder, f"wos-{split}.jsonl", wos_rows(raw, split), url, digest,
             "KLUE WoS CC BY-SA 4.0 대화 변환 및 연락처 패턴 마스킹")
    raw, digest = fetch(PARQUET, 60_000_000, expected=PARQUET_SHA)
    save(folder, "keural.jsonl", dialogue_rows(raw), PARQUET, digest,
         "mkd-chanwoo/keural-conversation-ko CC BY 4.0 주제 선별 및 형식 변환")


def check(folder):
    ids, chats, groups, counts = set(), set(), {}, Counter()
    for file, minimum in [("legal", 15000), ("places", 30000), ("wos-train", 8000),
                          ("wos-validation", 1000), ("keural", 1)]:
        path = folder / (file + ".jsonl")
        if path.resolve() != path or path.is_symlink():
            raise ValueError("연결된 데이터 파일은 열 수 없습니다.")
        with path.open(encoding="utf-8") as stream:
            for i, line in enumerate(stream, 1):
                row = json.loads(line)
                if not (row["source"].startswith("https://") and row["rights"]
                        and re.fullmatch("[0-9a-f]{64}", row["sha256"])):
                    raise ValueError(f"{file} {i}번 출처 누락")
                split = row["split"]
                counts[file] += 1
                if file == "legal":
                    key = row["code"]
                    if not re.fullmatch("[0-9]{10}", key) or any(
                            v not in " ".join(m["content"] for m in row["messages"]) for v in (row["name"], key)):
                        raise ValueError("지역명 또는 법정동코드 불일치")
                    term = row["name"].split()[-1]
                    if split != group_split(term) or split != groups.setdefault(term, split):
                        raise ValueError("동명 지역 분할 오류")
                    counts[f"legal-{split}"] += 1
                    counts["clarify"] += len(row["messages"]) == 4
                else:
                    key = row["id"]
                identity = (row["kind"], key)
                if identity in ids:
                    raise ValueError(f"{file} {i}번 식별자 중복")
                ids.add(identity)
                if file == "places":
                    if not row["names"] or split != "reference":
                        raise ValueError("지명 분류 오류")
                    continue
                chat = row["messages"]
                content = tuple(m["content"] for m in chat)
                if not chat or len(chat) % 2 or content in chats or not all(
                        m["role"] == ("user", "assistant")[j % 2] and m["content"].strip()
                        for j, m in enumerate(chat)):
                    raise ValueError(f"{file} {i}번 중복 또는 대화 형식 오류")
                chats.add(content)
                if file.startswith("wos-"):
                    if (file != "wos-" + split or row["sha256"] != WOS_SHA[split]
                            or any(CONTACT.search(s) for s in content)):
                        raise ValueError(f"{file} {i}번 분할 또는 연락처 처리 오류")
                    counts["wos-turns"] += len(chat)
                if file == "keural" and (not relevant(chat) or split != "review" or row["sha256"] != PARQUET_SHA):
                    raise ValueError("대화 주제 또는 출처 오류")
        if counts[file] < minimum or (file.startswith("wos-") and counts[file] != minimum):
            raise ValueError(f"{file} 수량 확인 필요 ({counts[file]})")
    return dict(counts)


def run(name, build, verify, check_only):
    target = destination(name)
    if not check_only:
        if target.exists():
            raise FileExistsError("이미 수집한 폴더입니다. --check로 검사하세요.")
        with tempfile.TemporaryDirectory(dir=DATA, prefix=name + "-partial-") as temp:
            stage = Path(temp) / name
            stage.mkdir()
            build(stage)
            verify(stage)
            stage.rename(target)
    print(target, verify(target))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="기존 파일을 오프라인 검사")
    run("chatbot-v1", collect, check, parser.parse_args().check)
