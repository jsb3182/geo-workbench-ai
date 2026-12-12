# geo-workbench-ai 작업 지침

[geo-workbench 허브 지침](https://github.com/jsb3182/gis_search_retry_2/blob/main/AGENTS.md)의 공통 규칙과 모듈 명세를 따른다. 로컬 허브에서는 `..\AGENTS.md`를 먼저 읽는다.

- 이 저장소는 독립적으로 관리한다. Phase 1은 기본 설정만 작성하고 모듈 구현은 Phase 4에서 진행한다.
- 문서, 코드 주석, 커밋 메시지, 작업 보고는 한국어로 작성한다. 테스트를 먼저 작성하고 빌드·테스트는 조용한 옵션으로 실행한다.
- 브이월드와 연속지적도 원본 좌표는 해외 서버나 GPU로 보내지 않는다. API 키, 토큰, DB 비밀번호는 코드와 Git에서 제외한다.
- 단계 종료 시 `$ponytail:ponytail-review`로 검토하고 변경 사항과 검증 결과를 5줄 이내로 보고한 뒤 멈춘다.

## 데이터 저장 원칙

- `E:\geo_ai_data`는 데이터 전용이다. `datasets`에는 학습·평가용 JSONL, `cache`에는 모델 캐시, `outputs`에는 학습 체크포인트와 어댑터 가중치, `geocoder_db`에는 geocoder-kr DB만 둔다.
- 이 경로에는 Git 저장소, 소스 코드, 초기화·수집·학습 스크립트, 가상환경, 설정 파일, 인증 정보, 로그, 빌드 결과물을 두지 않는다. 데이터는 Git에 추가하지 않는다.
- 초기화 스크립트는 `geo-workbench-ai/scripts/init-data.ps1`에서 관리한다. Windows PowerShell 또는 PowerShell에서 실행하고 같은 세션에서 학습·수집 작업을 시작한다. E:를 사용할 수 없으면 다른 경로에 데이터를 쓰지 말고 중단한다.

## 초기화와 검사

AI 저장소 루트에서 아래 명령을 실행한다. 환경변수는 현재 PowerShell 세션과 자식 프로세스에만 적용된다. 새 세션에서는 다시 초기화한다.

```powershell
.\scripts\init-data.ps1
.\tests\test-init-data.ps1
```

- `GEO_AI_DATA_ROOT` 아래에서 `GEO_DATASETS_DIR`, `HF_HOME`, `GEO_OUTPUTS_DIR`, `GEOCODER_DB_PATH`가 각각 데이터셋, 모델 캐시, 체크포인트, 지오코더 DB의 위치를 가리킨다.
- `HF_TOKEN_PATH`와 `HF_MODULES_CACHE`는 사용자 홈의 `.cache\huggingface` 아래를 가리킨다. 이 스크립트는 인증 정보나 코드를 다운로드하지 않는다.

## Phase 4 구현 범위

- 모든 데이터셋·허깅페이스 캐시(`HF_HOME`)·체크포인트·최종 경량 어댑터·`geocoder-kr` DB는 반드시 `E:\geo_ai_data` 하위(`datasets`, `cache`, `outputs`, `geocoder_db`)에 저장되도록 초기화 스크립트 및 환경변수 구성.
- 실제 지적도 좌표 없이 가상 법정동·지번·`layers.json` 기반 **합성 JSONL 1,000건**(학습 800 / 평가 200: 레이어 추출 30%, 지번 파싱·지오코딩 25%, 스냅 검수 20%, 복합 질의 15%, JSON 근거 브리핑·거절 10%) 생성·검증 스크립트 작성.
- 로컬 NVIDIA GPU용 `Unsloth + QLoRA`(`Qwen 4B~8B`) 학습(`train_lora.py`, 외장 디스크 병목 방지용 `save_strategy="epoch"`) 및 Base vs LoRA 정확도 평가(`eval_tool_calling.py`) 작성. 학습 완료된 최적화된 경량 모델만 서버에 버전 태그로 반영하는 업데이트 가이드 포함.
