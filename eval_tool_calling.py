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


def mobility_error(category, question, answer):
    """지역·주차·질문·생성문은 출력하지 않고 고정 평가 문형 번호와 도구만 남긴다."""
    from mobility_check import parse_tool
    from mobility_samples import HELD
    index = next((i for i, term in enumerate(HELD[category], 1) if term in question), "?")
    choice = parse_tool(answer)
    if choice is None:
        refused = score({"tool": "refuse", "arguments": {}}, answer)[1]
        choice = "refuse" if refused else "other"
    return f"{category}#{index} → {choice}"


def evaluate(model, tokenizer, rows, batch, label, *, mobility=False):
    import torch

    model.eval()
    model.config.use_cache = True
    model.generation_config.max_length = None
    tokenizer.padding_side = "left"
    correct, counts = Counter(), Counter()
    errors = Counter()
    samples = [(row["category"], prompt(tokenizer, row["messages"]),
                json.loads(row["messages"][-1]["content"])) for row in rows]
    samples.sort(key=lambda x: (x[0], len(x[1])))
    for offset in range(0, len(samples), batch):
        chunk = samples[offset:offset + batch]
        inputs = tokenizer([q for _, q, _ in chunk], return_tensors="pt", padding=True,
                           add_special_tokens=False).to(model.device)
        with torch.inference_mode():
            result = model.generate(**inputs, max_new_tokens=40 if mobility else 112, do_sample=False,
                                    pad_token_id=tokenizer.pad_token_id)
        texts = tokenizer.batch_decode(result[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)
        for (category, question, expected), answer in zip(chunk, texts, strict=True):
            if mobility:
                counts["no_digits"] += 1
                correct["no_digits"] += not any(c.isdigit() for c in answer)
            if category == "address":
                counts["address"] += 1
                try:
                    correct["address"] += json.loads(answer.strip()) == expected
                except ValueError:
                    pass
            else:
                tool, exact = score(expected, answer)
                if mobility and not exact:
                    errors[mobility_error(category, question, answer)] += 1
                for key, value in [("tool", tool), ("exact", exact), (category, exact)]:
                    correct[key] += value
                    counts[key] += 1
        if (offset // batch) % 4 == 0:
            print(label, "채점", offset + len(chunk), "/", len(samples), flush=True)
    summary = {k: [correct[k], n] for k, n in sorted(counts.items())}
    print(label, json.dumps(summary), flush=True)
    if errors:
        print(label, "오답 문형별 건수", dict(errors), flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="v0.1.0")
    parser.add_argument("--mixed", action="store_true")
    parser.add_argument("--batch", type=int, default=16, choices=[1, 2, 4, 8, 16, 32])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--challenge", action="store_true", help="별도 변형 질의 40건만 평가")
    parser.add_argument("--suite", action="store_true", help="기본 평가, 변형 질의와 독립 평가를 연속 실행")
    parser.add_argument("--routes", action="store_true", help="독립 경로 질의 60건 추가")
    parser.add_argument("--road-pairs", choices=["its", "ktdb"], help="별도로 수집한 노드 쌍")
    parser.add_argument("--ktdb", choices=["report", "national"], help="KTDB 통행거리 표 또는 표와 전국 도로망")
    parser.add_argument("--spatial", action="store_true", help="법정동 기반 조건별 필지 분석과 거절 예제 추가")
    parser.add_argument("--mobility", action="store_true", help="로컬 이동 통계 도구 선택만 별도 평가")
    parser.add_argument("--terrain", action="store_true", help="지형 분석 합성 질문만 별도로 처리")
    args = parser.parse_args()
    if args.terrain and any((args.mixed, args.challenge, args.suite, args.routes,
                             args.road_pairs, args.ktdb, args.spatial, args.mobility)):
        parser.error("--terrain은 다른 평가 자료와 함께 쓸 수 없습니다.")
    if args.mobility and any((args.mixed, args.challenge, args.suite, args.routes,
                               args.road_pairs, args.ktdb, args.spatial)):
        parser.error("--mobility는 다른 평가 자료와 함께 쓸 수 없습니다.")
    if args.ktdb and args.road_pairs:
        parser.error("KTDB 전용 학습·평가와 타 도로 표본을 섞지 마세요.")
    if args.suite and (args.challenge or not args.mixed):
        parser.error("--suite에는 --mixed를 함께 지정하고 --challenge는 빼세요.")
    adapter = model_output(args.tag) / "adapter"
    _, rows = prepare(args.mixed and not args.challenge, mobility=args.mobility, terrain=args.terrain)
    if args.challenge:
        from challenge import questions
        rows = questions()
    suites = [("검증", rows)]
    if args.suite:
        from challenge import questions, audit, legal_names
        suites.extend([("변형", questions()), ("추가", audit(legal_names()))])
    if args.routes:
        from route_samples import route_rows
        suites.append(("경로", route_rows(evaluation=True)))
    if args.road_pairs:
        from road_pairs import load_pairs
        suites.append(("링크", load_pairs(args.road_pairs)[1]))
    if args.ktdb:
        from ktdb_report import load_report, report_questions
        suites.append(("KTDB 지역", report_questions(load_report())[1]))
        if args.ktdb == "national":
            from ktdb import load_training
            suites.append(("KTDB 도로", load_training()[1]))
    if args.spatial:
        from spatial_samples import materialize
        suites.append(("공간분석", materialize()[1]))
    if args.check:
        assert score({"tool": "snap"}, '{"tool":"snap"}') == (True, True)
        assert score({"tool": "snap"}, '잘못된 답변') == (False, False)
        print("평가 입력 및 채점 확인", [(name, len(group)) for name, group in suites])
        return
    if not (adapter / "adapter_model.safetensors").is_file() or adapter.resolve() != adapter:
        raise SystemExit("해당 버전의 어댑터가 없습니다.")
    from peft import PeftModel
    model, tok = load_model("peft")
    for name, group in suites:
        evaluate(model, tok, group, args.batch, f"Base {name}", mobility=args.mobility)
    tuned = PeftModel.from_pretrained(model, str(adapter), local_files_only=True)
    for name, group in suites:
        evaluate(tuned, tok, group, args.batch, f"LoRA {name}", mobility=args.mobility)


if __name__ == "__main__":
    main()
