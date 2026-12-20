# 로컬 합성 데이터와 모델 평가

69단계 [지형 질문 분류](terrain_samples.py)는 로컬 Qwen3 4B의 독립 어댑터로 실험한다. 실제 표고 또는 사용자의 지형 경로는 학습하지 않는다.

[학습 코드와 실험 결과](TRAINING.md)에서 버전별 환경과 재현 명령을 확인할 수 있다. 65단계의 Qwen3 4B 이동량 질문 분류 실험은 로컬 전용이다. 시군구·주차 어휘와 합성 문장을 사용한다. 통계 수치, 학습 자료, 어댑터는 공개하지 않으며 기존 필지와 경로 모델을 유지한다.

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

## OpenMausBot 연결

[두 도구의 등록·사용·검증 방법](OPENMAUSBOT.md)을 참고한다. 경로용 v0.4.1과 필지용 v0.5.0 어댑터로 한국어 질문을 해석한다. 로컬 표준 입출력으로 조건만 반환한다. 공개 웹의 기존 동작과 독립적으로 사용할 수 있다.

## 필지 분석 모델

[학습 코드와 평가 기록](TRAINING.md#spatial)에서 법정동 자료 수집, 분할, Qwen 4B 학습과 실행 방법을 확인할 수 있다. 기본 공개 분석은 브라우저만 사용한다. 이 PC의 Qwen을 선택하면 필지 질의에 v0.5.0, 최단거리 질의에 v0.4.1을 적용한다. 파일과 도형은 로컬 모델에 보내지 않는다.

## AI Hub 주소 자료의 국내 변환

한국지능정보사회진흥원 사업 결과물인 [AI Hub 주소 음성 데이터](https://www.aihub.or.kr/aihubdata/data/view.do?aihubDataSe=realm&currMenu=115&dataSetSn=71556&topMenu=100)는 별도 이용 신청과 승인이 필요하다. 이용 서약에 따라 승인된 국내 학습 환경에서만 처리한다. 외부 API, 공개 저장소 및 웹 검색용 색인에 넣지 않는다. 개인정보 발견 시 이용을 중단하고 AI Hub 신고와 삭제 등 서약상 절차를 따른다.

승인된 계정의 공식 전송기로 학습·검증 라벨 각 17개와 동의어 ZIP 1개를 `datasets\aihub-71556`에 임시 수신한다. 음성 원본은 선택하지 않는다. `aihub.py`는 인증이나 다운로드를 하지 않는다. 압축 내용을 디스크에 풀지 않고 전사문, 주소 표현, 대응 주소 및 동의어를 `datasets\address-71556-v1`에 분리해 쓴다. 화자 프로필은 제외한다. 발화자 역할을 임의로 지정하지 않는다. 검증 후 임시 압축본은 별도로 정리한다.

```powershell
.\scripts\init-data.ps1
python aihub.py
python aihub.py --check
python aihub.py --clean
python aihub.py --clean --check
```

## NVIDIA GPU에서 학습하기

코드와 가상환경은 D:에 두고 모델과 데이터는 E:에 둔다. 학습 직전 E: 드라이브에 오류가 없는지 확인한다. 외부 전송과 모델 공개를 사용하지 않는 국내 PC에서 실행한다. 학습 대상은 도구 선택과 인자 작성, 발화에 있는 주소 표현 추출이다. 좌표 예측과 범용 질의응답은 별도 작업이다.

Windows의 NVIDIA RTX 5070 12GB에서 Python 3.12, CUDA 12.8용 PyTorch와 Unsloth로 검증한 구성이다. 다른 GPU의 경우 [PyTorch 설치 안내](https://pytorch.org/get-started/locally/)를 확인한다. 아래에서 가상환경 생성은 최초 1회만 실행한다. PyTorch의 선택 확장과 xFormers를 불러오지 못해 기본 연산을 사용한 환경이다.

```powershell
py -3.12 -m venv build\cuda
$py = '.\build\cuda\Scripts\python.exe'
& $py -m pip install torch==2.10.0 torchvision==0.25.0 --index-url https://download.pytorch.org/whl/cu128
& $py -m pip install -r requirements.txt
.\scripts\init-data.ps1
& $py cache_model.py
& $py generate.py
```

`cache_model.py`는 [Qwen3 4B Instruct 2507 공개 4비트 모델](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-unsloth-bnb-4bit)의 고정 리비전에서 가중치와 토크나이저만 받는다. 각 파일을 저장하기 전에 모델 저장소의 SHA-256 또는 Git 객체 해시와 대조한다. 학습과 평가는 이 사본을 사용한다.

### AI Hub 주소 표현을 포함한 학습

승인받은 라벨 ZIP이 `datasets\aihub-71556`에 있거나 공식 전송기로 `E:\geo_ai_data\130.주소 음성 데이터\01-1.정식개방데이터`에 전송한 경우에 실행한다. 음성 원천데이터는 읽지 않는다. 이미 변환한 폴더가 있으면 해당 명령 뒤에 `--check`를 붙여 검사한다.

```powershell
& $py aihub.py
& $py aihub.py --clean
& $py train_lora.py --mixed --check
& $py train_lora.py --mixed --tag v0.2.0 --epochs 1 --batch 4
& $py eval_tool_calling.py --mixed --tag v0.2.0 --batch 16
```

`--clean`은 검증 자료부터 읽고 공백을 제외한 전체 전사 또는 주소 표현과 대응 주소 쌍이 같은 행을 제외한다. `address-71556-v1`은 보존하고 `address-71556-clean-v1`을 새로 만든다. 학습에 쓸 주소는 발화에 직접 등장하는 문자열만 허용하고 연락처·상세 호수 등 일부 패턴을 제외한다. 질문과 정답은 두 분할에서 중복되지 않는다. 개인정보 필터는 완전한 비식별화를 보장하지 않는다. 행정구역이나 현행 좌표를 모델이 추정하는 데 사용하지 않는다.

| 학습 항목 | 학습 | 평가 | 근거 |
| --- | ---: | ---: | --- |
| GIS 도구 호출 | 800 | 200 | 기존 가상 도구 요청과 정답 |
| 도로명 검색 | 96 | 24 | [브이월드 지오코더](https://www.vworld.kr/dev/v4dv_geocoderguide2_s001.do)의 ROAD 입력 형식과 가상 도로명 |
| 주소 표현 추출 | 400 | 100 | 한국지능정보사회진흥원 사업 결과물인 AI Hub 주소 음성 데이터의 발화·표현 라벨 |

`--mixed`를 학습과 평가에서 모두 빼면 기존 합성 자료만 사용한다. 모델은 사용자 발화에 대한 응답 토큰에만 손실을 계산한다. 학습 버전은 새로 지정해야 하며 기존 가중치를 덮어쓰지 않는다. 기본 엔진은 Unsloth이며 `--engine peft`로도 실행할 수 있다. 평가 시 같은 로컬 기본 모델과 어댑터를 적용한 모델에 같은 문항을 입력하며 원문은 출력하지 않는다.

배포 전 도구 선택과 인자 정확도, 주소 표현 일치율, 미지원 요청 거절 여부 및 실사용 질의의 성능을 검토한다. 승인 범위와 운영 환경을 확인한 뒤 `outputs/버전/adapter` 안의 가중치와 어댑터 설정만 호환되는 국내 추론 서버에 반영한다. 모델 번호와 어댑터 버전을 함께 고정하고 검증 후 LLM_MODEL을 변경한다. 퇴행 시 이전 버전으로 복원한다. 학습 자료, 캐시와 체크포인트는 GitHub로 보내지 않는다.
