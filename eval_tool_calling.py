"""같은 평가 문항에서 기본 모델과 어댑터의 도구·인자 정확도를 비교한다."""
import argparse
import json
import re
from generate import ROOT
from train_lora import BASE, OUTPUTS, prepare


def score(expected, text):
    try:
        result = json.loads(text.strip())
    except ValueError:
        return False, False
    return isinstance(result, dict) and expected["tool"] == result.get("tool"), expected == result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="v0.1.0")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    _, rows = prepare()
    if args.check:
        assert score({"tool": "snap"}, '{"tool":"snap"}') == (True, True)
        assert score({"tool": "snap"}, '잘못된 답변') == (False, False)
        print("평가 입력 및 채점 확인", len(rows))
        return
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", args.tag):
        raise SystemExit("버전 형식 오류")
    adapter = OUTPUTS / args.tag / "adapter"
    if not (adapter / "adapter_model.safetensors").is_file() or OUTPUTS not in adapter.resolve().parents:
        raise SystemExit("해당 버전의 어댑터가 없습니다.")
    from unsloth import FastLanguageModel
    import torch
    from peft import PeftModel
    model, tok = FastLanguageModel.from_pretrained(model_name=BASE, max_seq_length=1024,
        load_in_4bit=True, trust_remote_code=False, cache_dir=str(ROOT / "cache" / "hub"))
    for label in ("Base", "LoRA"):
        if label == "LoRA":
            model = PeftModel.from_pretrained(model, str(adapter))
        model.eval()
        tools = exact = 0
        for row in rows:
            messages = row["messages"]
            prompt = tok.apply_chat_template(messages[:2], tokenize=False, add_generation_prompt=True)
            inputs = tok(prompt, return_tensors="pt", add_special_tokens=False).to(model.device)
            with torch.inference_mode():
                out = model.generate(**inputs, max_new_tokens=180, do_sample=False)
            text = tok.decode(out[0, inputs.input_ids.shape[1]:], skip_special_tokens=True)
            a, b = score(json.loads(messages[2]["content"]), text)
            tools += a
            exact += b
        print(label, "도구 선택", tools / len(rows), "인자 포함 일치", exact / len(rows))


if __name__ == "__main__":
    main()
