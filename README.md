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

## 한국어 GIS 챗봇 자료 수집

`collect.py`는 공개 자료를 메모리에서 처리한 뒤 검증한 JSONL만 `E:\geo_ai_data\datasets\chatbot-v1`에 게시한다. 원본 `train.jsonl`과 `eval.jsonl`은 그대로 둔다. 이 자료는 별도 검토용이며 기존 학습기에 자동 입력되지 않는다. 최초 수집에는 인터넷 연결과 PyArrow가 필요하다. 오프라인 검사는 표준 라이브러리만 사용한다.

```powershell
.\scripts\init-data.ps1
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: pyarrow==26.0.1
.\.venv\Scripts\python.exe collect.py
python collect.py --check
```

이미 같은 폴더가 있으면 수집을 중단한다. 각 행에 원본 주소, 수집일, 원본 SHA-256과 출처를 남긴다. 공개 대화 자료는 리비전과 원본 해시를 고정했다. 행정코드와 지명 자료는 갱신되므로 새 수집본은 달라질 수 있다. 오프라인 검사는 구조, 개수, 중복, 분할과 일부 민감정보 패턴을 확인하며 외부 원본을 다시 받지 않는다.

| 파일 | 출처와 가공 방법 | 주의할 점 |
| --- | --- | --- |
| `wos-train.jsonl`, `wos-validation.jsonl` | [KLUE WoS](https://huggingface.co/datasets/klue/klue) 대화의 역할명 변환, 상태 필드 제외 및 이메일·긴 숫자 패턴 가림. [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 원래 분할 유지. 관광·교통·식당·숙소에 관한 대화 흐름용이며 장소 정보는 실시간 조회로 확인한다. |
| `keural.jsonl` | [mkd-chanwoo의 합성 한국어 대화](https://huggingface.co/datasets/mkd-chanwoo/keural-conversation-ko)에서 지도·교통·장소 키워드로 선별하고 중복 첫 질문과 일부 개인정보 패턴을 제외. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | `review`로 분리했다. 키워드 오탐이나 개인정보가 남을 수 있어 학습 전에 검토한다. |
| `legal.jsonl` | [행정안전부 행정표준코드](https://www.code.go.kr/stdcode/regCodeL.do)에서 존재하는 코드와 명칭을 이용해 문답 합성 | 같은 마지막 지역명은 한 분할에만 두고 중복 명칭에는 추가 질문을 만든다. 현행 주소 조회는 최신 원문을 우선한다. |
| `places.jsonl` | [GeoNames 한국 자료](https://www.geonames.org/export/)에서 한글 지명, 분류, 식별자와 갱신일 발췌. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 좌표는 제외한다. `reference`로 분리한 지명 사전이며 같은 이름이 여러 장소를 가리킬 수 있다. |

## AI Hub 주소 자료의 국내 변환

한국지능정보사회진흥원 사업 결과물인 [AI Hub 주소 음성 데이터](https://www.aihub.or.kr/aihubdata/data/view.do?aihubDataSe=realm&currMenu=115&dataSetSn=71556&topMenu=100)는 별도 이용 신청과 승인이 필요하다. 이용 서약에 따라 승인된 국내 학습 환경에서만 처리한다. 외부 API, 공개 저장소 및 웹 검색용 색인에 넣지 않는다. 개인정보 발견 시 이용을 중단하고 AI Hub 신고와 삭제 등 서약상 절차를 따른다.

승인된 계정의 공식 전송기로 학습·검증 라벨 각 17개와 동의어 ZIP 1개를 `datasets\aihub-71556`에 임시 수신한다. 음성 원본은 선택하지 않는다. `aihub.py`는 인증이나 다운로드를 하지 않는다. 압축 내용을 디스크에 풀지 않고 전사문, 주소 표현, 대응 주소 및 동의어를 `datasets\address-71556-v1`에 분리해 쓴다. 화자 프로필은 제외한다. 발화자 역할을 임의로 지정하지 않는다. 검증 후 임시 압축본은 별도로 정리한다.

```powershell
.\scripts\init-data.ps1
python aihub.py
python aihub.py --check
```

## NVIDIA GPU에서 학습하기

Python 3.12 가상환경은 D:에 만든다. [Unsloth Qwen 가이드](https://unsloth.ai/docs/models/tutorials/qwen3-how-to-run-and-fine-tune)와 [TRL](https://huggingface.co/docs/trl/sft_trainer)에 맞춰 로컬 GPU에 호환되는 CUDA용 PyTorch를 먼저 설치한다. 다음 명령은 모델을 내려받아 실제 학습과 비교 평가를 수행한다. `--check`는 입력과 채점만 확인한다.

```powershell
python -m pip install -r requirements.txt
python train_lora.py --tag v0.1.0
python eval_tool_calling.py --tag v0.1.0
```

배포 전 버전별 도구 선택률과 인자 일치율을 비교하고 미지원 요청 거절 여부를 직접 검토한다. 통과한 버전의 outputs/버전/adapter 안의 가중치와 어댑터 설정만 동일 기본 모델의 국내 추론 서버에 전달한다. 모델명을 버전으로 고정하고 LLM_MODEL을 변경한 뒤 검증한다. 퇴행 시 이전 버전으로 복원한다. 학습용 모델은 도구 선택에 맞춘 것이므로 별도 검증 없이 위치 요약용 모델을 대체하지 않는다. 데이터셋, 캐시와 체크포인트는 GitHub로 보내지 않는다.
