# Promptfoo — Ad Matching Agent 평가

LangGraph React Agent가 생성하는 인플루언서 추천 결과를 **LLM-as-judge** rubric으로 자동 평가합니다.
LLM 호출 trace는 `promptfoo view` 웹 UI에서 케이스별로 확인할 수 있습니다.

## 디렉토리 구조

```
promptfoo/
├── promptfooconfig.yaml          # 메인 설정
├── providers/agent_provider.py   # AgentService.run_matching을 호출하는 Python provider
├── rubrics/recommendation_rubric.txt  # judge LLM에게 전달할 평가 기준 (한국어)
├── tests/test_cases.yaml         # 테스트 케이스 (scripts/generate_promptfoo_tests.py로 생성)
├── run_eval.py                   # .env 기반 judge 자동 설정 + npx promptfoo eval 실행
└── outputs/                      # eval 결과 (gitignore)
```

## 사전 준비

```bash
# 1. Node.js 18+ 확인
node --version

# 2. Python deps (이미 설치되어 있으면 생략)
uv pip install -r requirements.txt

# 3. .env 설정 (이미 있으면 생략)
cp .env.example .env
# 이후 .env 편집: LLM_PROVIDER, LLM_MODEL, *_API_KEY, NEO4J_*

# 4. 테스트 케이스 yaml 생성 (1회)
uv run python scripts/generate_promptfoo_tests.py
```

> Neo4j가 동작 중이어야 합니다. `agent_provider`가 Container 싱글턴을 통해 인플루언서 검색 도구를 초기화합니다.

## 실행 (권장 방법)

프로젝트 루트에서:

```bash
uv run python promptfoo/run_eval.py
```

이 헬퍼는 다음을 자동으로 수행합니다:
- `.env`의 `LLM_PROVIDER`/`LLM_MODEL`을 읽어 `JUDGE_PROVIDER_ID` 환경변수 주입
- `PROMPTFOO_PYTHON=$(uv-managed python)` 으로 promptfoo가 같은 가상환경의 인터프리터를 쓰도록 보장
- `cd promptfoo/ && npx -y promptfoo@latest eval` 실행

특정 케이스만 돌리거나 옵션을 추가하려면 그대로 전달:

```bash
uv run python promptfoo/run_eval.py --filter-pattern "이니스프리"
uv run python promptfoo/run_eval.py --no-cache --max-concurrency 2
```

## 결과 확인

```bash
cd promptfoo
npx promptfoo@latest view
```

브라우저가 자동으로 열리며(http://localhost:15500), 각 케이스별로 다음을 볼 수 있습니다:
- Agent의 최종 답변 (output)
- LLM-judge의 점수와 평가 사유 (assertion result)
- `metadata.intermediate_steps` — 호출된 tool 시퀀스 + 입출력 요약 (LLM 호출 trace)

`promptfoo/outputs/eval-results.json`에 raw 결과가 저장됩니다.

## 직접 promptfoo CLI를 쓰고 싶다면

```bash
cd promptfoo
PROMPTFOO_PYTHON=$(uv python find) \
JUDGE_PROVIDER_ID=anthropic:messages:claude-haiku-4-5 \
ANTHROPIC_API_KEY=... \
npx -y promptfoo@latest eval
```

## Rubric 수정

`rubrics/recommendation_rubric.txt`를 수정하면 즉시 다음 실행에 반영됩니다.
4개 차원의 가중치, 점수 구간 정의 등을 도메인 전문가 의견에 맞게 조정하세요.

## Threshold 조정

`promptfooconfig.yaml`의 `defaultTest.assert[0].threshold` (기본 0.7)를 조정합니다.
케이스별로 다르게 두려면 `tests/test_cases.yaml`의 각 항목에 `assert` 블록을 직접 작성하면 됩니다.

## Self-bias 주의

기본 설정은 agent와 judge가 동일 모델을 사용합니다(`.env`의 `LLM_PROVIDER`/`LLM_MODEL` 재사용).
같은 모델은 자기 출력을 후하게 평가하는 경향이 있으니, 운영 단계에서는 다른 모델로 분리하는 것을 권장합니다.
별도 모델을 쓰려면 `JUDGE_PROVIDER_ID`만 다르게 export하면 됩니다.

## 디버깅 — Provider 단독 호출

```bash
uv run python -c "
from promptfoo.providers.agent_provider import call_api
result = call_api('', {}, {'vars': {
    'ad_concept': '건강하고 자연스러운 이미지의 뷰티 제품',
    'ad_item': '유기농 스킨케어 라인',
    'advertiser': '이니스프리',
}})
print('output preview:', (result.get('output') or '')[:300])
print('error:', result.get('error'))
print('steps:', len(result.get('metadata', {}).get('intermediate_steps', [])))
"
```
