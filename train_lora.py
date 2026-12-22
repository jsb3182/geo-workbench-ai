"""로컬 NVIDIA GPU에서 응답 부분만 학습하는 Qwen 4비트 어댑터."""
import argparse
import os
from pathlib import Path
import re

from generate import ROOT, load, validate

BASE = "unsloth/Qwen3-4B-Instruct-2507-unsloth-bnb-4bit"
REVISION = "7744afa8566e264af1a92a806d8d9aae00cc7c78"
LOCAL_MODEL = ROOT / "cache" / REVISION
OUTPUTS = ROOT / "outputs"


def model_output(tag):
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("버전은 v0.1.0 형식이어야 합니다.")
    target = OUTPUTS / tag
    if target.resolve() != target or target.is_symlink() or target.is_junction():
        raise ValueError("모델 경로 확인 필요")
    return target


def prepare(mixed=False, diverse=False, routes=False, *, mobility=False, weekly=False,
            boundaries=False, conversation=False, terrain=False, site=False, site_plus=False):
    if (Path(os.environ.get("HF_HOME", "")).resolve() != ROOT / "cache"
            or OUTPUTS.resolve() != OUTPUTS or not OUTPUTS.is_dir()):
        raise SystemExit("같은 세션에서 scripts/init-data.ps1을 실행하세요.")
    build = Path(__file__).resolve().parent / "build"
    os.environ.update(UNSLOTH_COMPILE_LOCATION=str(build / "compiled"),
                      TRITON_CACHE_DIR=str(build / "triton"),
                      TORCHINDUCTOR_CACHE_DIR=str(build / "inductor"),
                      HF_HUB_DISABLE_TELEMETRY="1", UNSLOTH_DISABLE_STATISTICS="1",
                      HF_HUB_OFFLINE="1", HF_DATASETS_OFFLINE="1", WANDB_DISABLED="true",
                      TOKENIZERS_PARALLELISM="false", HF_HUB_DISABLE_PROGRESS_BARS="1")
    if site or site_plus:
        if any((mixed, diverse, routes, mobility, weekly, boundaries, conversation, terrain)):
            raise ValueError("부지 의도 학습은 독립적으로 수행합니다.")
        from site_samples import materialize
        return materialize(extended=site_plus)
    if terrain:
        if any((mixed, diverse, routes, mobility, weekly, boundaries, conversation)):
            raise ValueError("지형 학습은 다른 자료와 섞지 않습니다.")
        from terrain_samples import splits
        return splits()
    if mobility:
        if mixed or diverse or routes:
            raise ValueError("이동 통계 학습은 다른 자료와 섞지 않습니다.")
        from mobility_samples import materialize
        return materialize(weekly=weekly, boundaries=boundaries, conversation=conversation)
    train, test = load("train.jsonl"), load("eval.jsonl")
    validate(train, test)
    if mixed:
        from address_samples import address_splits, road_rows
        address_train, address_test = address_splits()
        train = train + list(road_rows(0, 96)) + address_train
        test = test + list(road_rows(200, 24)) + address_test
    if diverse:
        from variants import variants
        train += variants()
    if routes:
        from route_samples import route_rows
        train += route_rows()
        test += route_rows(evaluation=True)
    return train, test


def prompt(tokenizer, messages):
    return tokenizer.apply_chat_template(messages[:2], tokenize=False, add_generation_prompt=True)


def encode(tokenizer, messages):
    inputs = tokenizer.encode(prompt(tokenizer, messages), add_special_tokens=False)
    answer = tokenizer.encode(messages[2]["content"], add_special_tokens=False) + [tokenizer.eos_token_id]
    return {"input_ids": inputs + answer, "labels": [-100] * len(inputs) + answer,
            "attention_mask": [1] * (len(inputs) + len(answer))}


