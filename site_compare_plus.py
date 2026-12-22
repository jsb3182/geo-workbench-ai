"""기존과 후보 어댑터에 같은 합성 문장을 주고 첫 판정과 거절을 따로 센다."""
from collections import Counter

from inference_request import validate_site
from site_check import questions, cases, CHAT_ONLY
from site_clock_audit import previous, fresh, verify_disjoint
from site_enriched import CANDIDATE, expanded
from site_samples import SYSTEM, parse_label


def suites():
    verify_disjoint(expanded()[0])
    yield '독립', [(q, y) for _, q, y in questions()] + list(cases(CHAT_ONLY)), False
    for label, groups in [('이전', previous()), ('추가', fresh())]:
        yield label, [(q, code) for group in groups for code, _, q in group], True


def evaluate():
    from train_lora import prepare, load_model, model_output, prompt
    prepare(site_plus=True)
    import torch
    from peft import PeftModel
    base, tok = load_model('peft')
    tok.padding_side = 'left'

    def folder(tag):
        directory = model_output(tag) / 'adapter'
        weights = directory / 'adapter_model.safetensors'
        if not weights.is_file() or weights.resolve() != weights:
            raise ValueError('로컬 가중치 경로 확인')
        return str(directory)

    model = PeftModel.from_pretrained(base, folder('v0.7.1'), local_files_only=True)
    model.load_adapter(folder(CANDIDATE), 'candidate', local_files_only=True, is_trainable=False)
    model.generation_config.max_length = None

    @torch.inference_mode()
    def predict(name, strings):
        model.set_adapter(name)
        model.eval()
        out = []
        for start in range(0, len(strings), 8):
            enc = tok(strings[start:start+8], padding=True, return_tensors='pt',
                      add_special_tokens=False).to(model.device)
            tokens = model.generate(**enc, max_new_tokens=4, do_sample=False, pad_token_id=tok.pad_token_id)
            texts = tok.batch_decode(tokens[:, enc.input_ids.shape[1]:], skip_special_tokens=True)
            for text in texts:
                try:
                    out.append(parse_label(text))
                except ValueError:
                    out.append('?')
        return out

    for label, group, protected in suites():
        valid = []
        for idx, (q, _) in enumerate(group):
            if protected:
                try:
                    validate_site(q)
                except ValueError:
                    continue
            valid.append(idx)
        inputs = [prompt(tok, [dict(role='system', content=SYSTEM), dict(role='user', content=group[i][0])])
                  for i in valid]
        results = [dict(zip(valid, predict(tag, inputs), strict=True)) for tag in ('default', 'candidate')]
        counts = Counter()
        for i, (_, expected) in enumerate(group):
            before, after = [r.get(i, '거절') for r in results]
            counts['기존정답'] += before == expected
            counts['후보정답'] += after == expected
            counts['개선'] += before != expected == after
            counts['손실'] += before == expected != after
            counts['거절'] += after == '거절'
            counts['보류정답'] += expected == 'X' == after
            counts['기존보류정답'] += expected == 'X' == before
            if before != expected or after != expected:
                print(label, i+1, expected, before, after)
        print('비교', label, len(group), dict(counts), flush=True)


if __name__ == '__main__':
    evaluate()
