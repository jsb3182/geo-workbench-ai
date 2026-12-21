"""같은 4비트 기본 모델과 부지 어댑터를 동일 문항·프롬프트로 대조한다."""
from collections import Counter
import json
import sys
from site_samples import LABELS, TAG, SYSTEM, canonical, parse_label, splits
from site_holdout import FRESH, FINAL, CHAT_ONLY
from site_eval_cases import ORIGINAL, RECONSTRUCTED, NEW, cases

GROUPS = {'기존': ORIGINAL, '재구성': RECONSTRUCTED, '신규': NEW, '추가': FRESH, '최종': FINAL}


def questions():
    training, _ = splits()
    rows = [(name, q, expected) for name, group in GROUPS.items() for q, expected in cases(group)]
    keys = [canonical(r['messages'][1]['content']) for r in training]
    keys.extend(canonical(q) for _, q, _ in rows)
    keys.extend(canonical(q) for q, _ in cases(CHAT_ONLY))
    if len(keys) != len(set(keys)):
        raise ValueError("학습·평가·추가 문항의 중복 확인")
    return rows


def report(name, results):
    rows = questions()
    if len(rows) != len(results):
        raise ValueError('평가 개수 불일치')
    for group in GROUPS:
        pairs = [(y, pred) for (g, _, y), pred in zip(rows, results) if g == group]
        wrong = [f'{i+1}.{a}>{b}' for i, (a, b) in enumerate(pairs) if a != b]
        scores = Counter(y for y, actual in pairs if actual == y)
        print(name, group, f'{len(pairs)-len(wrong)}/{len(pairs)}', dict(sorted(scores.items())),
              '오류 번호', ','.join(wrong), flush=True)


def evaluate():
    from train_lora import prepare, load_model, model_output, prompt
    prepare(site=True)
    import torch
    from peft import PeftModel
    model, tokenizer = load_model('peft')
    tokenizer.padding_side = 'left'
    prompts = [prompt(tokenizer, [dict(role='system', content=SYSTEM), dict(role='user', content=q)])
               for _, q, _ in questions()]

    @torch.inference_mode()
    def infer(active):
        active.eval()
        active.generation_config.max_length = None
        output = []
        for i in range(0, len(prompts), 8):
            x = tokenizer(prompts[i:i+8], padding=True, return_tensors='pt', add_special_tokens=False).to(active.device)
            tokens = active.generate(**x, max_new_tokens=4, do_sample=False, pad_token_id=tokenizer.pad_token_id)
            for text in tokenizer.batch_decode(tokens[:, x.input_ids.shape[1]:], skip_special_tokens=True):
                try:
                    output.append(parse_label(text))
                except ValueError:
                    output.append('?')
        return output

    base = infer(model)
    report('기본', base)
    folder = model_output(TAG) / 'adapter'
    if (folder / 'adapter_model.safetensors').resolve() != folder / 'adapter_model.safetensors':
        raise ValueError('어댑터 경로 확인')
    tuned = infer(PeftModel.from_pretrained(model, str(folder), local_files_only=True))
    report(TAG, tuned)
    for group in GROUPS:
        pairs = [(y == a, y == b) for (name, _, y), a, b in zip(questions(), base, tuned) if name == group]
        print(group, '개선', pairs.count((False, True)), '정답 손실', pairs.count((True, False)))


if __name__ == '__main__':
    if sys.argv[1:] == ['--chat-only']:
        questions()
        print(json.dumps([('대화창 독립', q, LABELS[label]) for q, label in cases(CHAT_ONLY)]))
    elif sys.argv[1:] == ['--browser']:
        print(json.dumps([(g, q, LABELS[label]) for g, q, label in questions()]))
    else:
        evaluate()
