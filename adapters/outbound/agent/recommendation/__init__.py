"""추천 sub-agent (차원형 deep agent — `create_deep_agent` 기반).

입력: 확정된 캠페인 브리프(CampaignInput) — supervisor가 검증 후 전달.
출력: 추천 결과(RecommendationResult dict) — 최종 추천 + 대기 목록(waitlist) + 통계(meta).

설계: 평가 "차원"을 도구로 노출하고, 메인 LLM이 캠페인 상황에 맞게 도구를 선택·실행한다
(순서 강제 X). 데이터는 VFS 파일(/candidates.json, /scores_*.json …)로 공유한다.
brand-safety만 서브에이전트로 분리한다.

모듈 구성 (역할별 하위 패키지):
- recommendation_agent_factory.py : create_deep_agent 조립 + recommend() 진입점 (최상위)

- agent/    : 에이전트를 이루는 조각
    - dimension_tools.py        : 차원 평가 도구 6개 (VFS 읽기/쓰기)
    - orchestrator_prompt.py    : 메인 오케스트레이션 system_prompt
    - brand_safety_subagent.py  : brand-safety 서브에이전트 (웹검색 + LLM)

- logic/    : 순수 로직·타입 (LLM/IO 없음)
    - schema.py                 : 타입 스키마 (입력·후보·분석 shape·출력 계약)
    - influencer_profile.py     : InfluencerProfile (DB에서 읽는 인플루언서 레코드)
    - scoring.py                : 순수 점수 계산 함수
    - tool_helpers.py           : 점수/활동/랭킹 공용 헬퍼 (구 노드 — 헬퍼만 재사용)

- ports/    : 추상 인터페이스(ABC)
    - repository_port.py        : RecommendationRepositoryPort (DB 접근 인터페이스)
    - analysis_port.py          : LLMAnalysisClient / WebSearchClient

- adapters/ : 포트 구현 + 경계
    - analysis_adapter.py       : 실제 LLM(langchain) / DuckDuckGo 검색 어댑터
    - analysis_prompts.py       : LLM 분석 프롬프트 4종
    - input_adapter.py          : supervisor 입력(RecommendationRequest) → CampaignInput 변환
    - mocks.py                  : in-memory mock repository + Fake 클라이언트 + 더미 데이터 (테스트용)
"""
