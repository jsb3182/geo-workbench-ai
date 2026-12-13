"""AI Hub 71556 승인 사용자를 위한 국내 로컬 전용 변환기. 인증·전송 기능은 없다."""
import argparse
from collections import Counter
import hashlib
import io
import json
import re
import zipfile

from collect import destination, run, save

SOURCE = "https://www.aihub.or.kr/aihubdata/data/view.do?aihubDataSe=realm&currMenu=115&dataSetSn=71556&topMenu=100"
RIGHTS = "한국지능정보사회진흥원 사업 결과물, AI Hub 주소 음성 데이터. 승인된 국내 학습 전용, 외부 제공 금지"
EXPECTED = {"train": 17, "validation": 17, "synonyms": 1}


def part(filename):
    if filename == "주소_동의어_데이터.zip":
        return "synonyms"
    match = re.fullmatch(r"([TV])L_0[123]\..+\.zip", filename)
    if match:
        return "train" if match[1] == "T" else "validation"
    return None


def normalize(data, split):
    if split == "synonyms":
        term = (data.get("info") or data.get("Info") or {}).get("addresstext")
        synonyms = data.get("synonyms")
        if not isinstance(term, str) or not term.strip() or not isinstance(synonyms, list):
            raise ValueError("동의어 규격 변경 확인 필요")
        return dict(kind="address_synonyms", split=split, term=term, synonyms=synonyms)

    turns = []
    for dialog in data.get("dialogs", []):
        text = dialog.get("textOrigin") or dialog.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("전사 텍스트 누락")
        turn = dict(text=text.strip(), expression=dialog.get("ex_add") or "",
                    address=dialog.get("originAddress") or "")
        if dialog.get("text") and dialog["text"].strip() != turn["text"]:
            turn["spoken"] = dialog["text"].strip()
        turns.append(turn)
    if not turns:
        raise ValueError("주소 대화 누락")
    return dict(kind="address_dialogue", split=split, turns=turns)


def labels(archive, split):
    for member in archive.infolist():
        if member.is_dir() or not member.filename.lower().endswith(".json"):
            continue
        if member.file_size > 16_000_000:
            raise ValueError("라벨 파일 제한 초과")
        # 압축 파일에 포함된 경로명으로 디스크에 풀지 않는다.
        obj = json.loads(archive.read(member).decode("utf-8-sig"))
        for record in obj if isinstance(obj, list) else [obj]:
            yield normalize(record, split)


def archives():
    source = destination("aihub-71556")
    if not source.exists():
        # 공식 전송기에서 데이터 루트를 선택하면 생기는 고정 경로만 추가로 인식한다.
        source = source.parent.parent / "130.주소 음성 데이터" / "01-1.정식개방데이터"
        if source.resolve() != source:
            raise ValueError("전송 경로 확인 필요")
    paths = []
    for path in source.rglob("*.zip"):
        if path.parent.name == "01.원천데이터":
            continue
        if path.resolve() != path or not path.is_file() or not part(path.name):
            raise ValueError("예상하지 못한 파일 또는 경로")
        paths.append(path)
    totals = Counter(part(p.name) for p in paths)
    if totals != EXPECTED or len({p.name for p in paths}) != 35:
        raise ValueError(f"학습 17개, 검증 17개, 동의어 1개가 필요합니다. 확인된 수량 {dict(totals)}")
    return sorted(paths)


def convert(folder):
    for number, path in enumerate(archives(), 1):
        split = part(path.name)
        if path.stat().st_size > 160_000_000:
            raise ValueError("파일 용량 제한 초과")
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if sum(m.file_size for m in archive.infolist()) > 4_000_000_000:
                raise ValueError("압축 해제 용량 제한 초과")
            save(folder, f"{split}-{number:02d}.jsonl", labels(archive, split), SOURCE, digest, RIGHTS)


