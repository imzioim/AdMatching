# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AI-powered influencer-advertiser matching platform (인플루언서 매칭 플랫폼) using LLM for intelligent matching analysis. Built with Streamlit, SQLAlchemy, and supports OpenAI/Anthropic as LLM providers.

## Development Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Run the application
python main.py
# OR
streamlit run main.py

# Seed sample data
python scripts/seed_data.py
```

## Environment Setup

Copy `.env.example` to `.env` and configure:
- `LLM_PROVIDER`: "openai" or "anthropic"
- `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`: API credentials
- `DATABASE_URL`: SQLite connection (default: sqlite:///ad_matching.db)

## Architecture

Hexagonal Architecture (Ports & Adapters) pattern:

```
domain/           # Core business entities, value objects, enums
  entities/       # Influencer, Advertiser, Campaign, MatchResult
  value_objects/  # Money, Category, FollowerRange (immutable)
  enums/          # PlatformType, MatchStatus

application/      # Business logic layer
  ports/
    inbound/      # Use case interfaces
    outbound/     # Repository and LLM service ports
  services/       # MatchingService, InfluencerService, etc.
  dto/            # Data transfer objects

adapters/
  inbound/
    streamlit/    # Web UI (pages, components)
  outbound/
    persistence/
      sqlite/     # SQLAlchemy repositories and models
    llm/          # OpenAI/Anthropic adapters with factory pattern

infrastructure/
  container.py    # Dependency injection singleton

config/
  settings.py     # Pydantic settings from .env
```

## Key Design Patterns

- **Repository Pattern**: `*RepositoryPort` interfaces with SQLite implementations
- **Factory Pattern**: `LLMFactory` creates OpenAI/Anthropic adapters based on config
- **Strategy Pattern**: `BaseLLMAdapter` base class for LLM provider implementations
- **Value Objects**: `Money`, `Category`, `FollowerRange` are immutable

## Matching Algorithm

`MatchingService._calculate_score()` uses 5-dimensional scoring:
- Category overlap (30%)
- Budget fit (20%)
- Follower count fit (20%)
- Engagement rate (15%)
- Platform match (15%)

Top candidates receive LLM analysis for qualitative recommendations.

## Adding a New LLM Provider

1. Create adapter in `adapters/outbound/llm/` extending `BaseLLMAdapter`
2. Implement `_call_api()` method
3. Register in `LLMFactory.from_string()`

## Database

SQLite with SQLAlchemy ORM. Models in `adapters/outbound/persistence/sqlite/models.py`. Session management via context managers in `database.py`.
