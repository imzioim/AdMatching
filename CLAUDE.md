# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AI Agent 기반 인플루언서 매칭 플랫폼. LangGraph React Agent가 "광고 컨셉, 광고 아이템, 광고주" 입력을 받아 DB에서 최적의 인플루언서를 검색하고 추천합니다. Streamlit UI, SQLAlchemy, OpenAI/Anthropic 지원.

## Development Commands

```bash
# Install dependencies
uv pip install -r requirements.txt

# Seed 50 influencer data
uv run python scripts/seed_bulk_data.py

# Run the application
uv run python main.py
# OR
uv run streamlit run adapters/inbound/streamlit/app.py
```

## Environment Setup

Copy `.env.example` to `.env` and configure:
- `LLM_PROVIDER`: "ollama", "openai", or "anthropic"
- `OLLAMA_BASE_URL`: Ollama server URL (default: http://localhost:11434)
- `LLM_MODEL`: Model name (default: GPT-OSS-20B)
- `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`: API credentials (if using cloud providers)
- `DATABASE_URL`: SQLite connection (default: sqlite:///ad_matching.db)

## Architecture

```
domain/                    # Core business entities
  entities/                # Influencer
  value_objects/           # Money, Category (immutable)
  enums/                   # PlatformType

application/               # Business logic layer
  services/                # AgentService (LangGraph agent orchestration)
  ports/outbound/          # InfluencerRepositoryPort

adapters/
  inbound/
    streamlit/app.py       # Single-page UI (form + agent results)
  outbound/
    agent/                 # LangGraph React Agent
      agent_factory.py     # Creates agent with LLM + tools
      tools/               # search, detail, analysis tools
      prompts/             # Agent system prompt
    persistence/sqlite/    # SQLAlchemy repository + models

infrastructure/
  container.py             # Dependency injection singleton

config/
  settings.py              # Pydantic settings from .env
```

## Agent Tools (5 tools)

| Tool | Function |
|------|----------|
| `search_influencers_by_category` | Search DB by category |
| `search_influencers_by_platform` | Search DB by platform |
| `search_influencers_by_followers` | Search DB by follower range |
| `get_influencer_details` | Get full influencer profile |
| `calculate_match_score` | Calculate 5-dimension match score |

## Matching Score (5 dimensions)

`calculate_match_score` tool uses weighted scoring:
- Category overlap (30%)
- Budget fit (20%)
- Follower count fit (20%)
- Engagement rate (15%)
- Platform match (15%)

## Adding a New LLM Provider

1. Add langchain integration package to `requirements.txt`
2. Add provider case in `adapters/outbound/agent/agent_factory.py`

## Database

SQLite with SQLAlchemy ORM. Single table: `influencers`. 50 sample influencers across 10 categories (Beauty, Fashion, Tech, Food, Travel, Fitness, Gaming, Music, Education, Lifestyle).