def check_totals(files, rows):
    # 전체 구축량이 아닌 71556 정식 개방 라벨 35개에서 직접 확인한 수량이다.
    expected = {"train": 400704, "validation": 50089, "synonyms": 1100,
                "pairs": 450793, "turns": 901586}
    if files != EXPECTED or rows != expected:
        raise ValueError("수집 자료 누락 또는 원본 판본 변경")


def verify(folder):
    files, rows, sources = Counter(), Counter(), set()
    for path in folder.glob("*.jsonl"):
        if path.resolve() != path or path.is_symlink():
            raise ValueError("연결된 라벨 파일은 열 수 없습니다.")
        split = path.stem.split("-")[0]
        files[split] += 1
        digest = None
        with path.open(encoding="utf-8") as fp:
            for line in fp:
                row = json.loads(line)
                digest = digest or row["sha256"]
                if (row["split"] != split or row["source"] != SOURCE or row["rights"] != RIGHTS
                        or row["sha256"] != digest or not re.fullmatch("[a-f0-9]{64}", digest)):
                    raise ValueError("분할 또는 출처 오류")
                if split == "synonyms":
                    if not row["term"] or not isinstance(row["synonyms"], list):
                        raise ValueError("동의어 검증 실패")
                else:
                    if not row["turns"] or any(not t["text"] for t in row["turns"]):
                        raise ValueError("발화 검증 실패")
                    rows["turns"] += len(row["turns"])
                    rows["pairs"] += sum(bool(t["expression"] and t["address"]) for t in row["turns"])
                rows[split] += 1
        if not digest or digest in sources:
            raise ValueError("빈 파일 또는 중복 자료")
        sources.add(digest)
    check_totals(files, rows)
    return dict(rows)


class Unique:
    """공백을 제외한 전체 전사 또는 표현과 주소 쌍이 이미 있으면 제외한다."""

    def __init__(self):
        self.dialogues = set()
        self.pairs = set()

    def accept(self, row):
        def digest(text):
            return hashlib.sha256("".join(text.split()).encode()).digest()

        turns = row["turns"]
        transcript = digest("\n".join(t["text"] for t in turns))
        pairs = {digest(t["expression"] + "\0" + t["address"])
                 for t in turns if t["expression"] and t["address"]}
        if not pairs or transcript in self.dialogues or self.pairs.intersection(pairs):
            return False
        self.dialogues.add(transcript)
        self.pairs.update(pairs)
        return True


def clean(folder):
    original = destination("address-71556-v1")
    verify(original)
    known = Unique()
    for split in ("validation", "train"):
        with (folder / f"{split}.jsonl").open("x", encoding="utf-8", newline="\n") as out:
            for path in sorted(original.glob(f"{split}-*.jsonl")):
                with path.open(encoding="utf-8") as stream:
                    for line in stream:
                        if known.accept(json.loads(line)):
                            out.write(line)


def check_clean(folder):
    known = Unique()
    counts = Counter()
    for split in ("validation", "train"):
        path = folder / f"{split}.jsonl"
        if path.resolve() != path or path.is_symlink():
            raise ValueError("연결된 데이터 파일은 열 수 없습니다.")
        with path.open(encoding="utf-8") as fp:
            for line in fp:
                row = json.loads(line)
                if (row["split"] != split or row["rights"] != RIGHTS or row["source"] != SOURCE
                        or not known.accept(row)):
                    raise ValueError("학습 후보 자료에 중복 또는 분할 오류가 있습니다.")
                counts[split] += 1
        if not counts[split]:
            raise ValueError("비어 있는 분할")
    return dict(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="기존 JSONL만 검사")
    parser.add_argument("--clean", action="store_true", help="검증 분할을 먼저 남기고 중복 제거")
    args = parser.parse_args()
    if args.clean:
        run("address-71556-clean-v1", clean, check_clean, args.check)
    else:
        if not args.check:
            archives()
        run("address-71556-v1", convert, verify, args.check)
