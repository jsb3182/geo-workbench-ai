# 로컬 합성 데이터와 모델 평가

D:의 이 저장소에서 PowerShell로 실행한다. E:에는 데이터셋, 모델 캐시, 학습 산출물과 geocoder-kr DB만 보관한다. Python 3.12 이상에서 데이터 생성·검증은 별도 패키지가 필요 없다.

```powershell
.\scripts\init-data.ps1
python -m unittest -q
python generate.py
python generate.py --check
python train_lora.py --check
python eval_tool_calling.py --check
```

기존 파일은 자동 교체하지 않는다. 학습 800개와 평가 200개의 질문은 중복되지 않는다. 레이어 추출 30%, 지번·지오코딩 25%, 스냅 20%, 복합 15%, 근거·거절 10%다. 패턴 기반 합성 자료에서 얻은 점수는 실사용 품질을 보장하지 않는다.

## NVIDIA GPU에서 학습하기

Python 3.12 가상환경은 D:에 만든다. [Unsloth Qwen 가이드](https://unsloth.ai/docs/models/tutorials/qwen3-how-to-run-and-fine-tune)와 [TRL](https://huggingface.co/docs/trl/sft_trainer)에 맞춰 로컬 GPU에 호환되는 CUDA용 PyTorch를 먼저 설치한다. 다음 명령은 모델을 내려받아 실제 학습과 비교 평가를 수행한다. `--check`는 입력과 채점만 확인한다.

```powershell
python -m pip install -r requirements.txt
python train_lora.py --tag v0.1.0
python eval_tool_calling.py --tag v0.1.0
```

배포 전 버전별 도구 선택률과 인자 일치율을 비교하고 미지원 요청 거절 여부를 직접 검토한다. 통과한 버전의 outputs/버전/adapter 안의 가중치와 어댑터 설정만 동일 기본 모델의 국내 추론 서버에 전달한다. 모델명을 버전으로 고정하고 LLM_MODEL을 변경한 뒤 검증한다. 퇴행 시 이전 버전으로 복원한다. 학습용 모델은 도구 선택에 맞춘 것이므로 별도 검증 없이 위치 요약용 모델을 대체하지 않는다. 데이터셋, 캐시와 체크포인트는 GitHub로 보내지 않는다.
