# AdMatching

AI Agent 기반 인플루언서-광고주 매칭 플랫폼.

캠페인 정보(광고 컨셉·제품·브랜드, 예산, 광고 목표 등 — 자세한 항목은 [입력 항목](#입력-항목))를 입력하면 LangGraph + DeepAgents 기반 에이전트가 Neo4j 그래프 DB와 5개 도구를 활용해 최적 인플루언서를 검색·추천합니다. Streamlit UI + Langfuse 관측 + Promptfoo 자동 평가까지 로컬에서 한 번에 돌릴 수 있습니다.

## 입력 항목

추천 에이전트가 받는 캠페인 브리프 항목입니다. 입력 계약은 `CampaignInput`([adapters/outbound/agent/recommendation/schema.py](adapters/outbound/agent/recommendation/schema.py))에 정의되어 있습니다.

### 필수

| 항목 | 설명 | 입력 형태 / 선택지 |
|------|------|--------------------|
| 광고 컨셉 (`ad_concept`) | 캠페인 컨셉·메시지 | 자유 텍스트 |
| 제품·아이템 (`product`) | 광고할 제품/서비스 | 자유 텍스트 |
| 브랜드·광고주 (`brand`) | 브랜드명 | 자유 텍스트 |
| 예산 (`budget`) | 인플루언서 1인 기준 예산 구간 | 택1 — `10만원 미만` / `10만~50만원` / `50만~100만원` / `100만~300만원` / `300만~500만원` / `500만~1000만원` / `1000만원 이상` / `아직 정해지지 않음` |
| 광고 목표 (`ad_goal`) | 캠페인으로 달성하려는 목표 | 택1 — 브랜드 인지 확대 / 신제품·서비스 출시 / 구매·예약 전환 / 앱 설치·회원가입 / 이벤트 참여 / SNS 팔로워 증대 / 미정 |
| 우선 고려 요소 (`priority_factors`) | 추천 가중치를 높일 기준 | **최대 3개** — 팔로워 수 / 참여율 / 광고 단가(비용 효율) / 이미지·평판 / 과거 협업 이력 / 낮은 광고 비율 / 높은 게시 빈도 / 아이템 적합도 / 균형 추천 |

### 선택

| 항목 | 설명 | 입력 형태 / 선택지 |
|------|------|--------------------|
| 콘텐츠 형식 (`content_format`) | 원하는 게시물 형식 | 복수 선택 — `feed` / `reels` / `story` / `live` |
| 게시 유지 기간 (`post_duration`) | 게시물 유지 계약 기간 | 택1 — `1개월` / `3개월 (90일)` / `6개월 (180일)` / `1년 이상` |
| 브랜드 톤 (`brand_tone`) | 브랜드 톤앤매너 (기타 직접 입력 가능) | 자유 텍스트 |
| 제외 유형 (`exclude_types`) | 추천에서 제외할 계정 유형 | **최대 3개** — 광고 비율 높음 / 최근 논란·부정 이슈 / 논쟁성 콘텐츠 비중 높음 / 선정적 콘텐츠 많음 / 톤 불일치 유머·밈 / 부정적 댓글 반응 / 낮은 참여율 / 저조한 게시 활동 / 경쟁사 광고 이력 |

## 기술 스택

- **Agent**: LangGraph + DeepAgents (tool calling)
- **LLM**: Ollama(기본) / OpenAI / Anthropic — `LLM_PROVIDER`로 스위치
- **DB**: Neo4j (인플루언서 그래프) + SQLite (보조)
- **Frontend**: Streamlit
- **Observability**: Langfuse v3 self-hosted (docker-compose)
- **Eval**: Promptfoo + LLM-as-judge rubric
- **Package**: `uv`

## 빠른 시작

```bash
# 1) 의존성 설치
uv pip install -r requirements.txt

# 2) 환경변수 설정
cp .env.example .env
# .env 파일에서 LLM_PROVIDER / NEO4J_* 등을 채워주세요

# 3) (선택) Neo4j 인덱스 시드
uv run python scripts/build_kg_index.py

# 4) 앱 실행 — 둘 중 하나
uv run python main.py
# 또는 명시적으로
uv run streamlit run adapters/inbound/streamlit/app.py
```

브라우저에서 <http://localhost:8501> 접속 → 캠페인 정보 입력([입력 항목](#입력-항목)) → Agent가 추천 결과 반환.

## 전체 로컬 스택 실행

웹 UI + Langfuse 관측 + 평가까지 모두 띄우는 권장 순서:

```bash
# (1) Langfuse 관측 스택 (백그라운드)
docker compose -f langfuse/docker-compose.yml up -d
# UI: http://localhost:3000  (dev@local.dev / localdev123)

# (2) Ollama 사용 시 — Ollama 데몬 & 모델 확인
ollama serve &                # 이미 떠 있으면 생략
ollama pull qwen2.5:7b        # .env의 LLM_MODEL과 정확히 일치해야 함
ollama list

# (3) 웹 앱
uv run python main.py
#   ↳ Streamlit이 http://localhost:8501 으로 열림
#   ↳ .env에 LANGFUSE_ENABLED=true 면 모든 LLM/tool 호출이 Langfuse로 자동 전송

# (4) 별도 터미널에서 Promptfoo 평가 (선택)
uv run python promptfoo/run_eval.py
cd promptfoo && npx promptfoo@latest view   # 결과 UI: http://localhost:15500
```

## Langfuse — Observability

LangGraph 에이전트의 모든 LLM 호출 / tool 호출 / 토큰 사용량 / 에러 stack trace를 자동 트레이싱합니다.

```bash
# 기동
docker compose -f langfuse/docker-compose.yml up -d

# 상태/로그/종료
docker compose -f langfuse/docker-compose.yml ps
docker compose -f langfuse/docker-compose.yml logs -f langfuse-web
docker compose -f langfuse/docker-compose.yml down       # 볼륨 보존
docker compose -f langfuse/docker-compose.yml down -v    # 데이터 완전 삭제
```

`.env`에 다음 4개를 추가하면 에이전트가 자동으로 트레이스를 전송합니다 (`docker-compose.yml`이 첫 부팅에 시드한 키와 동일).

```env
LANGFUSE_ENABLED=true
LANGFUSE_HOST=http://localhost:3000
LANGFUSE_PUBLIC_KEY=pk-lf-ad-matching-localdev
LANGFUSE_SECRET_KEY=sk-lf-ad-matching-localdev
```

UI: <http://localhost:3000> · 자동 시드 계정 `dev@local.dev` / `localdev123` · 상세는 [langfuse/README.md](langfuse/README.md).

## Promptfoo — 추천 품질 평가

LLM-as-judge rubric으로 에이전트 응답을 자동 채점합니다. `.env`의 `LLM_PROVIDER`/`LLM_MODEL`을 그대로 judge로 재사용하므로 추가 설정은 거의 필요 없습니다.

```bash
# 사전 1회: 테스트 케이스 yaml 생성
uv run python scripts/generate_promptfoo_tests.py

# 실행 (권장 진입점)
uv run python promptfoo/run_eval.py
uv run python promptfoo/run_eval.py --filter-pattern "이니스프리"
uv run python promptfoo/run_eval.py --no-cache --max-concurrency 2

# 결과 웹뷰
cd promptfoo && npx promptfoo@latest view
```

> Node.js 18+ 와 동작 중인 Neo4j 가 필요합니다. Langfuse가 켜져 있으면 평가 중 모든 호출이 함께 trace 됩니다. 상세는 [promptfoo/README.md](promptfoo/README.md).

## 환경 변수

`.env.example`을 복사한 뒤 아래 값을 채워주세요. `*` 표시는 필수.

### LLM

| 변수 | 설명 | 기본/예시 |
|------|------|-----------|
| `LLM_PROVIDER`* | `ollama` / `openai` / `anthropic` | `ollama` |
| `LLM_MODEL`* | 모델 ID. `ollama list`/제공자 모델명과 **정확히** 일치 | `qwen2.5:7b-instruct` |
| `OLLAMA_BASE_URL` | Ollama 사용 시 서버 URL | `http://localhost:11434` |
| `OLLAMA_EMBED_MODEL` | Ollama 임베딩 모델 | `bge-m3` |
| `OPENAI_API_KEY` | `LLM_PROVIDER=openai` 시 필수 | `sk-...` |
| `ANTHROPIC_API_KEY` | `LLM_PROVIDER=anthropic` 시 필수 | `sk-ant-...` |

### Neo4j (필수)

| 변수 | 설명 | 예시 |
|------|------|------|
| `NEO4J_URI`* | Bolt/Aura 연결 URI | `neo4j+s://xxxx.databases.neo4j.io` |
| `NEO4J_USERNAME`* | 사용자 | `neo4j` |
| `NEO4J_PASSWORD`* | 비밀번호 | `...` |

### Langfuse (선택 — 켜면 자동 트레이싱)

| 변수 | 설명 | 기본 |
|------|------|------|
| `LANGFUSE_ENABLED` | `true` 면 CallbackHandler 활성 | `false` |
| `LANGFUSE_HOST` | Langfuse UI/Ingestion URL | `http://localhost:3000` |
| `LANGFUSE_PUBLIC_KEY` | docker-compose가 시드한 pk | `pk-lf-ad-matching-localdev` |
| `LANGFUSE_SECRET_KEY` | docker-compose가 시드한 sk | `sk-lf-ad-matching-localdev` |

### Promptfoo (선택)

| 변수 | 설명 | 기본 |
|------|------|------|
| `JUDGE_PROVIDER_ID` | judge LLM provider id 강제 지정. 미설정 시 `run_eval.py`가 `.env`로 자동 구성 | `ollama:chat:qwen2.5:7b-instruct` 등 |
| `PROMPTFOO_PYTHON` | promptfoo가 띄울 Python 인터프리터. `run_eval.py`가 자동 주입 | `$(uv python find)` |

### Instagram Scraper (선택 — `scripts/scrape_*.py` 사용 시)

| 변수 | 설명 |
|------|------|
| `INSTAGRAM_USERNAME` | 스크래핑용 계정 |
| `INSTAGRAM_PASSWORD` | 비밀번호 (미설정 시 차단됨) |

### Application

| 변수 | 설명 | 기본 |
|------|------|------|
| `APP_NAME` | UI 상단에 표시되는 이름 | `인플루언서 매칭 플랫폼` |
| `DEBUG` | 디버그 모드 | `false` |

## 아키텍처

헥사고날 아키텍처(Ports & Adapters):

```
domain/           # 핵심 비즈니스 엔티티 (Influencer, value objects)
application/      # 비즈니스 로직 (AgentService, 포트 인터페이스)
adapters/
  inbound/streamlit/   # Streamlit UI
  outbound/
    agent/             # LangGraph + DeepAgents, tools, prompts
    persistence/       # Neo4j / SQLite repository
infrastructure/   # DI 컨테이너
config/           # Pydantic Settings (.env 로딩)
langfuse/         # Langfuse self-hosted compose
promptfoo/        # 추천 품질 평가 harness
scripts/          # 인덱스 구축, 시드, 스크래핑
```

## Agent Tools (5종)

| Tool | 기능 |
|------|------|
| `search_influencers_by_category` | 카테고리 기반 검색 |
| `search_influencers_by_platform` | 플랫폼 기반 검색 |
| `search_influencers_by_followers` | 팔로워 범위 검색 |
| `get_influencer_details` | 인플루언서 상세 프로필 |
| `calculate_match_score` | 5차원 매칭 점수 계산 |

## 매칭 알고리즘 (5차원 가중치)

- 카테고리 일치도 (30%)
- 예산 적합도 (20%)
- 팔로워 수 적합도 (20%)
- 참여율 (15%)
- 플랫폼 일치도 (15%)

상위 후보에 대해 LLM 정성 분석을 덧붙여 최종 추천을 생성합니다.

## 라이선스

MIT License
