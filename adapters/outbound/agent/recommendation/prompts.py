"""Step 5·6 LLM 프롬프트 템플릿.

실제 어댑터(langchain_llm)가 사용한다. Fake는 사용하지 않는다.
각 프롬프트는 'JSON으로만 반환'을 강제한다.
"""


def tone_prompt(name: str, profile_bio: str, hashtags: list[str], product: str, brand_tone) -> str:
    return f"""아래는 인플루언서 {name}의 프로필/해시태그야. 콘텐츠 톤과 스타일을 분석하고,
아래 브랜드 정보와 얼마나 잘 맞는지 판단해줘.

[인플루언서 데이터]
프로필 소개: {profile_bio or '없음'}
자주 쓰는 해시태그: {', '.join(hashtags) or '없음'}

[브랜드 정보]
광고 제품: {product}
브랜드 톤: {brand_tone or '(미입력 — 광고 제품 설명으로 대체)'}

아래 JSON 형식으로만 반환해:
{{
  "caption_style": "캡션 문체 한 줄 요약",
  "main_hashtag_categories": ["카테고리1", "카테고리2"],
  "content_distribution": {{"daily_life": 0.0, "review": 0.0, "information": 0.0, "emotional": 0.0}},
  "self_positioning": "자기 포지셔닝 한 줄 요약",
  "tone_match_score": 0.0,
  "tone_match_reasoning": "일치 여부 판단 근거 한 줄",
  "low_confidence": false
}}"""


def creative_prompt(name: str, ad_captions: list[str], ad_hashtags: list[str], product: str, brand_tone) -> str:
    return f"""아래는 인플루언서 {name}의 광고 게시물 데이터야. 광고를 어떤 방식으로 표현하는지
분석하고, 아래 브랜드 정보와 얼마나 잘 맞는지 판단해줘.

[광고 게시물 데이터]
광고 캡션 샘플: {' / '.join(ad_captions) or '없음'}
광고 해시태그: {', '.join(ad_hashtags) or '없음'}

[브랜드 정보]
광고 제품: {product}
브랜드 톤: {brand_tone or '(미입력 — 광고 제품 설명으로 대체)'}

아래 JSON 형식으로만 반환해:
{{
  "ad_expression_style": "일상 녹여내기형 | 직접 소개형 | 혼합형",
  "ad_caption_tone": "진정성 후기형 | 공식 홍보형 | 혼합형",
  "engagement_method": "댓글 유도 | 링크 클릭 유도 | 저장 유도 | 혼합",
  "creative_fit_score": 0.0,
  "creative_fit_reasoning": "적합도 판단 근거 한 줄",
  "data_insufficient": false,
  "low_confidence": false
}}"""


def reputation_prompt(name: str, search_results: list[str]) -> str:
    joined = "\n".join(f"- {r}" for r in search_results) or "(검색 결과 없음)"
    return f"""아래는 인플루언서 {name}에 대한 최신 웹 검색 결과야.
새로운 논란이나 부정적 이슈가 있는지 판단해줘.

검색 결과:
{joined}

아래 JSON 형식으로만 반환해:
{{
  "new_issue_found": false,
  "issue_severity": null,
  "issue_summary": null,
  "reputation_risk_score": 0.0,
  "reasoning": "판단 근거 한 줄"
}}
판단 기준:
- critical: 성범죄/사기/폭행/마약/혐오 발언 등 심각한 범죄·사회적 물의
- minor: 말실수/팬 갈등/소소한 논쟁 등 경미한 이슈
- null: 논란 없음
- reputation_risk_score: 0에 가까울수록 안전, 1에 가까울수록 위험"""


def legal_prompt(name: str, product: str, search_results: list[str], ad_captions: list[str]) -> str:
    joined = "\n".join(f"- {r}" for r in search_results) or "(검색 결과 없음)"
    return f"""아래는 인플루언서 {name}의 광고 법규 관련 웹 검색 결과와 광고 제품 정보야.
광고 법규 리스크를 판단해줘.

[광고 제품 정보]
광고 제품: {product}

[웹 검색 결과]
{joined}

[과거 광고 게시물 캡션 샘플]
{' / '.join(ad_captions) or '없음'}

아래 JSON 형식으로만 반환해:
{{
  "sensitive_category": false,
  "sensitive_category_reason": null,
  "ad_disclosure_compliant": true,
  "ad_disclosure_note": null,
  "exaggeration_history": false,
  "exaggeration_note": null,
  "legal_risk_score": 0.0,
  "reasoning": "판단 근거 한 줄",
  "legal_note": null
}}
판단 기준:
- sensitive_category: 의료기기/건강기능식품/금융/다이어트/주류 등 규제 업종이면 true
- ad_disclosure_compliant: 과거 광고에 유료광고 표기가 확인되면 true
- exaggeration_history: 검증 불가한 효과 주장 이력이 있으면 true
- legal_risk_score: 0에 가까울수록 안전, 1에 가까울수록 위험"""
