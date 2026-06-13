"""추천 sub-agent (Step 2~7 인플루언서 추천 파이프라인).

입력: 확정된 캠페인 브리프(CampaignInput) — supervisor가 검증 후 전달.
출력: 추천 결과(RecommendationResult) — 최종 추천 후보 + 대기 목록 + 리포트용 State.

모듈 구성:
- state.py       : LangGraph State 스키마
- read_model.py  : InfluencerProfile (DB에서 읽는 인플루언서 레코드)
- repository.py  : RecommendationRepositoryPort (DB 접근 인터페이스)
- scoring.py     : 순수 점수 계산 함수
- nodes.py       : Step 2~7 노드 함수
- graph.py       : subgraph 조립 + recommend() 진입점
- mocks.py       : in-memory mock repository + 더미 데이터
"""
