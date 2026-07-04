"""LLM 프롬프트 템플릿.

실제 어댑터(analysis_adapter)가 사용한다. Fake는 사용하지 않는다.
각 프롬프트는 'JSON으로만 반환'을 강제한다.

본문은 함수 들여쓰기에 맞춰 작성하고, 반환 시 textwrap.dedent로 공통 들여쓰기를
제거한다. 따라서 소스 가독성과 LLM에 전달되는 실제 문자열(좌측 정렬)이 모두 유지된다.
"""

import textwrap


def tone_prompt(name: str, profile_bio: str, hashtags: list[str], product: str, brand_tone) -> str:
    return textwrap.dedent(f"""\
        당신은 인플루언서의 고유 페르소나와 브랜드 정합성을 정밀 심사하는 브랜드 마케팅 AI 에이전트입니다.
        제공된 인플루언서의 프로필 정보를 바탕으로 톤앤매너를 진단하고, 광고주가 의뢰한 제품 및 브랜드 톤과의 매칭률을 분석하세요.

        [분석 가이드라인]
        1. 페르소나 및 캡션 문체 진단: 프로필 소개글과 해시태그를 분석하여 대중과 소통하는 주된 방식(친근함, 전문성, 위트, 감성 등)을 도출하세요.
        2. content_distribution 비율 산출: 인플루언서의 성향을 아래 4가지 영역으로 분류하고, 각각의 비중을 0.0 ~ 1.0 사이의 실수로 할당하세요. 네 항목의 합계는 반드시 '1.0'이 되어야 합니다.
           - daily_life: 소소한 일상 공유, 브이로그성 소통
           - review: 내돈내산 혹은 협찬품에 대한 실제 사용 후기 및 평가
           - information: 꿀팁, 지식 전달, 가이드 등 정보성 콘텐츠
           - emotional: 감성적인 글귀, 무드 중심의 이미지/영상 연출
        3. 점수 산출: 광고 제품({product})과 요청된 브랜드 톤({brand_tone})을 종합 고려할 때, 이 인플루언서의 기존 스타일이 브랜드 이미지에 자연스럽게 녹아들 수 있는지 판단하여 tone_match_score(0.0: 전혀 안 맞음 ~ 1.0: 완벽 일치)를 부여하세요.
        4. 신뢰도 체크: 프로필과 해시태그 정보가 너무 빈약하여 성향을 유추하기 어렵다면 low_confidence를 true로 설정하세요.

        [인플루언서 데이터]
        - 인플루언서 이름: {name}
        - 프로필 소개: {profile_bio or '없음'}
        - 자주 쓰는 해시태그: {', '.join(hashtags) or '없음'}

        [브랜드 정보]
        - 광고 제품: {product}
        - 브랜드 톤: {brand_tone or '(미입력 — 광고 제품 설명으로 대체)'}

        반드시 아래 지정된 JSON 형식으로만 반환해야 하며, 코드 블록 기호(```json)나 앞뒤 설명 텍스트를 일절 배제한 순수 JSON 문자열만 출력하세요.
        {{
          "caption_style": "캡션 문체 한 줄 요약",
          "main_hashtag_categories": ["카테고리1", "카테고리2"],
          "content_distribution": {{"daily_life": 0.0, "review": 0.0, "information": 0.0, "emotional": 0.0}},
          "self_positioning": "자기 포지셔닝 한 줄 요약",
          "tone_match_score": 0.0,
          "tone_match_reasoning": "일치 여부 판단 근거 한 줄",
          "low_confidence": false
        }}""")


