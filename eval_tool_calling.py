"""고정된 검증 세트에서 기본 모델과 어댑터를 같은 방식으로 비교한다."""
import argparse
from collections import Counter
import json

from train_lora import load_model, model_output, prepare, prompt


def score(expected, text):
    try:
        result = json.loads(text.strip())
    except ValueError:
        return False, False
    return isinstance(result, dict) and expected["tool"] == result.get("tool"), expected == result


def evaluate(model, tokenizer, rows, batch, label):
    import torch

    model.eval()
    model.config.use_cache = True
    tokenizer.padding_side = "left"
    correct, counts = Counter(), Counter()
    samples = [(row["category"], prompt(tokenizer, row["messages"]),
                json.loads(row["messages"][-1]["content"])) for row in rows]
    samples.sort(key=lambda x: (x[0], len(x[1])))
    for offset in range(0, len(samples), batch):
        chunk = samples[offset:offset + batch]
        inputs = tokenizer([q for _, q, _ in chunk], return_tensors="pt", padding=True,
                           add_special_tokens=False).to(model.device)
        with torch.inference_mode():
            result = model.generate(**inputs, max_new_tokens=112, do_sample=False,
                                    pad_token_id=tokenizer.pad_token_id)
        texts = tokenizer.batch_decode(result[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)
        for (category, _, expected), answer in zip(chunk, texts, strict=True):
            if category == "address":
                counts["address"] += 1
                try:
                    correct["address"] += json.loads(answer.strip()) == expected
                except ValueError:
                    pass
            else:
                tool, exact = score(expected, answer)
                for key, value in [("tool", tool), ("exact", exact), (category, exact)]:
                    correct[key] += value
                    counts[key] += 1
        if (offset // batch) % 4 == 0:
            print(label, "채점", offset + len(chunk), "/", len(samples), flush=True)
    summary = {k: [correct[k], n] for k, n in sorted(counts.items())}
    print(label, json.dumps(summary), flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="v0.1.0")
    parser.add_argument("--mixed", action="store_true")
    parser.add_argument("--batch", type=int, default=16, choices=[1, 2, 4, 8, 16, 32])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    adapter = model_output(args.tag) / "adapter"
    _, rows = prepare(args.mixed)
    if args.check:
        assert score({"tool": "snap"}, '{"tool":"snap"}') == (True, True)
        assert score({"tool": "snap"}, '잘못된 답변') == (False, False)
        print("평가 입력 및 채점 확인", len(rows))
        return
    if not (adapter / "adapter_model.safetensors").is_file() or adapter.resolve() != adapter:
        raise SystemExit("해당 버전의 어댑터가 없습니다.")
    from peft import PeftModel
    model, tok = load_model("peft")
    evaluate(model, tok, rows, args.batch, "Base")
    tuned = PeftModel.from_pretrained(model, str(adapter), local_files_only=True)
    evaluate(tuned, tok, rows, args.batch, "LoRA")


if __name__ == "__main__":
    main()
