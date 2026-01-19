# AdMatching

AI 기반 인플루언서-광고주 매칭 플랫폼

LLM(OpenAI/Anthropic)을 활용하여 인플루언서와 광고주를 지능적으로 매칭하는 플랫폼입니다.

## 기술 스택

- **Backend**: Python, SQLAlchemy
- **Frontend**: Streamlit
- **LLM**: OpenAI / Anthropic
- **Database**: SQLite

## 설치 및 실행

```bash
# 의존성 설치
pip install -r requirements.txt

# 환경변수 설정
cp .env.example .env
# .env 파일에서 API 키 설정

# 샘플 데이터 생성
python scripts/seed_data.py

# 애플리케이션 실행
python main.py
```

## 환경 변수

| 변수 | 설명 | 예시 |
|------|------|------|
| `LLM_PROVIDER` | LLM 제공자 | `openai` 또는 `anthropic` |
| `OPENAI_API_KEY` | OpenAI API 키 | `sk-...` |
| `ANTHROPIC_API_KEY` | Anthropic API 키 | `sk-ant-...` |
| `DATABASE_URL` | DB 연결 문자열 | `sqlite:///ad_matching.db` |

## 아키텍처

헥사고날 아키텍처(Ports & Adapters) 패턴 적용:

```
domain/           # 핵심 비즈니스 엔티티
application/      # 비즈니스 로직 (Use Cases, Services)
adapters/         # 외부 시스템 연동 (UI, DB, LLM)
infrastructure/   # 의존성 주입
config/           # 설정
```

## 매칭 알고리즘

5가지 요소를 기반으로 점수 산출:
- 카테고리 일치도 (30%)
- 예산 적합도 (20%)
- 팔로워 수 적합도 (20%)
- 참여율 (15%)
- 플랫폼 일치도 (15%)

상위 후보에 대해 LLM 분석을 통한 정성적 추천을 제공합니다.

## 라이선스

MIT License
