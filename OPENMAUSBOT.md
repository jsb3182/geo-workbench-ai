# OpenMausBot에서 로컬 GIS 질문 해석 도구 사용하기

두 도구는 현재 PC의 Qwen3-4B-Instruct-2507에 학습한 어댑터를 연결한다. 도구는 분석 조건을 추출한다. 도로망 탐색과 실제 필지 집계는 [기존 공간분석 화면](https://geo-workbench-33r.pages.dev/#chat)에서 수행한다. OpenMausBot이 현재 브라우저의 레이어나 지도를 자동으로 읽거나 변경하지 않는다.

|도구|로컬 어댑터와 입력 예|응답|
|---|---|---|
|`gis_route_conditions`|v0.4.1 · 서울역에서 용산역까지 최단거리 알려줘|출발지와 도착지가 질문에 나타난 순서와 문자 위치|
|`gis_parcel_conditions`|v0.5.0 · 지도 중심 반경 500m에 걸치는 필지 면적 합계 알려줘|중심점 기준, 반경 500m, 교차하는 필지, 면적 합계|

## 시작 전 확인

- Windows에서 [학습 환경](TRAINING.md)과 같은 저장소의 `build\cuda\Scripts\python.exe`, 기존 모델 캐시와 두 어댑터가 필요하다. [설정 생성 스크립트](scripts/openmausbot-config.ps1)는 현재 저장소의 절대 경로를 사용한다. 저장소를 옮기거나 브랜치를 바꾸면 서버 파일과 경로를 다시 확인한다.
- OpenMausBot이 선택한 모델에 대화 내용을 보낼 수 있다. 먼저 [모델 공급자](https://github.com/milind-soni/OpenMausBot/blob/main/apps/docs/content/docs/providers/model-providers.mdx)를 확인하고 개인 공간자료를 다룰 때는 로컬 모델과 전용 봇을 사용한다. 모델이나 에이전트의 이용료는 별도다. GPU를 점유하는 다른 Qwen 인스턴스는 동시에 실행하지 않는 편이 좋다.
- 서버는 표준 입출력으로 통신한다. 외부 서버 등록이나 HTTP 포트, 브이월드·ITS 키가 필요 없다. 원본 좌표, 상세 주소, 지번, 연락처, 인증 정보는 질문에 입력하지 않는다. 서버의 입력 제한을 개인정보 탐지 수단으로 의존해서는 안 된다.

## 앱에 연결

1. 저장소에서 PowerShell을 열고 아래 명령으로 가져올 JSON을 출력한다. 기존 앱 설정과 비밀값은 읽거나 변경하지 않는다.

```powershell
.\scripts\openmausbot-config.ps1
```

2. [OpenMausBot의 사용자 지정 MCP 서버 안내](https://github.com/milind-soni/OpenMausBot/blob/main/docs/custom-mcp-servers.md)를 확인한다. 새 서버는 기본값에 따라 다른 봇에도 보일 수 있다. 실행 중인 작업을 멈추고 각 봇의 **Tools → Access → MCP servers**에서 허용할 서버를 명시적으로 고른다. 다른 봇에서는 모든 서버 자동 사용을 꺼 둔다.
3. **Plugins → MCP servers → Add server**에서 출력한 JSON 전체를 붙여 넣는다. 실행 파일과 인수가 이 PC의 Python과 `workbench_mcp.py`를 가리키는지 확인한다. 두 도구가 연결되면 전용 봇에서만 `geo-workbench`를 허용한다. 앱이나 봇의 파일·화면·셸 권한은 이 도구에 필요하지 않다.
4. 봇에 “gis_parcel_conditions로 ‘현재 화면 안에 있는 필지 개수 알려줘’의 조건만 확인해 줘”라고 요청한다. 첫 추론에서만 해당 프로세스가 모델을 불러온다. 프로세스가 새로 시작하면 다시 준비 시간이 든다. 연결을 해제하려면 같은 서버 목록에서 끄거나 삭제한다.

## 결과 읽기

각 도구에 `question` 문자열 한 개를 전달한다. 한글을 포함한 최대 160자 문장을 사용한다. 숫자는 정수 거리(m, km, 미터, 킬로미터) 또는 면적(㎡, m², 제곱미터)으로만 입력한다. 면적은 이상·이하 중 하나로 지정한다. 조건이 잘못되거나 모델이 질문에 없는 수치를 제시하면 확인을 요청한다.

- `origin_span`, `destination_span`, `place_span`에는 지명 원문 대신 공백을 양끝에서 제거한 질문의 문자 위치를 넣는다. 0부터 세고 끝 위치는 포함하지 않는다. 첫 번째 예에서 출발지는 [0, 3), 도착지는 [6, 9)다.
- 필지 범위는 전체, 화면, 지도 중심, 이전 위치 또는 지정 장소로 해석한다. `relation`은 교차 또는 완전 포함이며 `metric`은 개수·합계·평균·최대 중 하나다. 위치와 집계 방식은 사용자가 확인한다.
- `requires_confirmation: true`와 `calculated: false`를 확인한다. 실제 거리, 면적, 소유자 정보나 지도 객체는 응답하지 않는다. 한 프로세스에 한 건씩 추론하며 취소한 요청의 결과는 버린다. 이미 시작한 GPU 작업은 종료까지 시간이 걸릴 수 있다.

## 웹에서 계산하기

[공간분석 챗봇](https://geo-workbench-33r.pages.dev/#chat)에서 **OpenMausBot 결과 대조**를 선택한다. 도구에 전달한 원래 질문과 도구가 반환한 조건 객체를 각각 입력한다. 응답에서 `structuredContent` 객체 또는 `content[0].text`의 JSON 본문만 사용한다. 서버 설정, 대화 기록, 모델의 설명과 인증키를 붙여 넣지 않는다.

브라우저가 원문에서 독립적으로 해석한 내용과 조건이 일치할 때만 확인 화면이 열린다. 두 지명은 문자 위치로만 대조하므로 같은 길이의 다른 지명을 구별하는 서명은 아니다. 최단거리라면 출발지와 도착지 순서를, 필지라면 자료와 범위·집계 기준을 직접 확인한 뒤 **분석 실행**을 누른다. 해석이 다르면 원문을 고쳐 다시 대조하거나 대조를 끄고 질문을 직접 입력한다. 웹에서 OpenMausBot을 실행하거나 PC에 연결하지 않는다.

## 재검증

PowerShell 7.2 이상에서 다음을 실행한다. 첫 번째는 모델을 올리지 않고 초기 연결과 도구 목록을 확인한다. 두 번째는 설정 생성기가 지정한 Python에서 로컬 GPU로 두 어댑터를 번갈아 사용하고 예상한 네 응답을 비교한다.

```powershell
.\tests\test-openmausbot.ps1
.\tests\test-openmausbot.ps1 -Gpu
```

- 2026년 12월 17일 기준 AI 단위 시험 62개, 설정 생성·기동 시험, GPU 질문 4건이 통과했다. PyTorch 2.10.0 환경에서 선택적 C++ 확장과 버전이 맞지 않는 경고가 있었지만 추론은 완료됐다. 기존 패키지를 교체하지 않았다.
- [등록 검사](https://github.com/milind-soni/OpenMausBot/blob/main/server/mcp-probe.ts)와 [채팅 클라이언트](https://github.com/milind-soni/OpenMausBot/blob/main/server/drivers/chat-mcp-tools.ts)가 쓰는 2025-06-18과 2024-11-05 프로토콜을 확인했다. 채팅 통신 클래스만 분리하고 프로세스 실행·종료와 주변 유틸리티를 시험용으로 연결해 검증했다. 외부 앱 코드는 이 저장소에 포함하지 않았다. 이 시험에 데스크톱 앱 전체와 모델 공급자 계정은 포함되지 않는다.
- 시험 PC에서 두 도구를 확인하기까지 약 53ms, 모델을 준비하고 첫 경로 조건을 받기까지 약 77초, 같은 프로세스에서 다음 응답까지 건당 약 2~3초가 걸렸다. 이는 한 번의 측정값이다.
