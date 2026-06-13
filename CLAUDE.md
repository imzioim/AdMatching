# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AI Agent 기반 인플루언서 매칭 플랫폼. **deepagents `create_deep_agent`** 로 구성된 Deep Agent(메인 오케스트레이터 + 3개 sub-agent)가 "광고 컨셉, 광고 아이템, 광고주" 입력을 받아 인플루언서를 검색·평가·추천합니다. 데이터는 **Neo4j(그래프 DB) + LlamaIndex(벡터/KG 인덱스)** 에 저장하며, 인플루언서 원천 데이터는 Instagram 스크래핑으로 수집합니다. Streamlit UI, LLM provider는 Ollama/OpenAI/Anthropic 지원.

## Development Commands

```bash
# Install dependencies (requirements.txt 또는 uv.lock)
uv pip install -r requirements.txt
# 또는
uv sync

# Seed 50 influencer data into Neo4j
uv run python scripts/seed_bulk_data.py

# Build LlamaIndex indexes (Neo4j 데이터 기반)
uv run python scripts/build_vector_index.py
uv run python scripts/build_kg_index.py
uv run python scripts/build_match_history_index.py
uv run python scripts/build_collected_ad_index.py

# Run the application (Streamlit)
uv run streamlit run adapters/inbound/streamlit/app.py
# 또는
uv run python main.py

# Instagram 피드 스크래핑 (INSTAGRAM_* 환경변수 필요)
uv run python scripts/scrape_ad_feed.py
uv run python scripts/scrape_non_ad_feed.py
```

## Environment Setup

Copy `.env.example` to `.env` and configure:
- `LLM_PROVIDER`: "ollama" (default), "openai", or "anthropic"
- `LLM_MODEL`: 모델명 (default: `qwen2.5:7b-instruct`)
- `OLLAMA_BASE_URL`: Ollama 서버 (default: http://localhost:11434)
- `OLLAMA_EMBED_MODEL`: 임베딩 모델 (default: `bge-m3`)
- `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`: cloud provider 사용 시
- `NEO4J_URI` / `NEO4J_USERNAME` / `NEO4J_PASSWORD`: **필수** (Neo4j Aura 등)
- `INSTAGRAM_USERNAME` / `INSTAGRAM_PASSWORD`: 스크래핑 스크립트 실행 시
- Langfuse observability (선택): `LANGFUSE_ENABLED`, `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`

## Architecture (hexagonal / ports & adapters)

```
domain/                      # 핵심 비즈니스 엔티티
  entities/                  # Influencer, AdPost, Advertisement, Advertiser, Matching
  value_objects/             # Money, Category (immutable)
  enums/                     # PlatformType

application/                 # 비즈니스 로직 계층
  services/                  # AgentService (Deep Agent 오케스트레이션)
  ports/outbound/            # InfluencerRepositoryPort

adapters/
  inbound/
    streamlit/app.py         # 단일 페이지 UI (폼 + agent 결과)
    instagram/               # 스크래퍼(scraper, scraper_bs4) + 광고 분류기(ad_classifier)
  outbound/
    agent/                   # Deep Agent (deepagents)
      agent_factory.py       # LLM + 도구 + sub-agent 조립
      tools/                 # search/detail/analysis + neo4j/llamaindex/ad_history/reputation
      prompts/               # 메인 + sub-agent 프롬프트
      middleware/            # ProgressEmitterMiddleware (진행 상황 emit)
    persistence/
      neo4j/                 # Neo4jDatabase, Neo4jInfluencerRepository, AdPostRepository
      llamaindex/            # influencer / kg / match_history / collected_ad 인덱스

infrastructure/
  container.py               # 의존성 주입 싱글톤 (Neo4j + LlamaIndex + AgentService)

config/
  settings.py                # pydantic-settings (.env 로드)

evaluation/                  # 추천 품질 평가 하네스 (evidence / metrics / report)
promptfoo/                   # 프롬프트 회귀 테스트
scripts/                     # 시딩, 인덱스 빌드, Instagram 스크래핑 등
```

## Agent Structure (Deep Agent)

`adapters/outbound/agent/agent_factory.py`의 `create_deep_agent`가 메인 오케스트레이터 + 3개 sub-agent를 단일 LangGraph로 컴파일합니다. 핵심 설계 원칙은 **컨텍스트 격리**: 메인 agent는 핵심 도구를 직접 호출하지 않고 `task` 도구로 sub-agent에 위임하며, 결과는 가상 파일 시스템(`/candidates.json`, `/profiles.json`, `/scores.json`, `/recommendation.md`)으로 주고받습니다. Planning은 `write_todos`로 수행합니다.

| Sub-agent | 역할 | 산출물 |
|---|---|---|
| `search-agent` | 카테고리/플랫폼/팔로워 기반 후보 검색 | `/candidates.json` |
| `detail-agent` | 후보 상세 프로필 조회 | `/profiles.json` |
| `scoring-agent` | 매칭 점수 계산·순위화 | `/scores.json` |

### Tools

- **핵심 (sub-agent 전용으로 격리)**: `search_influencers_by_category`, `search_influencers_by_platform`, `search_influencers_by_followers`, `get_influencer_details`, `calculate_match_score`
- **보조 (메인 agent 직접 사용)**: Neo4j KG 도구(`NEO4J_TOOLS`), LlamaIndex 도구(`LLAMAINDEX_TOOLS`), 광고 이력 도구(`create_ad_history_tools`), 평판 도구(`REPUTATION_TOOLS`)

## Matching Score (`calculate_match_score`, 4 dimensions)

가중 점수 (`adapters/outbound/agent/tools/analysis_tools.py`):
- Category overlap (45%)
- Follower count fit (27%)
- Engagement rate (23%)
- Platform match (5%)

등급 변환 — 종합: S(≥85) / A(≥70) / B(≥55) / C(≥40) / D, 차원별: 상(≥70) / 중(≥40) / 하

## Adding a New LLM Provider

1. `requirements.txt`에 langchain / llama-index integration 패키지 추가
2. `adapters/outbound/agent/agent_factory.py`의 `create_agent`에 provider 분기 추가
3. LlamaIndex 글로벌 설정은 `infrastructure/container.py`의 provider 분기에도 추가

## Data / Persistence

- **Neo4j**: 인플루언서·광고 게시물 등 그래프 데이터. `scripts/seed_bulk_data.py`로 50명 시딩 (Container → `Neo4jInfluencerRepository`).
- **LlamaIndex (Neo4j vector / KG store)**: 인플루언서 벡터, Knowledge Graph, 매칭 이력, 수집 광고 인덱스. 임베딩은 `bge-m3`(Ollama).
- 인플루언서 원천 데이터는 `adapters/inbound/instagram` 스크래퍼로 수집 후 `ad_classifier`로 광고/비광고 분류.
