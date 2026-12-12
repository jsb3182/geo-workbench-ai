"""로컬 NVIDIA GPU에서 Qwen 어댑터를 학습한다."""
import argparse
import os
from pathlib import Path
from generate import ROOT, load, validate

BASE = "unsloth/Qwen3-4B-Instruct-2507-unsloth-bnb-4bit"
OUTPUTS = ROOT / "outputs"


def prepare():
    if Path(os.environ.get("HF_HOME", "")).resolve() != ROOT / "cache" or OUTPUTS.resolve() != OUTPUTS:
        raise SystemExit("같은 세션에서 scripts/init-data.ps1을 실행하세요.")
    os.environ["UNSLOTH_COMPILE_LOCATION"] = str(Path.cwd() / "build" / "compiled")
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    train, test = load("train.jsonl"), load("eval.jsonl")
    validate(train, test)
    return train, test


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--tag", default="v0.1.0")
    args = parser.parse_args()
    train, _ = prepare()
    import re
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", args.tag):
        raise SystemExit("버전은 v0.1.0 형식이어야 합니다.")
    output = OUTPUTS / args.tag
    if args.check:
        print("학습 입력 확인", len(train), BASE, output)
        return
    if output.exists():
        raise SystemExit("기존 체크포인트 보호를 위해 새 버전을 지정하세요.")
    from unsloth import FastLanguageModel, is_bfloat16_supported
    import torch
    from datasets import Dataset, disable_caching
    from trl import SFTTrainer, SFTConfig
    if not torch.cuda.is_available():
        raise SystemExit("로컬 CUDA GPU가 필요합니다.")
    disable_caching()
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=BASE, max_seq_length=1024, load_in_4bit=True,
        trust_remote_code=False, cache_dir=os.environ["HF_HUB_CACHE"])
    model = FastLanguageModel.get_peft_model(
        model, r=16, lora_alpha=32, lora_dropout=0, bias="none",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "up_proj", "down_proj", "gate_proj"],
        use_gradient_checkpointing="unsloth", random_state=3182)
    dataset = Dataset.from_list([{"messages": r["messages"]} for r in train])
    bf16 = is_bfloat16_supported()
    config = SFTConfig(output_dir=str(output), max_length=1024, per_device_train_batch_size=1,
                       gradient_accumulation_steps=8, num_train_epochs=2, learning_rate=2e-4,
                       bf16=bf16, fp16=not bf16, save_strategy="epoch", save_total_limit=2,
                       logging_steps=10, report_to="none", seed=3182, dataset_num_proc=1)
    trainer = SFTTrainer(model=model, processing_class=tokenizer, train_dataset=dataset, args=config)
    trainer.train()
    model.save_pretrained(str(output / "adapter"), safe_serialization=True)


if __name__ == "__main__":
    main()
