"""고정된 공개 모델 파일만 내려받고 개인 자료를 읽기 전에 해시를 검증한다."""
import hashlib
import json
import os
from pathlib import Path
import urllib.request
from train_lora import BASE, ROOT, REVISION


def main():
    cache = ROOT / "cache"
    if (not cache.is_dir() or cache.resolve() != cache
            or Path(os.environ.get("HF_HOME", "")) != cache):
        raise ValueError("먼저 데이터 폴더를 초기화하세요.")
    folder = cache / REVISION
    if folder.resolve() != folder or folder.is_symlink() or folder.is_junction():
        raise ValueError("잘못된 모델 경로")
    folder.mkdir(exist_ok=True)
    meta = f"https://huggingface.co/api/models/{BASE}/revision/{REVISION}?blobs=true"
    with urllib.request.urlopen(meta, timeout=45) as response:
        model = json.load(response)
    if model["sha"] != REVISION:
        raise ValueError("모델 판본 불일치")
    for item in model["siblings"]:
        name = item["rfilename"]
        if name not in ("model.safetensors", "config.json", "generation_config.json", "chat_template.jinja",
                        "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "added_tokens.json",
                        "merges.txt", "vocab.json"):
            continue
        file = folder / name
        temp = folder / (name + ".partial")
        if any(p.resolve() != p or p.is_symlink() for p in (file, temp)):
            raise ValueError("연결된 파일")
        size = item["size"]
        if not file.exists() and (not temp.exists() or temp.stat().st_size < size):
            offset = temp.stat().st_size if temp.exists() else 0
            url = f"https://huggingface.co/{BASE}/resolve/{REVISION}/{name}"
            req = urllib.request.Request(url, headers={"Range": f"bytes={offset}-"} if offset else {})
            with urllib.request.urlopen(req, timeout=120) as res:
                if offset and (res.status != 206 or not res.headers.get("Content-Range", "").startswith(f"bytes {offset}-")):
                    raise ValueError("이어서 받을 수 없습니다.")
                with temp.open("ab" if offset else "xb") as out:
                    while block := res.read(4 * 1024 * 1024):
                        out.write(block)
                        if out.tell() % (256 * 1024 * 1024) == 0:
                            print("모델 수신", out.tell(), "/", size, flush=True)
        path = file if file.exists() else temp
        if "lfs" in item:
            digest = hashlib.sha256()
            expected = item["lfs"]["sha256"]
        else:
            digest = hashlib.sha1(f"blob {size}\0".encode())
            expected = item["blobId"]
        with path.open("rb") as stream:
            while block := stream.read(4 * 1024 * 1024):
                digest.update(block)
        if path.stat().st_size != size or digest.hexdigest() != expected:
            raise ValueError(f"모델 무결성 오류 {name}")
        if path == temp:
            temp.rename(file)
        print("검증 완료", name, size, flush=True)


if __name__ == "__main__":
    main()