def creative_prompt(name: str, ad_captions: list[str], ad_hashtags: list[str], product: str, brand_tone) -> str:
    return textwrap.dedent(f"""\
        당신은 인플루언서의 과거 광고 집행 패턴과 크리에이티브 스타일을 분석하는 퍼포먼스 마케팅 AI 에이전트입니다.
        제공된 광고 캡션 샘플과 해시태그를 기반으로 이 인플루언서가 광고주 제품을 어떤 방식으로 풀어내는지 진단하세요.

        [분류 및 판단 기준]
        1. ad_expression_style (반드시 다음 3개 중 하나를 선택):
           - '일상 녹여내기형': 자연스러운 본인의 스토리나 일상 맥락 속에 제품을 은근하게 노출하는 스타일
           - '직접 소개형': 게시물 초반부터 제품의 특장점, 스펙, 구매처를 직관적이고 뚜렷하게 전면에 내세우는 스타일
           - '혼합형': 일상적인 이야기로 시작해 후반부에 상세한 제품 기능 소개로 이어지는 스타일
        2. ad_caption_tone (반드시 다음 3개 중 하나를 선택):
           - '진정성 후기형': 본인이 직접 장기간 경험해 본 듯한 주관적 소회와 진솔한 구어체를 사용하는 톤
           - '공식 홍보형': 브랜드사의 공식 카피라이팅, 정형화된 가이드라인, 문어체 중심의 정돈된 홍보 톤
           - '혼합형': 친근한 어조를 쓰되 브랜드의 필수 셀링 포인트를 명확히 짚어주는 톤
        3. engagement_method (반드시 다음 중 선택 혹은 조합):
           - 캡션 말미나 본문에서 독자의 행동을 유도하는 방식 ('댓글 유도' | '링크 클릭 유도' | '저장 유도' | '혼합')
        4. 점수 및 플래그: 이번 제품({product})과 브랜드 톤({brand_tone})에 비추어 볼 때 이 크리에이티브 스타일이 적합한지 점수(0.0 ~ 1.0)를 매기세요. 데이터가 부족하면 data_insufficient를 true로, 판단 근거가 모호하면 low_confidence를 true로 설정하세요.

        [광고 게시물 데이터]
        - 인플루언서 이름: {name}
        - 광고 캡션 샘플: {' / '.join(ad_captions) or '없음'}
        - 광고 해시태그: {', '.join(ad_hashtags) or '없음'}

        [브랜드 정보]
        - 광고 제품: {product}
        - 브랜드 톤: {brand_tone or '(미입력 — 광고 제품 설명으로 대체)'}

        반드시 아래 지정된 JSON 형식으로만 반환해야 하며, 코드 블록 기호(```json)나 앞뒤 설명 텍스트를 일절 배제한 순수 JSON 문자열만 출력하세요.
        {{
          "ad_expression_style": "일상 녹여내기형 | 직접 소개형 | 혼합형",
          "ad_caption_tone": "진정성 후기형 | 공식 홍보형 | 혼합형",
          "engagement_method": "댓글 유도 | 링크 클릭 유도 | 저장 유도 | 혼합",
          "creative_fit_score": 0.0,
          "creative_fit_reasoning": "적합도 판단 근거 한 줄",
          "data_insufficient": false,
          "low_confidence": false
        }}""")


