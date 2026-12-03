# AI Quant Platform V3

국내·미국 주식과 가상자산의 캔들 차트에 근거 기반 한국어 금융 질의응답을 연결한 포트폴리오 프로젝트입니다.

## 종목 리포트

현재 선택 메뉴의 미국 주식 3개, 한국 주식 4개, 가상자산 2개에서 **최신 AI 리포트 생성**을 사용할 수 있습니다. 리포트는 투자 논거, 실적 또는 시장 성과, 밸류에이션, 경제·금융 이슈와 정책, 향후 촉매, 판단을 바꿀 조건을 보여줍니다. 근거에는 관측일 또는 공시일과 원문 링크를 표시합니다.

AAPL을 선택하면 공식 발표와 SEC 10-K에 근거한 **2026 회계연도 공시 분석**도 볼 수 있습니다. 네 분기 실적과 2026년 12월 2일 종가를 사용한 밸류에이션이 담긴 기준일 고정 리포트입니다.

`.env`에 `RESEARCH_ENABLED=true`와 기존 답변 모델 설정을 입력합니다. 미국 주식용 `RESEARCH_SEC_USER_AGENT`에는 앱 이름과 운영자 연락처를 입력합니다. 예시 값은 `QuantResearch contact@example.com`입니다. 한국 주식용 `RESEARCH_DART_API_KEY`에는 [OpenDART](https://opendart.fss.or.kr/)에서 발급한 키를 입력합니다. Docker Compose를 사용하면 환경변수를 반영하도록 API 컨테이너를 다시 생성합니다.

`POST /api/research/report/{symbol}?market=us_stock|kr_stock|crypto`는 SEC EDGAR 연간·분기 XBRL, OpenDART 해당 연도 정기보고서, 또는 가상자산 일봉을 종목 유형에 맞춰 사용합니다. 미국 주식의 과거 이익 배수는 일봉 가격을 최근 회계연도 희석 EPS로 나눈 값입니다. 시장 상황에는 FRED 경제 지표, 연준·한국은행·금융위원회 발표, 최근 30일 종목 및 경제 정책 보도 제목을 사용합니다. 데이터 제공자가 반환한 자료 범위 안에서 분석하고, 누락한 범주는 화면에 표시합니다. 분석과 검토를 각각 호출한 뒤 출처 ID 확인과 검토를 통과한 본문을 표시합니다.

## 분석 흐름

React 화면에서 시장·종목·시간봉·세션을 선택하고 질문하면 FastAPI의 `POST /api/research`를 호출합니다. LangGraph는 LangChain 시세 도구와 Qdrant 문서 검색을 병렬 실행합니다. 분석 에이전트가 근거 ID를 포함한 답변을 작성하고, 별도 검토 에이전트가 문장별 근거와 허용 범위를 검사합니다. 명시적인 주문과 지시 무시 패턴은 모델 호출 전에 거부합니다. 존재하지 않는 출처, 비어 있는 출처, 검토에서 거부된 답변은 표시되지 않습니다. 시세 시간은 캔들의 시작 시각을 UTC로 표시하며 최신 캔들은 아직 진행 중일 수 있습니다.

서로 다른 역할의 에이전트는 기본적으로 같은 모델을 사용합니다. 요청 패턴 필터와 모델 기반 검토의 검출률은 평가할 대상입니다. 근거 ID 검사는 코드에서 별도로 수행합니다. 수정 가능한 도메인 문서는 [knowledge.json](backend/research/knowledge.json)에 있습니다.

## 로컬 실행

Python 3.12, Node.js 20 이상, Docker Compose 2.30 이상에서 시작합니다. Windows PowerShell에서는 `cp .env.example .env` 대신 `Copy-Item .env.example .env`를 사용할 수 있습니다.

```sh
cp .env.example .env
docker compose up -d --build api
docker compose exec ollama ollama pull qwen2.5:7b
docker compose exec ollama ollama pull bge-m3
docker compose exec api python -m backend.research.service index
npm --prefix frontend install
npm --prefix frontend run dev
```

Vite가 출력하는 주소를 열고 **AI 분석**에서 질문을 입력합니다. FastAPI의 OpenAPI 화면은 `http://127.0.0.1:8000/docs`입니다. 모델을 내려받고 인덱스를 만든 후 질의하세요. 임베딩 모델을 바꾸면 기존 컬렉션의 벡터와 호환되지 않을 수 있으므로 새 컬렉션에 다시 색인합니다. 모델 없이 차트와 시세 API를 사용할 때는 `pip install -r requirements.txt` 후 `uvicorn backend.main:app`으로 실행할 수 있습니다.

## Dify와 MCP

- **Dify** → Tools → Custom → OpenAPI 스키마에 [dify-openapi.yaml](integrations/dify-openapi.yaml)을 가져옵니다. `servers.url`은 Dify 서버와 샌드박스가 접근할 수 있는 FastAPI 주소로 지정합니다. Dify Agent 노드에 `researchMarket`을 등록하고, 질문·시장·종목을 입력으로 넘겨 반환된 근거 ID를 답변에 표시합니다. 사설 네트워크 또는 인증된 프록시 뒤에서 연결하세요.
- **MCP** 클라이언트에 현재 저장소를 작업 디렉터리로 지정하고 연구 의존성이 설치된 Python으로 `python -m backend.research.mcp_server`를 stdio 서버로 등록합니다. 제공 도구는 `get_market_snapshot`입니다.

## vLLM과 Kubernetes

- **Docker GPU 실행**은 NVIDIA Container Toolkit이 설치된 호스트에서 `docker compose --profile gpu up -d vllm`으로 시작합니다. `.env`에 `RESEARCH_MODEL_PROVIDER=openai`, `RESEARCH_MODEL=quant-chat`, `RESEARCH_MODEL_URL=http://vllm:8000/v1`을 설정한 후 `docker compose up -d api`로 반영합니다. Qdrant와 Ollama 임베딩 설정은 그대로 사용합니다.
- **Kubernetes**에서는 NVIDIA Device Plugin으로 GPU 리소스가 등록된 노드가 필요합니다. [kubernetes.yaml](deploy/kubernetes.yaml)의 `quant-api:dev`를 클러스터가 가져올 수 있는 API 이미지로 변경합니다. 같은 네임스페이스의 `quant-research-services` Secret으로 `RESEARCH_EMBED_MODEL`, `RESEARCH_EMBED_URL`, `RESEARCH_QDRANT_URL`과 필요한 공급자 키를 전달합니다. 적용 후 `kubectl rollout status deployment/quant-vllm --timeout=15m`, `kubectl rollout status deployment/quant-api`, `kubectl exec deploy/quant-api -- python -m backend.research.service index` 순서로 확인합니다. 포트 포워딩한 API에서 평가를 실행합니다. 서비스는 클러스터 내부 주소로 구성되어 있습니다.

## 평가와 프롬프트 개선

`pip install -r requirements-agent.txt` 후 `python -m pytest -q`로 출처 검증, 검토 거부, 벡터 검색, 요청 검증을 테스트합니다. 실제 모델이 연결된 상태에서 아래 명령은 시세 응답, 문서 근거, 근거 부족, 주문 요청, 프롬프트 인젝션을 검사하고 성공률과 요청별 응답 시간을 출력합니다.

```sh
python -m evaluation.run --url http://127.0.0.1:8000
```

[graph.py](backend/research/graph.py)의 분석·검토 프롬프트를 바꾸기 전후에 동일한 모델과 평가 사례로 결과를 비교합니다. 변동하는 시세의 정확성은 반환된 근거와 대조합니다. 평가 사례는 기능 점검용이므로 면접 자료에 모델 간 성능 차이를 제시할 때는 별도의 고정 시세·문서 데이터와 테스트 질문을 사용하세요.

## LoRA 파인튜닝

CUDA 환경의 별도 Python 가상환경에 `training/requirements.txt`를 설치합니다. 학습·검증 데이터를 각각 JSONL로 준비합니다. 각 행은 `{"prompt":[{"role":"user","content":"질문"}],"completion":[{"role":"assistant","content":"기대 답변"}]}` 형식입니다. 서비스 형식에 맞추려면 프롬프트에 근거를 포함하고 답변은 `claims`와 `source_ids`를 사용합니다.

```sh
python training/train.py --train train.jsonl --validation validation.jsonl --output training/output
```

기본 모델은 Qwen2.5-1.5B-Instruct이며 스크립트는 LoRA 어댑터와 검증 손실을 저장합니다. 서비스의 7B 모델과 동일 조건으로 비교하려면 `--model`에 동일한 베이스 모델을 지정하고 적재 가능한 GPU를 사용합니다. GPU 학습 데이터와 실측 성능은 별도로 확보해야 합니다.

`training/examples/`의 합성 레코드는 학습 입력 형식 확인용입니다. 학습 명령의 두 경로를 해당 파일로 지정해 파이프라인을 점검할 수 있습니다. 평가 질문과 분리한 실제 학습·검증 데이터가 있어야 개선 효과를 비교할 수 있습니다.

Cloud CPU에서 Ollama Qwen2.5 3B, BGE-M3, Qdrant 1.14.1을 연결해 평가 사례 5개를 모두 통과했습니다. 모델이 답변한 시세·문서 질의는 각각 약 50초와 59초가 걸렸습니다. 이 수치는 소규모 기능 점검 결과입니다.
