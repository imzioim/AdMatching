# Langfuse — Localhost LLM Observability

LangGraph React Agent의 모든 LLM 호출/도구 호출을 자동으로 trace해 [Langfuse](https://langfuse.com) UI에서 확인합니다.
Self-hosted v3 stack (postgres + clickhouse + redis + minio + langfuse-web/worker)을 docker compose로 구동합니다.

## Quick Start (3 step)

```bash
# 1. 스택 기동
docker compose -f langfuse/docker-compose.yml up -d

# 2. .env에 langfuse 설정 활성화 (값은 docker-compose.yml에서 자동 시드된 키)
cat >> .env <<'EOF'
LANGFUSE_ENABLED=true
LANGFUSE_HOST=http://localhost:3000
LANGFUSE_PUBLIC_KEY=pk-lf-ad-matching-localdev
LANGFUSE_SECRET_KEY=sk-lf-ad-matching-localdev
EOF

# 3. agent 실행 (또는 promptfoo eval) — 호출이 자동으로 langfuse trace로 기록됨
uv run python main.py
# 또는
uv run python promptfoo/run_eval.py
```

UI: <http://localhost:3000> · 로그인 `dev@local.dev` / `localdev123`

## 구성 요소

| 서비스 | 포트(host) | 역할 |
|--------|------------|------|
| `langfuse-web` | 3000 | Next.js UI + Ingestion API |
| `langfuse-worker` | (내부) | Trace 처리/집계 백그라운드 |
| `postgres` | (내부) | 메타데이터 DB |
| `clickhouse` | (내부) | 분석 DB (trace 본체) |
| `redis` | (내부) | 큐/캐시 |
| `minio` | 9090 / 9091 | S3 호환 blob (event payload), 9091은 console |

스택 외부에 노출되는 포트는 `3000`(Langfuse UI), `9090`(MinIO API), `9091`(MinIO Console)뿐입니다.

## Auto-seeded 자격 증명

처음 부팅 시 `langfuse-web`의 `LANGFUSE_INIT_*` 환경변수로 다음을 자동 생성합니다:

| 항목 | 값 |
|------|------|
| Org / Project | `ad-matching` / `ad-matching` |
| User | `dev@local.dev` / `localdev123` |
| Public Key | `pk-lf-ad-matching-localdev` |
| Secret Key | `sk-lf-ad-matching-localdev` |

이 값은 dev 전용입니다. 외부에 노출되는 환경에서는 `langfuse/docker-compose.yml`의 `LANGFUSE_INIT_*` 값을 모두 교체하고 `.env`도 함께 갱신하세요.

## Agent 통합

[`config/settings.py`](../config/settings.py) — `LANGFUSE_ENABLED=true`이면 [`AgentService`](../application/services/agent_service.py)가 `langfuse.langchain.CallbackHandler`를 lazy-import해서 `agent.invoke(..., config={"callbacks": [handler]})`에 주입합니다. CallbackHandler는 환경변수 `LANGFUSE_PUBLIC_KEY`/`LANGFUSE_SECRET_KEY`/`LANGFUSE_HOST`를 자동 인식하므로 추가 설정은 없습니다.

trace에는 다음이 자동 기록됩니다:
- LangGraph node 단위의 LLM 호출 (input/output/token usage/지연)
- 모든 tool 호출 (이름, args, observation)
- error 발생 시 stack trace

## Promptfoo 와의 관계

Langfuse(observability)와 promptfoo(eval)는 보완 관계입니다:
- **Promptfoo**: 정해진 테스트 케이스에 대한 합/불 판정과 점수 (CI/회귀 추적용)
- **Langfuse**: 모든 호출의 trace를 보관·검색 (디버깅·운영 모니터링용)

`promptfoo/run_eval.py` 실행 시에도 `LANGFUSE_ENABLED=true`이면 평가 도중 발생한 모든 agent 호출이 자동으로 langfuse에 기록되어, 실패한 케이스를 langfuse trace로 깊이 디버깅할 수 있습니다.

## 운영 명령

```bash
# 상태
docker compose -f langfuse/docker-compose.yml ps

# 로그
docker compose -f langfuse/docker-compose.yml logs -f langfuse-web
docker compose -f langfuse/docker-compose.yml logs -f langfuse-worker

# 재시작
docker compose -f langfuse/docker-compose.yml restart langfuse-web

# 종료 (볼륨 보존)
docker compose -f langfuse/docker-compose.yml down

# 데이터까지 완전 삭제
docker compose -f langfuse/docker-compose.yml down -v
```

## Troubleshooting

- **`http://localhost:3000`이 응답하지 않음**: `docker compose ps`로 langfuse-web이 healthy인지 확인. clickhouse 마이그레이션이 첫 부팅에 30~60초 걸립니다.
- **API key invalid**: `.env`의 키가 docker-compose.yml의 `LANGFUSE_INIT_PROJECT_*_KEY`와 정확히 일치하는지 확인. UI에서 키를 새로 만든 경우 `.env`도 갱신.
- **포트 3000 충돌**: 다른 프로세스(예: Next.js dev server)와 겹치면 `langfuse-web` 서비스의 `ports` 매핑을 `"3001:3000"`처럼 바꾸고, `NEXTAUTH_URL`/`.env`의 `LANGFUSE_HOST`를 함께 수정.
- **MacOS에서 minio 포트 9000 충돌**: 기본 macOS AirPlay가 5000/7000을 쓰므로 9000은 보통 안전하지만, 충돌 시 `9090:9000` → `9092:9000`처럼 변경.
