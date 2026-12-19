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

<a id="route-chat"></a>

## 최단거리 챗봇 실행과 추가 학습

학습 환경이 있는 Windows PC에서 AI 저장소의 아래 명령을 실행한다. 창을 닫거나 Ctrl+C를 누르면 추론이 종료된다. 외부에 이 포트를 열지 않는다.

```powershell
.\scripts\start-route-chat.ps1
```

[웹 작업실](https://geo-workbench-33r.pages.dev/)에서 **AI 브리핑 → 최단거리 챗봇 → 한국어 LLM**을 선택한다. 브라우저가 이 사이트에서 로컬 네트워크에 연결할지 물을 수 있다. 전국망은 **전국 표준노드링크 열기**를 누른다. 가상 예제와 직접 선택한 도로망은 기본 입력으로도 계산할 수 있다.

[route_chat.py](route_chat.py)는 127.0.0.1의 18762 포트에서만 실행한다. 사이트 출처는 위 공개 주소와 http://127.0.0.1:5179 둘만 허용한다. 질문은 최대 160자로 제한하고 기록하지 않는다. `/route-intent`는 원문에 순서대로 등장하는 두 지점을 반환한다. 질문에 개인정보와 좌표를 넣지 않는다. `/road-network`는 사용자가 버튼을 누를 때 고정된 [국가교통정보센터 자료실](https://www.its.go.kr/nodelink/nodelinkRef)의 2026년 12월 1일자 파일만 받아 브라우저에 전달한다. 임의 URL을 받지 않는다. 브라우저에서 방향별 거리 합을 계산하며 회전 제한, 차량별 제약 및 교통 상황은 적용하지 않는다.

### 2026년 12월 13일 실행 기록

[route_samples.py](route_samples.py)는 가상 노드명 및 번호로 경로 호출과 거절을 생성한다. [road_pairs.py](road_pairs.py)는 국토교통부 국가교통정보센터의 전국 표준노드링크(DF_223)에서 방향별 링크 양 끝 번호를 표본 추출한다. 720개 노드를 한 번씩만 써서 300쌍과 60쌍으로 나눴다. 원본 ZIP과 좌표는 저장하지 않는다. 번호 쌍은 데이터 전용 폴더의 `datasets/its-20261201-pairs.jsonl`에만 남는다. AI Hub 주소 라벨에 적용하던 국내 학습 및 비공개 조건은 그대로 적용한다. 어댑터와 학습 자료는 GitHub나 웹 서버에 게시하지 않는다.

| 평가 또는 설정 | v0.3.0 | v0.3.1 |
| --- | ---: | ---: |
| 학습 예제 | 2,976 | 3,276 |
| 학습 단계 | 372 | 410 |
| 학습 시간(초) | 149.8 | 164.2 |
| 평균 학습 손실 | 0.1017 | 0.08405 |
| 최대 GPU 메모리(MiB) | 6,447 | 6,368 |
| 기본 GIS 인자까지 일치 | 224/224 | 224/224 |
| 주소 추출 | 100/100 | 99/100 |
| 변형 문형 | 40/40 | 36/40 |
| 추가 평가 | 31/32 | 25/32 |
| 합성 경로 요청 | 50/50 | 49/50 |
| 거절 | 10/10 | 10/10 |
| 표준 링크 노드 쌍 | 미측정 | 60/60 |

v0.3.1의 경로 및 링크 질의 120건 중 기본 모델은 정확 일치가 없었고 학습 모델은 119건이 일치했다. 이는 도구 호출과 인자에 대한 제한된 평가다. 전체 경로의 정확도나 실제 내비게이션 성능을 나타내지 않는다. 변형 브리핑 4건과 추가 평가 브리핑 4건에서 정답이 일치하지 않아 새 어댑터 사용을 경로 해석에 한정했다.

### 학습 재현

위 환경 및 혼합 데이터가 준비된 PC에서 아래 명령을 실행한다. 기존 출력 폴더는 보호되므로 재학습 때는 두 명령의 태그를 같은 새 버전으로 바꾼다. 각 버전은 같은 고정 기본 모델에서 새로 시작한다. v0.3.0은 아래 학습·평가 명령에서 `--road-pairs its`만 제외한 구성이다.

```powershell
.\scripts\init-data.ps1
$env:PYTHONUTF8='1'
$env:PYTHONPATH="$PWD"
$env:UNSLOTH_COMPILE_DISABLE='1'
$env:CUDA_VISIBLE_DEVICES='0'
$py='.\build\cuda\Scripts\python.exe'
& $py -X utf8 -m unittest -q
& $py -X utf8 road_pairs.py
& $py -X utf8 train_lora.py --mixed --diverse --routes --road-pairs its --tag v0.3.1 --engine unsloth --epochs 1 --batch 4
& $py -X utf8 eval_tool_calling.py --mixed --suite --routes --road-pairs its --tag v0.3.1 --batch 16
```

이번 실행에 [국가교통DB(KTDB) 신청 자료](https://ktdb.go.kr/www/contents.do?key=202)는 포함되지 않았다. 학습이 허용된 KTDB 도로망을 확보했을 때는 I와 J 열이 있는 UTF-8 CSV로 `road_pairs.py --ktdb <링크CSV경로>`를 실행하고 두 명령에서 `--road-pairs ktdb`와 새 태그를 사용한다. 기존 표본은 덮어쓰지 않는다. 사용 허가와 버전에 맞게 별도로 관리한다.

## KTDB 전용 지역 질문 학습 v0.4.0

2026년 12월 13일에 한국교통연구원 국가교통DB [교통분석용 네트워크 구축 보고서, 표 6-4와 6-5](https://www.ktdb.go.kr/DATA/pblcte/20261020050440656.pdf#page=188)를 사용했다. 기준연도는 2024년이다. 연도별 표시 거리 차이와 증가율, 도와 군 표기의 일관성을 확인해 표의 40개 구간 중 5개를 제외했다. [추출 코드](ktdb_report.py)가 원본 해시와 표 위치를 검사한다. 원문과 좌표를 Git에 올리지 않는다.

- 같은 두 지역을 왕복하는 질문은 한쪽 분할에만 둔다. 29개 방향 구간에서 학습 174문항, 나머지 6개에서 독립 평가 12문항을 생성했다.
- Qwen3 4B를 합성 GIS 800문항, 합성 경로 480문항과 함께 1,454문항으로 1회 학습했다. ITS 및 AI Hub 원문은 포함하지 않았다. 182단계, 76.18초, 평균 손실 0.1571, 최대 GPU 6,097 MiB였다.
- 평가에서 KTDB 질문의 도구와 인자가 모두 일치한 경우는 기본 모델 0/12, 학습 모델 11/12였다. 한 문항에서 시·도가 생략되었지만 고유한 지명으로 복원되어 실제 API의 방향과 거리 일치는 12/12였다. 합성 경로는 거절 문항 포함 60/60, 기본 GIS 문항은 197/200이었다. 소규모 결과이므로 실제 서비스 전체의 정확도로 해석할 수 없다.
- 이 버전의 학습 대상은 지역명과 방향 추출이다. [조회 코드](ktdb_chat.py)가 표에 수록된 방향의 2023년과 2024년 값을 확인한다. 지역 간 보고서 수치로 개별 도로의 길이나 현재 경로를 추정하지 않는다.
- 웹에서 **AI 브리핑 → 최단거리 챗봇 → 질문 해석 방식 → KTDB 챗봇**을 선택한다. [KTDB 지역 목록](ktdb_report.py)에 없는 구간은 조회 불가로 표시한다. 같은 도시 내에 이름이 중복되면 시·도까지 입력한다.

### 실행한 명령

기존 환경 설정에 아래를 더한다. 현재 PC에서는 모델 파일을 다시 만들 필요 없이 `.\scripts\start-route-chat.ps1`로 실행할 수 있다. 학습 코드는 기존 출력을 덮어쓰지 않으므로 새로 실행할 때는 새 태그를 지정한다.

```powershell
.\scripts\init-data.ps1
$py='.\build\cuda\Scripts\python.exe'
$env:PYTHONUTF8='1'
$env:PYTHONPATH="$PWD;$PWD\build\pdf-tools"
$env:UNSLOTH_COMPILE_DISABLE='1'
$env:CUDA_VISIBLE_DEVICES='0'
.\.venv\Scripts\uv.exe pip install --python $py --target .\build\pdf-tools pdfplumber==0.11.11
& $py -X utf8 ktdb_report.py
& $py -X utf8 train_lora.py --routes --ktdb report --tag v0.4.0 --engine unsloth --epochs 1 --batch 4
& $py -X utf8 eval_tool_calling.py --routes --ktdb report --tag v0.4.0 --batch 16
```

### 전국 지역간 도로망

[KTDB 신청 자료](https://www.ktdb.go.kr/www/contents.do?key=202)의 전국 지역간 도로 네트워크는 별도로 처리한다. [ktdb.py](ktdb.py)의 `--archive`로 신청 ZIP 안의 항목을 확인하고 `--member`에 2024년 기준 EMME 파일 경로를 지정한다. 장래 계획망과 혼합하지 않는다. 방향별 자동차 링크를 읽고 센트로이드 연결 및 도보 전용 링크를 제외한다. 같은 방향의 병렬 링크는 최단 길이로 통합한다. 좌표를 제거한 그래프와 학습·평가 경로를 E 드라이브의 JSONL에 기록한다. 독립 검증은 NetworkX를 사용한다. 학습과 평가에서 `--ktdb national`을 지정하면 통행거리 표에 추가로 다중 링크 최단경로 질문을 사용한다.

## 전국 지역간 도로망 학습 v0.4.1

2026년 12월 13일에 [국가교통DB 신청 자료](https://www.ktdb.go.kr/www/contents.do?key=202) 2025-TRNT-RO-00의 2024년 기준망을 사용했다. 압축 해제한 도로망 파일과 신청 ZIP의 해당 파일이 일치했다. [변환과 검산](ktdb.py)에서 2030년과 2035년 계획망을 제외했다. 자동차 모드의 방향을 보존한 결과는 노드 41,595개와 링크 90,973개다. 센트로이드 연결을 제거했으므로 전체 레코드 수와 다르다.

[학습](train_lora.py)은 기본 모델에서 새 어댑터를 만들었다. 합성 800건, 경로와 거절 480건, 보고서 174건, 실제 도로망에서 추출한 경로 600건을 사용했다. Qwen이 질문에서 도구와 양 끝 번호를 뽑으면 [챗봇](ktdb_chat.py)이 그래프에서 최단거리를 계산한다. 경로 표본 사이에 중간 노드도 공유하지 않는다. 실시간 속도나 좌표는 모델에 넣지 않았다.

| [독립 평가](eval_tool_calling.py) | 기본 모델 완전 일치 | v0.4.1 완전 일치 |
|---|---:|---:|
| 기본 GIS | 0/200 | 200/200 |
| 일반 경로와 거절 | 0/60 | 60/60 |
| KTDB 지역명 | 0/12 | 12/12 |
| KTDB 노드 | 0/100 | 100/100 |

평가는 미리 정한 문형의 도구 호출과 인자에 한정된다. 별도로 NetworkX에서 검산한 100개의 거리도 모두 일치했다. 실도로 주행이나 임의의 자유 질의 정확도를 보장하지 않는다. 학습은 1에포크 257단계로 108.3초가 걸렸다. 최대 GPU 사용량은 6,094 MiB다. 최종 어댑터와 마지막 체크포인트의 가중치는 각각 23,631,240바이트이며 SHA-256이 일치했다.

### 재현

기존 CUDA 환경을 사용한다. 신청 ZIP의 경로를 `$zip`, 압축 해제한 2024년 .in 파일 경로를 `$original`로 지정한다. `$member`에는 첫 명령에 표시된 2024_JUNKUK_도로.in의 전체 내부 경로를 입력한다. 기존 학습망이 있으면 대조만 한다. 이미 학습한 버전이라면 두 명령에 동일한 새 태그를 쓴다.

```powershell
.\scripts\init-data.ps1
$py = '.\build\cuda\Scripts\python.exe'
$env:HF_HUB_OFFLINE = '1'
$env:HF_DATASETS_OFFLINE = '1'
& $py -X utf8 ktdb.py --archive $zip
& $py -X utf8 ktdb.py --archive $zip --member $member --original $original
& $py -X utf8 train_lora.py --routes --ktdb national --tag v0.4.1 --engine unsloth --epochs 1 --batch 4
& $py -X utf8 eval_tool_calling.py --routes --ktdb national --tag v0.4.1 --batch 16
.\scripts\start-route-chat.ps1
```

### 이 PC의 도로 정보

- [표준노드링크](https://www.its.go.kr/nodelink/nodelinkRef)는 KTDB와 별도 체계다. [로더](road_pairs.py)는 데이터 루트에 사용자가 둔 `[2026-12-01]NODELINKDATA` 폴더의 MOCT_NODE.dbf와 MOCT_LINK.dbf만 메모리에서 압축한다. 노드 1,196,087개, 링크 1,583,274개를 검증했다. 폴더가 없을 때만 기존 공식 다운로드를 사용한다.
- [교통 조회](traffic.py)는 [국가교통정보센터 교통소통정보](https://www.its.go.kr/opendata/opendataList?service=traffic)를 수동 요청할 때만 호출한다. 0.01도로 반올림한 중심에서 사방 0.01도 범위를 쓴다. 같은 범위의 성공 응답은 5분간 메모리에 보관하고 새 호출은 최소 10초 간격으로 제한한다. 월간 한도는 발급처 기준이다. 지도 파일이나 질문은 전송하지 않는다.
- 키는 현재 사용자 환경변수 `GEO_ITS_KEY` 또는 Windows DPAPI로 암호화한 사용자 파일에서 읽는다. 키가 없어도 경로 계산과 CSV 조회는 가능하다. 새 PC에서 개인 키를 설정할 때만 다음 코드를 실행한다. 기존 값을 덮어쓰지 않는다.

```powershell
$dir = Join-Path $HOME '.geo-workbench'
New-Item -ItemType Directory -Path $dir -Force | Out-Null
Read-Host 'ITS 인증키' -AsSecureString | ConvertFrom-SecureString |
    Out-File -LiteralPath (Join-Path $dir 'its.dpapi') -Encoding ascii -NoNewline -NoClobber
```

- 데이터 루트의 사용자 제공 CP949 파일은 읽기 전용으로 처리한다. 행정안전부_상습 결빙구간.csv 3,112행 중 7행은 양 끝점이 같고, 380행은 근사 직선거리가 신고 길이의 115%에 100m를 더한 값보다 길다. 이 기준은 이 프로젝트의 보수적 필터다. 나머지 2,725행 중 조회 중심 10km 이내의 가까운 끝점 최대 6개를 표시한다. 노선상의 실제 최근접점과는 다르다.
- 안개취약.csv 6행은 이정과 구간명이 있고 좌표가 없다. 노선별 목록으로만 쓴다. 두 파일 모두 현재 발생 여부나 비발생 대조군을 제공하지 않아 위험 예측 학습에 쓰지 않았다. 사용자가 선택한 경우에만 로컬 조회 결과를 브라우저에 보낸다. 파일 교체 후에는 서비스를 다시 실행한다.

<a id="spatial"></a>
## 11단계 · 필지 조건 해석 v0.5.0

2026년 12월 13일에 이 PC의 RTX 5070에서 Qwen3 4B Instruct 2507을 Unsloth 4비트 QLoRA로 학습했다. 기존 경로 어댑터를 갱신하지 않고 같은 기본 모델에서 별도 어댑터를 만들었다. 원본과 가중치는 외장하드에 남겨 두었다.

### 자료와 분할

- [질문 생성 코드](spatial_samples.py)는 외장하드에 수집해 둔 [행정안전부 법정동코드](https://www.code.go.kr/stdcode/regCodeL.do) 기반 legal.jsonl에서 동·리 명칭을 골랐다. 후보 명칭은 학습 16,484개와 평가 1,940개다. 하위 지명이 같은 자료는 한 분할에만 배치했다. 웹 방문자의 대화, 신상 정보, 좌표와 AI Hub 발화는 추가하지 않았다.
- 새 질문은 학습 1,200건과 평가 200건이다. 레이어 전체·현재 화면·지도 중심·직전 위치·지정 장소의 범위에 따라 개수·합계·평균·최대와 면적 조건을 조합했다. 자료 삭제·공유와 소유자 요청 등을 거절하는 사례도 포함했다. 출처와 입력 파일 해시를 JSONL에 함께 기록하고 학습과 평가 전에 원본을 다시 읽어 검증한다.
- 기존 GIS 800건, 일반 경로 480건, KTDB 통행거리 문답 174건과 신청 승인된 2024년 기준망 경로 600건을 더했다. 전체 학습 3,254건, 별도 평가 572건이다. 한 에포크 407단계, 185.1초, 평균 손실 0.08112, 최대 GPU 메모리 6,582MiB였다. 최종 가중치 23,631,240바이트와 407단계 체크포인트의 SHA-256이 일치했다.

### 같은 입력에 대한 도구 선택과 인자 평가

| 구분 | 기본 모델 도구 | 기본 모델 완전 일치 | v0.5.0 도구 | v0.5.0 완전 일치 |
|---|---:|---:|---:|---:|
|기존 GIS|9/200|0/200|200/200|200/200|
|일반 경로·거절|12/60|0/60|59/60|52/60|
|KTDB 지역명|0/12|0/12|12/12|10/12|
|KTDB 노드|25/100|0/100|100/100|100/100|
|필지 조건·거절|1/200|0/200|200/200|195/200|

완전 일치는 지정한 도구명과 모든 인자가 JSON 객체로 일치하는 경우다. 기본 모델은 이 형식의 예시를 학습하지 않았다. 결과는 합성 문형에 대한 형식 준수와 인자 추출을 평가하며, 임의 한국어 질의의 정답률이나 경계 측량 정확도를 의미하지 않는다. 필지 평가 중 전체·화면·지정 장소는 각 32/32, 지도 중심 30/32, 직전 위치 29/32, 거절 40/40이었다. 평가 문형은 학습과 유사하고 다른 수치와 지명, 별도 말끝을 사용했다.

기존 v0.4.1이 일반 경로 60/60, KTDB 지역명 12/12를 기록했으므로 [로컬 추론기](route_chat.py)는 경로용 v0.4.1을 유지한다. 필지용 v0.5.0은 별도 요청에서만 선택한다. 두 어댑터는 기본 모델 한 개를 공유하며 요청 처리 중에는 다른 요청이 어댑터를 바꾸지 못하게 했다. 필지 어댑터가 없거나 허용한 응답 구조와 다르면 계산을 거절한다.

### 재현과 실제 사용

[로컬 CUDA 환경](#route-chat)과 기존 v0.4.1용 GIS·KTDB 자료, chatbot-v1이 필요하다. 최초 한 번만 생성 옵션을 사용한다. 같은 버전의 학습을 다시 시도하면 중단되므로 재실험 시 학습과 평가에 동일한 새 태그를 사용한다.

```powershell
. .\scripts\init-data.ps1
$py = '.\build\cuda\Scripts\python.exe'
$env:HF_HUB_OFFLINE = '1'
$env:HF_DATASETS_OFFLINE = '1'
if (-not (Test-Path -LiteralPath "$env:GEO_DATASETS_DIR\spatial-v1")) {
    & $py -X utf8 spatial_samples.py --create
}
& $py -X utf8 spatial_samples.py
& $py -X utf8 train_lora.py --routes --ktdb national --spatial --tag v0.5.0 --engine unsloth --epochs 1 --batch 4
& $py -X utf8 eval_tool_calling.py --routes --ktdb national --spatial --tag v0.5.0 --batch 16
```

이미 두 버전이 있다면 AI 저장소에서 **.\scripts\start-route-chat.ps1**만 실행한다. [공간분석](https://geo-workbench-33r.pages.dev/#chat)에서 “전체 1000㎡ 이상 필지 개수”를 입력해 대상 레이어를 고른다. “이 PC의 Qwen으로 조건 대조”를 선택하고 실행하면 로컬 서버가 질문만 받는다. 브라우저가 독립적으로 해석한 값과 일치해야 브라우저에서 JSTS로 계산한다. 선택하지 않으면 로컬 모델을 호출하지 않는다.

실제 Chrome에서 필지 계산과 전국 표준노드링크 경로를 연이어 검증했다. 별도의 예문 다섯 개 중 “여기 반경 500m 필지 면적 합계”는 로컬 모델이 거절했다. “여기 반경 500m에 걸치는 필지 면적 합계”로 바꾸자 중심·반경·교차·합계를 정확히 반환했다. 정수 단위를 쓰고 교차와 전체 포함을 구분한다.

## 65단계 로컬 모바일 이동량 도구 선택 v0.6.0

[질문 생성기](mobility_samples.py)는 국가데이터처(2026) [KOBIGS 통신 모바일 인구이동량](https://data.mods.go.kr/nowcast/bigDataDwnOrgDt.do?menuId=6&searchDvsn=1&subMenuId=1) 유입·유출 엑셀의 네 번째 시군구 표에서 **시도, 시군구, 주차구분**만 뽑아 합성 문장에 넣는다. 두 파일 모두에 있는 지역·주차 조합을 사용한다. SK텔레콤 통신자료 기반 주차별 일평균 이동 건수는 고유 인원이나 실시간 위치가 아니다. 관내·관외·합계 숫자는 [엑셀 검증기](mobility_data.py)가 일치 여부를 확인하며 학습과 정답에서 제외한다.

- 응답은 유입(in), 유출(out), 순이동(net, 유입에서 유출을 뺀 값), 두 방향(both) 가운데 하나를 요청하는 도구 JSON 또는 거절(refuse)이다. 지역과 주차는 질문 원문에서 확인하고 실제 수치는 로컬 원본을 조회해야 한다. 그럴듯한 숫자나 임의의 명령을 답으로 사용하지 않는다.
- 문형과 하위 지명, 주차를 분리한다. 각 유형별 학습 200건, 별도 평가 40건으로 합계 1,000건과 200건이다. 일반 GIS와 도로망 학습을 섞지 않으며 기존 어댑터를 변경하지 않는다.
- 원본, 학습·평가 JSONL, 가중치는 외장하드에서만 관리한다. 웹 배포와 외부 업로드는 하지 않는다. 입력 재검사는 지역·주차 조합의 해시와 생성 문항을 대조한다. 숫자 통계의 개정 여부는 이 해시로 판별할 수 없다.

### 이번 실행 결과

2026년 12월 19일에 두 지역 표의 공통 지역·주차 조합 51,703개를 확인했다. 여기에는 지역 표기 289종과 주차 205개가 있다. 시기에 따라 명칭과 경계가 달라질 수 있어 지역 표기 수를 특정 시점의 행정구역 개수로 해석하지 않는다.

RTX 5070에서 별도 QLoRA 어댑터를 1회 학습했다. 전체 125단계에 70.22초, 평균 손실 0.09156, 최대 GPU 할당량 7,290MiB였다. xFormers 대신 PyTorch 어텐션으로 실행했고 Unsloth가 학습 중 고정 가중치 연산을 INT8로 전환했다. 최종 어댑터와 125단계 체크포인트의 가중치 파일은 각각 23,631,240바이트였고 SHA-256이 일치했다.

| 채점 기준 | 기본 모델 | v0.6.0 |
|---|---:|---:|
| 도구명 일치 | 162/200 | 192/200 |
| 도구명·인자 완전 일치 | 40/200 | 192/200 |
| 유입·유출·순이동·양방향 각각 완전 일치 | 각 0/40 | 각 40/40 |
| 거절 완전 일치 | 40/40 | 32/40 |
| 응답에 숫자 문자가 없음 | 59/200 | 200/200 |

합성 평가에서 지표 선택은 개선됐지만 거절해야 할 8건에서 오답이 났다. 모델의 도구 선택만으로 조회를 승인하지 않는다. 도구와 인자, 지역·주차, 요청 범위를 별도로 검증해야 한다. 숫자 문자 유무 검사는 한글 수사나 사실성을 판정하지 않는다. 이 점수는 실제 사용자 질문의 지명 해석이나 통계값 자체의 정확도를 측정하지 않는다.

### 오프라인 재현

기존 로컬 GPU 환경과 검증된 Qwen3 4B 4비트 캐시가 필요하다. 데이터 루트에 원본 유입·유출 시군구 엑셀을 각각 한 개씩 둔다. 새로 학습할 때는 비어 있는 버전으로 변경하며 검증만 할 때는 학습 명령을 생략한다.

~~~powershell
. .\scripts\init-data.ps1
$env:PYTHONUTF8='1'
$env:HF_HUB_OFFLINE='1'
$env:HF_DATASETS_OFFLINE='1'
$py = '.\build\cuda\Scripts\python.exe'
$tag = 'v0.6.0'
if (-not (Test-Path -LiteralPath "$env:GEO_DATASETS_DIR\mobility-v1")) {
    & $py -B -X utf8 mobility_samples.py --create
}
& $py -B -X utf8 train_lora.py --mobility --tag $tag --engine unsloth --epochs 1 --batch 4
& $py -B -X utf8 eval_tool_calling.py --mobility --tag $tag --batch 16
~~~

### 주차별 증감 질문 보강 v0.6.1

v0.6.0 평가에서 확인한 주차별 유입 변화와 거절 오류를 줄이기 위해 기존 훈련용 시군구·주차 안에서 다섯 유형을 각 160건씩 추가했다. 기존 JSONL의 1,000문항을 검증한 뒤 메모리에서 800문항을 추가한다. 기본 4비트 모델에서 새로 시작해 1,800건을 1회 학습했다. RTX 5070에서 225단계에 115.8초, 평균 손실 0.04519, 최대 할당량 7,425MiB였다. 최종 어댑터와 체크포인트의 가중치 파일은 각각 23,631,240바이트로 SHA-256이 일치했다.

| 도구와 인자 완전 일치 | v0.6.0 | v0.6.1 |
|---|---:|---:|
| 기존 검증 200건 | 192 | 191 |
| 그중 유입 / 유출 / 순이동 / 양방향 / 거절 (각 40건) | 40 / 40 / 40 / 40 / 32 | 40 / 40 / 40 / 38 / 33 |
| 주차별 변화 및 거절 25건 | 21 | 25 |
| 추가로 분리한 일상 표현 50건 | 45 | 50 |

두 번째 모델은 기존 검증에서 두 방향을 요구한 2건과 거절 7건을 틀렸다. 모델의 입력에 들어가지 않았던 [별도 표현 50개](test_mobility_holdout.py)는 유형별 10개이며 그중 6개씩은 주차 변화 관련 표현이다. 기존 200건과 25건의 결과는 보강 방향을 정할 때 참고했다. 별도 50건은 두 모델의 학습 문형에 포함하지 않았다. 모든 실험 문항은 합성 문장이다. [추가 평가](mobility_check.py)는 검증기가 지역과 주차를 지정하며 모델은 지표 또는 거절을 선택한다. 관외 조건은 검증 문장의 표현으로 확인한다. 자유 입력에서 지명과 시점을 추출하거나 일반 이용자의 요청에 안전하게 응답하는 능력은 따로 확인해야 한다.

[로컬 대조](mobility_check.py)는 시군구별로 관내와 관외를 더한 값을 두 원본 합계 열과 독립적으로 확인한다. 순이동은 관외 유입에서 관외 유출을 뺀다. 동일 명칭에 두 방향과 직전 수록 주차가 모두 있는 51,414건의 증감을 대조했다. 공통 관내 이동은 한 번만 계산하고 이전 값이 없으면 증감을 비운다. 자료에 실린 주차 구분을 따르며 월 전환은 앞 달의 마지막 수록 주차가 4 또는 5일 때만 비교한다. 행정구역 개편 전후의 경계를 재구성하거나 빠진 주차를 보간하지 않는다.

앞의 오프라인 재현 환경을 사용한다. 기존 버전을 덮어쓰지 않으므로 저장된 모델은 평가만 실행한다.

~~~powershell
& $py -B -X utf8 train_lora.py --mobility --weekly --tag v0.6.1 --engine unsloth --epochs 1 --batch 4
& $py -B -X utf8 eval_tool_calling.py --mobility --tag v0.6.1 --batch 16
& $py -B -X utf8 mobility_check.py --tag v0.6.0
& $py -B -X utf8 mobility_check.py --tag v0.6.1
~~~
