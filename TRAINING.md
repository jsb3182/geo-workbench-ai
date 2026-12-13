# 2026년 12월 13일 한국어 GIS 모델 학습 기록

[첫 학습 코드](https://github.com/jsb3182/geo-workbench-ai/tree/587bb1eacf27eae7cdde8c4e811dc95475cd3780)와 보강 학습 코드를 구분해 관리한다. 학습 코드는 D:의 AI 저장소에서 실행했다. 학습 데이터와 가중치는 로컬 E:에만 둔다.

## 실행한 Python 코드

| 파일 | 하는 일 |
| --- | --- |
| [cache_model.py](cache_model.py) | 공개 모델의 고정 리비전 수신과 해시 검증 |
| [generate.py](generate.py) | 기존 GIS 도구 호출 예제 800건과 평가 200건 생성 |
| [aihub.py](aihub.py) | 승인된 주소 표현 라벨 변환과 학습·검증 중복 제거 |
| [address_samples.py](address_samples.py) | 발화 내 주소 추출과 도로명 검색 생성 |
| [variants.py](variants.py) | 보강 학습용 도구별 표현과 인자 순서 변형 |
| [train_lora.py](train_lora.py) | 응답 마스킹과 4비트 기반 어댑터 학습 |
| [collect.py](collect.py) | 공개 법정동·지명·한국어 자료 수집. 추가 평가에는 법정동명과 코드만 사용 |
| [challenge.py](challenge.py) | 문형 변경 40건과 보강 학습 후 추가한 질문 32건 |
| [eval_tool_calling.py](eval_tool_calling.py) | 기본 모델과 어댑터를 동일 조건에서 생성·채점 |

## 학습 환경과 입력

- Windows, Python 3.12.16, NVIDIA RTX 5070 12GB, GPU 드라이버 610.88, PyTorch 2.10.0+cu128, Unsloth 2026.12.8. 설치한 89개 패키지는 [requirements-windows.lock](requirements-windows.lock)에 기록했다.
- 기본 모델은 [Qwen3-4B-Instruct-2507-unsloth-bnb-4bit](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-unsloth-bnb-4bit/tree/7744afa8566e264af1a92a806d8d9aae00cc7c78)다. 4비트 원본을 로드한 뒤 Unsloth가 학습 중 고정 가중치 연산을 INT8로 전환했다. xFormers 호환 문제로 PyTorch 어텐션을 썼다. 평가는 같은 4비트 기본 모델에 PEFT로 어댑터를 적용했다.
- LoRA는 36개 층의 Q, K, V, O 투영에 적용했다. 순위 8, 알파 16, 드롭아웃 0, 학습 파라미터 5,898,240개다. 유효 배치 8, 최대 학습률 0.00015, 워밍업 8단계, 코사인 감소, BF16, 시드 3182, 각 1에포크다.
- [한국지능정보사회진흥원 사업 결과물인 AI Hub 주소 음성 데이터](https://www.aihub.or.kr/aihubdata/data/view.do?aihubDataSe=realm&currMenu=115&dataSetSn=71556&topMenu=100)에서 학습 라벨 400,704건, 검증 라벨 50,089건과 동의어 표제어 1,100건을 확인했다. 중복 제거 후 대화는 학습 378,975건과 검증 35,874건이다. 이 중 주소 표현이 발화에 그대로 있는 자료를 학습 400건, 평가 100건으로 선별했다. 대응 주소와 화자 프로필, 좌표는 모델 입력에 포함하지 않았다. 동의어 자료는 학습에서 제외했다.
- 브이월드 지오코더의 주소 유형과 요청 형식만 참조했다. API 응답을 수집하지 않았다. 공개 한국어 대화 및 지명도 별도 보관하며 이번 학습에 섞지 않았다.

## 재현 명령

[README](README.md)를 참고해 자료와 모델을 준비한다. 환경이 준비되어 있으면 가상환경 생성과 패키지 설치를 생략한다. 같은 번호의 출력이 있으면 새 버전을 지정한다. 두 버전은 각각 기본 모델에서 시작한다. 첫 실행에서 사용한 모델 캐시 준비 코드는 저장소에 옮기면서 리비전 상수를 학습기와 공유하도록 정리했다.

```powershell
# Python 3.12가 설치된 PC에서 같은 CUDA 빌드와 고정 패키지를 준비한다.
py -3.12 -m venv build\cuda
$py = '.\build\cuda\Scripts\python.exe'
& $py -m pip install torch==2.10.0 torchvision==0.25.0 --index-url https://download.pytorch.org/whl/cu128
& $py -m pip install -r requirements-windows.lock
.\scripts\init-data.ps1
$env:PYTHONUTF8='1'
$env:UNSLOTH_COMPILE_DISABLE='1'
$env:CUDA_VISIBLE_DEVICES='0'
& $py -X utf8 -m unittest -q
& $py -X utf8 train_lora.py --mixed --tag v0.2.0 --epochs 1 --batch 4
& $py -X utf8 eval_tool_calling.py --mixed --tag v0.2.0 --batch 16
& $py -X utf8 eval_tool_calling.py --challenge --tag v0.2.0 --batch 16
& $py -X utf8 train_lora.py --mixed --diverse --tag v0.2.1 --epochs 1 --batch 4
& $py -X utf8 eval_tool_calling.py --mixed --suite --tag v0.2.1 --batch 16
```

`--challenge`와 `--suite`는 보강 학습 커밋의 평가기에서 지원한다. `--suite`를 쓰려면 `collect.py`로 생성한 `chatbot-v1/legal.jsonl`이 필요하다. 외부 원본이 갱신되거나 GPU 연산 환경이 바뀌면 결과가 달라질 수 있다.

| 버전 | 학습 건수 | 단계 | 학습 시간 | 평균 학습 손실 | 최대 GPU 할당량 |
| --- | ---: | ---: | ---: | ---: | ---: |
| v0.2.0 | 1,296 | 162 | 69.95초 | 0.2004 | 6,221 MiB |
| v0.2.1 | 2,496 | 312 | 127.90초 | 0.1218 | 6,368 MiB |

각 버전의 `outputs\버전\adapter\adapter_model.safetensors`는 23,631,240바이트이며 마지막 체크포인트와 바이트 단위로 일치했다. 다음은 SHA-256이다.

| 버전 | 해시 |
| --- | --- |
| v0.2.0 | `ff11c95baa2ccefb56599e440b0e8f6624e98049b1b11fa3922c3c119216f2cc` |
| v0.2.1 | `a9ab9abec180ad0001dbfd497a076d27e9699188616177d051a820ce3c982ee7` |

## 평가 결과

| 문항 | 기본 모델 | v0.2.0 | v0.2.1 |
| --- | ---: | ---: | ---: |
| 도구 호출 224건의 도구명 일치 | 15 | 224 | 224 |
| 같은 224건의 인자까지 일치 | 0 | 224 | 224 |
| AI Hub 주소 표현 100건의 문자열 일치 | 85 | 96 | 98 |
| 변형 문형 40건의 도구명 일치 | 7 | 16 | 40 |
| 같은 40건의 인자까지 일치 | 0 | 12 | 35 |
| 보강 학습 후 추가한 32건의 도구명 일치 | 1 | 미측정 | 28 |
| 같은 32건의 인자까지 일치 | 0 | 미측정 | 28 |

v0.2.1은 기존 GIS 도구 800건, 도로명 96건, 주소 표현 400건과 1,200개 추가 합성 문항으로 학습했다. 평가 396건과 학습 2,496건을 합쳐 공백을 제거한 질문이 모두 고유했다. 도구 호출은 JSON으로 읽어 도구명과 인자 전체를 비교했다. 기본 모델에는 프로젝트 전용 도구 목록과 인자 예시를 따로 제공하지 않았으므로 해당 점수는 전용 형식 준수에 관한 비교다. 실제 검색 결과의 정확도나 자유 대화 품질은 별도로 확인해야 한다.

기본 평가에는 합성 문형이 반복된다. 40개 변형 문항의 실패 유형은 보강 학습을 설계할 때 참고했다. 보강 후 처음 사용한 추가 평가 32건은 행정안전부 법정동명과 코드를 기반으로 하되 지번은 가상으로 작성했다. 두 추가 평가 모두 문항 수가 작고 실제 고객 발화와 차이가 있다.

- 변형 문항에서 검색 후 추출을 요청한 8건 중 5건은 도구명은 맞고 인자가 달랐다.
- 새로운 문형에서는 법정동 코드와 여러 지번 범위를 함께 제시한 4건에 모두 잘못된 도구를 선택했다.
- 실서비스에서 쓰기 전에 복합 요청과 지번 범위 파싱을 보강하고 새 평가 자료를 확보한다. 이 실행으로 모델을 서버에 배포하거나 기존 서비스를 변경하지 않았다.