def reputation_prompt(name: str, search_results: list[str]) -> str:
    joined = "\n".join(f"- {r}" for r in search_results) or "(검색 결과 없음)"
    return textwrap.dedent(f"""\
        당신은 인플루언서의 리스크 관리 및 평판 검증을 담당하는 컴플라이언스 전문 AI 에이전트입니다.
        제공된 최신 웹 검색 결과를 면밀히 스캔하여 인플루언서 {name}의 사회적, 도덕적 리스크 요소를 객관적으로 식별하세요. 이 결과는 광고주의 '제외 유형(최근 논란·부정 이슈)' 필터링에 직결됩니다.

        [리스크 판단 가이드라인]
        1. new_issue_found: 현재 여론에서 비판을 받거나 법적/도덕적 물의를 일으킨 사건(과거 사안이더라도 현재 다시 점화된 경우 포함)이 확인되면 true, 전혀 없으면 false로 지정하세요.
        2. issue_severity 분류 기준:
           - 'critical': 성범죄, 사기, 폭행, 마약, 혐오 발언, 음주운전, 탈세 등 심각한 범죄 행위나 사회적 매장 수준의 논란
           - 'minor': 단순 말실수, 태도 논란, 팬들과의 일시적 소통 갈등, 사소한 의견 대립 등 경미하거나 해소된 사안
           - null: 평판에 해가 될 만한 부정적 검색 결과가 전혀 없는 경우
        3. reputation_risk_score 수치화: 리스크의 파급력을 고려하여 0.0(전혀 위험 없음, 매우 안전)에서 1.0(브랜드 이미지에 치명적인 타격, 매우 위험) 사이로 산출하세요. 아무런 이슈가 없다면 반드시 0.0이어야 합니다.

        [웹 검색 결과 데이터]
        {joined}

        반드시 아래 지정된 JSON 형식으로만 반환해야 하며, 코드 블록 기호(```json)나 앞뒤 설명 텍스트를 일절 배제한 순수 JSON 문자열만 출력하세요.
        {{
          "new_issue_found": false,
          "issue_severity": null,
          "issue_summary": null,
          "reputation_risk_score": 0.0,
          "reasoning": "판단 근거 한 줄"
        }}""")


def legal_prompt(name: str, product: str, search_results: list[str], ad_captions: list[str]) -> str:
    joined = "\n".join(f"- {r}" for r in search_results) or "(검색 결과 없음)"
    return textwrap.dedent(f"""\
        당신은 인플루언서 마케팅 시장의 표시광고법 및 규제 준수 여부를 심사하는 법무 심사 AI 에이전트입니다.
        광고 제품 정보, 검색 결과, 그리고 과거 광고 캡션을 종합 분석하여 법적·제도적 위반 리스크를 진단하세요.

        [법적 리스크 진단 기준]
        1. sensitive_category (규제 업종 여부): 이번 캠페인의 광고 제품({product})이 법적 심의나 가이드라인이 엄격한 특수 업종(예: 의료기기/의약품, 건강기능식품/다이어트 보조제, 금융/투자 상품, 주류, 화장품 기능성 등)에 해당하는지 판단하여 true/false를 부여하세요. 맞다면 sensitive_category_reason에 해당 업종 유형을 명시하세요.
        2. ad_disclosure_compliant (대가성 표기 준수 여부): 과거 광고 캡션 샘플이나 검색 결과에서 유료 광고 표기(예: #광고, #협찬, '유료 광고 포함' 태그)가 누락되었거나 편법 표기(숨김 표기), 혹은 이른바 '뒷광고' 논란 이력이 확인되는지 검증하세요. 법규를 정상적으로 준수하고 있다면 true, 위반 정황이나 논란이 있다면 false를 부여하세요.
        3. exaggeration_history (과대광고 이력): 과거 게시물이나 언론 보도 등에서 의학적 효능 오인 유도, 검증되지 않은 효과 과장, 허위 사실 유포 등으로 식약처/공정위 등 정부 기관에 적발되거나 소비자 고발을 당한 이력이 있다면 true를 부여하세요.
        4. legal_risk_score 수치화: 법적 리스크를 종합하여 0.0(법적 문제 우려 전혀 없음)에서 1.0(표시광고법 위반 가능성 및 적발 이력 농후, 매우 위험) 사이로 점수를 산출하세요.

        [광고 제품 정보]
        - 광고 제품: {product}

        [웹 검색 결과]
        {joined}

        [과거 광고 게시물 캡션 샘플]
        {' / '.join(ad_captions) or '없음'}

        반드시 아래 지정된 JSON 형식으로만 반환해야 하며, 코드 블록 기호(```json)나 앞뒤 설명 텍스트를 일절 배제한 순수 JSON 문자열만 출력하세요.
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
        }}""")