def load_model(engine):
    if LOCAL_MODEL.resolve() != LOCAL_MODEL or not (LOCAL_MODEL / "model.safetensors").is_file():
        raise ValueError("검증된 로컬 모델을 먼저 준비하세요.")
    if engine == "unsloth":
        from unsloth import FastLanguageModel
        return FastLanguageModel.from_pretrained(model_name=str(LOCAL_MODEL), max_seq_length=512,
            load_in_4bit=True, trust_remote_code=False, local_files_only=True)
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(LOCAL_MODEL, local_files_only=True, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(LOCAL_MODEL, device_map={"": 0},
        dtype=torch.bfloat16, local_files_only=True, trust_remote_code=False, attn_implementation="sdpa")
    return model, tok


def add_adapter(model, engine):
    settings = dict(r=8, lora_alpha=16, lora_dropout=0, bias="none",
                    target_modules=["q_proj", "k_proj", "v_proj", "o_proj"])
    if engine == "unsloth":
        from unsloth import FastLanguageModel
        return FastLanguageModel.get_peft_model(model, use_gradient_checkpointing=False,
                                                random_state=3182, **settings)
    from peft import LoraConfig, get_peft_model

    model.requires_grad_(False)
    return get_peft_model(model, LoraConfig(task_type="CAUSAL_LM", **settings))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--mixed", action="store_true", help="승인받은 국내 주소 학습 자료 포함")
    parser.add_argument("--diverse", action="store_true", help="한국어 표현 보강 예제 1,200건 추가")
    parser.add_argument("--tag", default="v0.1.0")
    parser.add_argument("--engine", choices=["unsloth", "peft"], default="unsloth")
    parser.add_argument("--epochs", type=int, choices=[1, 2], default=2)
    parser.add_argument("--batch", type=int, choices=[1, 2, 4, 8], default=4)
    parser.add_argument("--routes", action="store_true", help="최단거리와 거절 예제 추가")
    parser.add_argument("--road-pairs", choices=["its", "ktdb"], help="별도로 수집한 노드 쌍")
    parser.add_argument("--ktdb", choices=["report", "national"], help="KTDB 통행거리 표 또는 표와 전국 도로망")
    parser.add_argument("--spatial", action="store_true", help="법정동 기반 조건별 필지 분석과 거절 예제 추가")
    parser.add_argument("--mobility", action="store_true", help="로컬 이동 통계 도구 선택만 별도 학습")
    parser.add_argument("--weekly", action="store_true", help="이동량 주간 변화와 거절 문형 보강")
    parser.add_argument("--boundaries", action="store_true", help="실측 통계 조회와 예측·조작 등 거절 문항 추가")
    parser.add_argument("--conversation", action="store_true", help="완곡한 거절 요청 및 일상 말투의 지표 조회 문형 추가")
    parser.add_argument("--terrain", action="store_true", help="지형 분석 합성 질문만 별도로 처리")
    parser.add_argument("--site", action="store_true", help="77단계 부지 의도와 판단 보류 분류만 학습")
    parser.add_argument("--site-plus", action="store_true", help="부지 학습에 경로·후속 질문·판단 보류 합성 문형 추가")
    args = parser.parse_args()
    if args.site_plus:
        if args.site:
            parser.error("부지 학습 버전은 하나만 선택하세요.")
        args.site = True
    if args.site and any((args.mixed, args.diverse, args.routes, args.road_pairs, args.ktdb,
                          args.spatial, args.mobility, args.weekly, args.boundaries, args.conversation, args.terrain)):
        parser.error("--site는 다른 학습 자료와 함께 쓸 수 없습니다.")
    if args.terrain and any((args.mixed, args.diverse, args.routes, args.road_pairs, args.ktdb,
                             args.spatial, args.mobility, args.weekly, args.boundaries, args.conversation)):
        parser.error("--terrain은 다른 학습 자료와 함께 쓸 수 없습니다.")
    if args.conversation and not args.boundaries:
        parser.error("--conversation은 --mobility --weekly --boundaries와 함께 사용하세요.")
    if args.boundaries and not args.weekly:
        parser.error("--boundaries는 --mobility --weekly와 함께 사용하세요.")
    if args.weekly and not args.mobility:
        parser.error("--weekly는 --mobility와 함께 사용하세요.")
    if args.mobility and any((args.mixed, args.diverse, args.routes, args.road_pairs, args.ktdb, args.spatial)):
        parser.error("--mobility는 다른 학습 자료와 함께 쓸 수 없습니다.")
    if args.ktdb and args.road_pairs:
        parser.error("KTDB 전용 학습·평가와 타 도로 표본을 섞지 마세요.")
    output = model_output(args.tag)
    train, test = prepare(args.mixed, args.diverse, args.routes, mobility=args.mobility,
                          weekly=args.weekly, boundaries=args.boundaries, conversation=args.conversation, terrain=args.terrain, site=args.site, site_plus=args.site_plus)
    if args.road_pairs:
        from road_pairs import load_pairs
        fit, held = load_pairs(args.road_pairs)
        train += fit
        test += held
    if args.ktdb:
        from ktdb_report import load_report, report_questions
        fit, held = report_questions(load_report())
        train += fit
        test += held
        if args.ktdb == "national":
            from ktdb import load_training
            fit, held = load_training()
            train += fit
            test += held
    if args.spatial:
        from spatial_samples import materialize
        fit, held = materialize()
        train += fit
        test += held
    print("학습 입력 확인", len(train), "별도 평가", len(test), BASE, output, flush=True)
    if args.check:
        return
    if output.exists():
        raise SystemExit("기존 체크포인트 보호를 위해 새 버전을 지정하세요.")
    if args.mobility or args.terrain or args.site:
        from shutil import disk_usage
        if disk_usage(OUTPUTS).free < 2**30:
            raise SystemExit("학습 전 E 드라이브에 여유 공간 1GiB 이상이 필요합니다.")
    import torch
    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise SystemExit("BF16 지원 로컬 CUDA GPU가 필요합니다.")
    torch.manual_seed(3182)
    model, tokenizer = load_model(args.engine)
    if not getattr(model, "is_loaded_in_4bit", False) or model.device.type != "cuda":
        raise SystemExit("4비트 GPU 로드 실패")
    model.config.use_cache = False
    model = add_adapter(model, args.engine)
    model.print_trainable_parameters()
    tokenizer.padding_side = "right"
    dataset = [encode(tokenizer, r["messages"]) for r in train]
    longest = max(len(row["input_ids"]) for row in dataset)
    if longest > 512:
        raise ValueError("잘림 방지를 위해 입력 길이를 확인하세요.")
    print("최장 토큰 수", longest, "학습 대상 토큰", sum(
        label != -100 for rec in dataset for label in rec["labels"]), flush=True)
    from transformers import Trainer, TrainingArguments, DataCollatorForSeq2Seq
    settings = TrainingArguments(
        output_dir=str(output), per_device_train_batch_size=args.batch,
        gradient_accumulation_steps=8 // args.batch, num_train_epochs=args.epochs,
        learning_rate=1.5e-4, warmup_steps=8, lr_scheduler_type="cosine", optim="adamw_torch",
        bf16=True, save_strategy="epoch", save_total_limit=2, save_only_model=True,
        logging_first_step=True, logging_steps=10, seed=3182, report_to="none",
        disable_tqdm=True, dataloader_num_workers=0, push_to_hub=False)
    trainer = Trainer(model=model, train_dataset=dataset, args=settings,
        data_collator=DataCollatorForSeq2Seq(tokenizer, pad_to_multiple_of=8, label_pad_token_id=-100))
    result = trainer.train()
    if not 0 < result.training_loss < 100:
        raise ValueError("학습 손실값 이상")
    model.save_pretrained(str(output / "adapter"), safe_serialization=True)
    print("어댑터 저장 완료", output / "adapter", "학습 단계", result.global_step,
          "최대 GPU 메모리(MiB)", torch.cuda.max_memory_allocated() // 2**20, flush=True)


if __name__ == "__main__":
    main()
