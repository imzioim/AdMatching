"""추천 sub-agent의 타입 스키마.

차원형 deep agent의 입력(CampaignInput) · 후보/점수 데이터(VFS 파일 모양) · 출력 계약을
TypedDict로 정의한다.

설계 노트:
- 고정 선택지는 전부 Literal → 오타를 타입 체커/IDE가 즉시 잡는다.
- BrandFit/BrandSafety는 Python 예약어 `pass`를 피해 `passed`로 명명.
"""

from typing import Literal, Optional, TypedDict

# ============================================================
# 공통 타입 별칭 (고정 선택지)
# ============================================================
BudgetStatus = Literal["budget_fit", "budget_near_boundary", "budget_outlier"]
ContentFormat = Literal["feed", "reels", "story", "live"]
BudgetGroup = Literal["low", "medium", "high"]

PriorityFactor = Literal[
    "팔로워 수",
    "참여율 (Engagement Rate)",
    "광고 단가 (비용 효율)",
    "인플루언서 이미지/평판",
    "과거 광고 협업 이력",
    "낮은 광고 게시물 비율",
    "높은 게시 빈도",
    "광고 아이템과의 높은 적합도",
    "균형 있게 추천받기",
]

# 선택지 9개가 다 같은 방식으로 처리되지는 않는다. 셋으로 갈린다:
#   1) 안전·품질 기본값 — 선택과 무관하게 '항상' 적용(의도된 설계):
#      자극적·선정적(content_flag) / 최근 논란(reputation_flag=="danger") — check_hard_exclusions,
#      최근 게시 활동 적음(passes_activity 90일) — build_candidate_pool
#   2) 선택이 반영되는 것:
#      광고 게시물 비율 높음 — 고르면 scoring.has_high_ad_ratio(기준 40%) 이상을 하드 제외.
#                            안 고르면 종전대로 ad_ratio_high 경고 감점(0.05)만.
#      최근 경쟁사 광고 이력 — 고르면 scoring.detect_competitor가 협업 이력을 광고주가 지정한
#                            competitor_brands와 대조해 하드 제외(정규화 후 부분 포함까지 인정).
#                            단 판정에 쓸 이름이 없으면(목록이 비었거나 전부 1글자) 아무도 안
#                            걸리며, 그 사실은 check_hard_exclusions가 안내 메시지로 알린다.
#      팔로워 대비 참여율 낮음 — 고르면 scoring.has_low_engagement(구간별 하한: 나노 1.0 /
#                            마이크로 0.5 / 매크로 0.4 / 메가 0.45%) 미만을 하드 제외.
#                            안 고르면 종전대로 eng_rate가 base_score에 반영돼 순위만 밀린다.
#   3) ⚠️ 미구현 — 골라도 '제외'되지 않는다(선택이 무의미. 지표 자체가 점수에서 빠진다는 뜻은 아님):
#      댓글 반응 부정적 — 제외·감점 없음. 반영되는 건 댓글 '수'뿐이고 긍부정 판정 데이터가 없어
#                        오히려 악플로 댓글이 많으면 _ad_goal_score가 올라갈 수 있다(의도와 역방향)
#      논쟁성 콘텐츠 · 유머/밈 중심 — 제외·감점 없음. 판정 데이터 없음
#      → 이 셋은 콘텐츠·감성 분석 데이터가 없어 현재 데이터로는 구현 불가.
#   → 3)의 처리 방향은 팀 결정 사항. 자세한 내용은 이슈 #16 참고.
ExcludeType = Literal[
    "광고 게시물 비율이 높은 계정",
    "팔로워 수 대비 참여율이 낮은 계정",
    "최근 경쟁사 광고 이력이 있는 계정",
    # ── 아래는 UI 선택지에서 뺐다(app.py EXCLUDE_TYPE_OPTIONS도 같은 항목이 주석 처리돼 있다).
    #    되살릴 땐 양쪽 주석을 함께 풀 것. 이슈 #16 참고.
    # [A] 위 1)의 안전·품질 기본값 — 기능은 그대로 동작하나 광고주가 고를 필요가 없다.
    # "자극적이거나 선정적인 콘텐츠가 많은 계정",
    # "최근 논란 또는 부정 이슈가 확인된 계정",
    # "최근 게시 활동이 적은 계정",
    # [B] 위 3)의 미구현 — 판정 데이터가 없어 골라도 아무 일이 일어나지 않는다.
    # "브랜드와 무관한 논쟁성 콘텐츠 비중이 높은 계정",
    # "브랜드 톤과 맞지 않는 유머/밈 중심 계정",
    # "댓글 반응이 부정적인 계정",
]

# 광고주 입력 선택지 (supervisor가 보내는 값이 이 선택지와 일치해야 함)
# ⚠️ 아래 줄 순서를 바꾸지 말 것 — **순서 자체가 동작한다.** Literal은 보통 허용값 목록이라
#    순서에 뜻이 없지만, supervisor의 recovery_tools._BUDGET_LADDER가 이 순서를 그대로 읽어
#    예산을 한 칸씩 올린다(그래서 오름차순이어야 하고, 정렬하면 완화가 축소로 뒤집힌다).
#    구간을 추가·변경할 땐 scoring._BUDGET_MAX_WON도 같이 갱신할 것 — 빠뜨리면 그 구간의
#    상한이 None('무제한')으로 읽혀 예산 필터가 통째로 풀린다.
BudgetRange = Literal[
    "10만원 미만",
    "10만~50만원",
    "50만~100만원",
    "100만~300만원",
    "300만~500만원",
    "500만~1000만원",
    "1000만원 이상",
    "아직 정해지지 않음",
]

AdGoal = Literal[
    "많은 사람에게 브랜드를 알리고 싶어요",
    "신제품/서비스 출시를 알리고 싶어요",
    "구매나 예약으로 이어지게 하고 싶어요",
    "앱 다운로드/회원가입을 늘리고 싶어요",
    "이벤트 참여를 늘리고 싶어요",
    "브랜드 SNS 팔로워를 늘리고 싶어요",
    "잘 모르겠어요",
]

PostDuration = Literal["1개월", "3개월 (90일)", "6개월 (180일)", "1년 이상"]


# ============================================================
# 입력 — 캠페인 브리프 (supervisor → 추천 agent 입력 계약)
# 필수 5개 + 선택 5개. 이 형태가 곧 입력 계약.
# ============================================================
class CampaignInput(TypedDict):
    # 기본 입력 (필수)
    ad_concept: str  # 광고 컨셉 (원문 그대로 — product는 컨셉+아이템 합쳐 카테고리 추론용)
    product: str
    brand: str
    budget: BudgetRange
    # 추천 정확도 (필수)
    ad_goal: AdGoal
    priority_factors: list[PriorityFactor]  # 최대 3개
    # 세부 조건 (선택)
    # 광고주가 직접 지정한 경쟁사 브랜드명. '경쟁사'는 정의상 광고주만 아는 정보라
    # (같은 업종이어도 경쟁이 아닐 수 있고 다른 업종이어도 경쟁일 수 있다) 추론하지 않고 입력받는다.
    # 비어 있으면 경쟁사 하드 필터는 적용되지 않는다 — check_hard_exclusions가 그 사실을 요약에 남긴다.
    competitor_brands: Optional[list[str]]
    content_format: Optional[list[ContentFormat]]
    post_duration: Optional[PostDuration]
    brand_tone: Optional[str]  # '기타 직접 입력'이 있으므로 str 유지
    exclude_types: Optional[list[ExcludeType]]  # 최대 3개
    # map_input이 걸러낸, ExcludeType에 없는 값들. 경계에서 조용히 버리면 광고주는 제외했다고
    # 믿는데 필터가 안 걸린다 — check_hard_exclusions가 이걸 읽어 요약에 남긴다.
    # (정상 경로에선 항상 비어 있다. supervisor가 재시도하며 라벨을 타이핑할 때만 채워진다.)
    unrecognized_exclude_types: Optional[list[str]]


# ============================================================
# 후보 풀 — build_candidate_pool 이 /candidates.json 에 저장하는 모양
# ============================================================
# 후보 선발 점수의 세부 내역 (가중치 적용 전 원점수 3종)
class ScoreBreakdown(TypedDict):
    product_brand_fit_score: float  # 가중치 0.4 적용 전 원점수
    ad_goal_score: float  # 가중치 0.3 적용 전 원점수
    priority_factor_score: float  # 가중치 0.3 적용 전 원점수


# 후보 1명 (선발 점수 + 예산 상태)
class Candidate(TypedDict):
    influencer_id: str
    screen_name: str
    base_score: float  # score_breakdown 가중 합산 결과 (0~1)
    score_breakdown: ScoreBreakdown
    budget_status: BudgetStatus  # 사실상 budget_fit / budget_near_boundary 만 들어옴


# ============================================================
# 평가 차원 데이터 모양 (각 도구가 VFS /scores_*.json 에 저장하는 값)
# ============================================================
# 정량 지표 (참여율·광고 피로도·성과 안정성 등) — evaluate_quantitative
class QuantitativeMetrics(TypedDict):
    engagement_rate: float  # 참여율 (%)
    avg_engagement_count: float  # 평균 참여수
    post_frequency: int  # 최근 30일 게시물 수
    ad_post_ratio: float  # 광고 게시물 비율 (%)
    ad_engagement_rate: float  # 광고 게시물 참여율 (%)
    # 광고 피로도 지수 (0~1). None = 측정 불가 — 광고 이력이 없거나 참여율이 수집되지 않은 경우.
    # 0.0("피로도 없음")과 반드시 구분할 것: 협찬 경험이 없는 계정을 '광고 반응이 좋다'고 읽으면 안 된다.
    ad_fatigue_index: Optional[float]
    performance_stability: float  # 성과 안정성 (중앙값 ÷ 평균값)
    performance_variance: float  # 성과 분산


# 광고주 참고용 경고 1건 (제거 사유 아님, 의사결정 보조)
class WarningFlag(TypedDict):
    flag: Literal[
        "reels_no_history",
        "ad_ratio_high",
        "ad_fatigue_high",
        "performance_unstable",
        "cost_estimate_low_confidence",
        "ad_fatigue_low_confidence",
    ]
    message: str


# 경쟁사 협업 탐지 결과 (협업 이력의 일부)
class CompetitorInfo(TypedDict):
    # True=경쟁사 확인 / False=확인했고 없음 / None=**확인 안 함**.
    # 판정은 광고주가 '경쟁사 제외'를 골랐을 때만 돌아서, 안 골랐으면 물어본 적조차 없다.
    # 그걸 False로 적으면 '깨끗함을 확인했다'는 없는 근거가 리포트로 나간다.
    # (ad_fatigue_index가 '측정 불가'를 None으로 두는 것과 같은 이유.)
    competitor_detected: Optional[bool]
    competitor_brand: Optional[str]
    confidence_score: Optional[float]
    detection_basis: Optional[str]


# 최근 3개월 월별 광고 게시물 수 추이
class RecentAdTrend(TypedDict):
    three_months_ago: int
    two_months_ago: int
    one_month_ago: int


# 카테고리별 협업 건수 집계
class CollaborationByCategory(TypedDict):
    beauty: int
    fashion: int
    food: int
    fitness: int
    lifestyle: int
    tech: int
    etc: int


# 후보의 협업 이력 종합 (카테고리·경쟁사·추이·근거 링크)
class CollaborationHistory(TypedDict):
    by_category: CollaborationByCategory
    similar_category_exists: bool
    competitor_info: CompetitorInfo
    recent_ad_trend: RecentAdTrend
    reference_links: list[str]  # 최대 5개


# 추정 단가 — evaluate_budget_fit (/scores_budget.json)
# 콘텐츠 형식 기준 기본 추정 단가
class EstimatedCostBase(TypedDict):
    selected_format: ContentFormat
    is_default: bool  # 콘텐츠 형식 미선택 → 기본값(feed) 적용 여부
    base_cost: int  # 단위: 원
    reels_fallback: bool  # 릴스 조회수 없어 fallback 공식 사용 여부


# 게시 유지 기간까지 반영한 최종 추정 단가
class EstimatedCostFinal(TypedDict):
    duration_coefficient: float  # 게시 유지 기간 조정 계수
    final_cost: int


# 추정 단가 대비 예산 적합도 정보 (초과 금액·비율 포함)
class EstimatedCostBudgetFit(TypedDict):
    status: BudgetStatus
    negotiation_flag: bool
    max_budget: int
    budget_gap: Optional[int]  # 예산 초과 금액 (budget_near_boundary만)
    budget_gap_ratio: Optional[float]  # 예산 초과 비율 (budget_near_boundary만)


# 추정 단가 전체 컨테이너 (base + final + 예산 적합도)
class EstimatedCost(TypedDict):
    base: EstimatedCostBase
    final: EstimatedCostFinal
    budget_fit: EstimatedCostBudgetFit


# 콘텐츠 주제 분포 (일상/리뷰/정보/감성 비율)
class ContentDistribution(TypedDict):
    daily_life: float
    review: float
    information: float
    emotional: float


# 콘텐츠 톤 & 스타일 분석 결과 (LLM) — evaluate_brand_fit
class ToneAnalysis(TypedDict):
    caption_style: str
    main_hashtag_categories: list[str]
    content_distribution: ContentDistribution
    self_positioning: str
    tone_match_score: float
    tone_match_reasoning: str
    low_confidence: bool


# 광고 크리에이티브 스타일 분석 결과 (LLM) — evaluate_brand_fit
class CreativeAnalysis(TypedDict):
    ad_expression_style: Literal["일상 녹여내기형", "직접 소개형", "혼합형"]
    ad_caption_tone: Literal["진정성 후기형", "공식 홍보형", "혼합형"]
    engagement_method: Literal["댓글 유도", "링크 클릭 유도", "저장 유도", "혼합"]
    creative_fit_score: float
    creative_fit_reasoning: str
    data_insufficient: bool
    low_confidence: bool


# 브랜드 핏 종합 판단 (톤+크리에이티브) — /scores_brandfit.json
class BrandFit(TypedDict):
    tone_match_score: float
    creative_fit_score: float
    score: float  # (tone × 0.5) + (creative × 0.5)
    low_confidence: bool
    judgment: Literal["적합", "보통", "부적합"]
    passed: bool  # pass는 Python 예약어 → passed
    summary: str
    caution: Optional[str]  # "보통" 판정 시에만 작성


# 실시간 평판 리스크 분석 결과 (웹검색 + LLM) — brand-safety subagent
class ReputationRisk(TypedDict):
    search_conducted_at: str  # "YYYY-MM-DD"
    new_issue_found: bool
    issue_severity: Optional[Literal["minor", "critical"]]
    issue_summary: Optional[str]
    reputation_risk_score: float  # 낮을수록 안전 (0~1)
    reasoning: str
    db_flag_updated: bool
    operator_review_required: bool


# 광고 법규 리스크 점검 결과 (민감 업종·표기·과장 광고) — brand-safety subagent
class LegalRisk(TypedDict):
    sensitive_category: bool
    sensitive_category_reason: Optional[str]
    ad_disclosure_compliant: bool
    ad_disclosure_note: Optional[str]
    exaggeration_history: bool
    exaggeration_note: Optional[str]
    legal_risk_score: float  # 낮을수록 안전 (0~1)
    reasoning: str
    legal_note: Optional[str]


# 브랜드 세이프티 종합 판단 (평판+법규) — /scores_safety.json
class BrandSafety(TypedDict):
    reputation_risk_score: float
    legal_risk_score: float
    score: float  # (reputation × 0.7) + (legal × 0.3), 낮을수록 안전
    judgment: Literal["안전", "주의", "위험"]
    passed: bool
    immediate_removal: bool
    immediate_removal_reason: Optional[str]
    warning: Optional[str]  # "주의" 판정 시에만 작성
    operator_review_required: bool
    summary: str


# ============================================================
# 출력 계약 — rank_and_shortlist 가 /recommendation.json 에 쓰고,
# recommend()가 그대로 추출해 supervisor/리포트 agent에게 반환한다.
# ============================================================
# 최종 추천 후보 1명 (순위·최종 종합 점수·차원별 점수)
class FinalRecommendation(TypedDict):
    rank: int
    budget_group: Optional[BudgetGroup]  # 300만원 이상일 때만 존재
    influencer_id: str
    screen_name: str
    final_score: float
    base_score: float
    brand_fit_score: float
    brand_safety_score: float
    warning_count: int
    warning_deduction: float
    budget_status: BudgetStatus
    negotiation_flag: bool
    # ── 판단 근거 (리포트용) ─────────────────────────────────────────
    # 리포트 agent가 '왜 제외됐는지 / 왜 이 점수인지'를 설명하려면 점수만으로는 부족하다.
    # 값은 전부 각 차원 도구가 이미 만들어 둔 것이라 새로 계산하지 않는다.
    # 무거운 원본(tone_analysis·creative_analysis·reputation_risk·legal_risk 전체)은 싣지 않고
    # 사람이 읽을 수 있는 한 줄 요약(summary)과 판정만 담는다 — supervisor LLM 컨텍스트를
    # 통과하는 값이라 벌크를 넣으면 이 아키텍처의 'LLM엔 요약만' 원칙이 깨진다.
    score_breakdown: Optional[ScoreBreakdown]  # 선발 점수 3분해(제품적합·광고목표·우선요소)
    metrics: Optional[QuantitativeMetrics]  # 참여율·광고피로도·성과안정성 등
    warnings: list[WarningFlag]  # flag + 사람이 읽을 message (tier1은 flag 문자열만 — 크기 때문)
    brand_fit_judgment: Optional[str]  # 적합 / 보통 / 부적합
    brand_fit_summary: Optional[str]
    brand_safety_judgment: Optional[str]  # 안전 / 주의 / 위험
    brand_safety_summary: Optional[str]
    estimated_cost: Optional[int]  # 게시 유지 기간까지 반영한 최종 추정 단가(원)


# 대기 1순위 — 평가는 통과했으나 최종 순위에 밀린 후보 (탈락 아님)
class WaitlistTier1Item(TypedDict):
    influencer_id: str
    screen_name: str
    final_score: float
    budget_group: Optional[BudgetGroup]
    budget_status: BudgetStatus
    negotiation_flag: bool
    reason_not_selected: str
    warnings: list[str]  # WarningFlag의 flag 문자열만


# 대기 2순위 — 하드 제외된 후보 (운영자 검토용)
class WaitlistTier2Item(TypedDict):
    influencer_id: str
    screen_name: str
    base_score: float
    budget_status: BudgetStatus
    removal_reason: str
    removal_detail: Optional[str]
    operator_review_required: bool
    restored: bool


# 대기 목록 컨테이너 (tier1 + tier2)
class Waitlist(TypedDict):
    tier1: list[WaitlistTier1Item]
    tier2: list[WaitlistTier2Item]


# 단계별 제거 수 분해 (supervisor가 "후보가 어디서 빠졌는지" 정확히 판단)
class RemovedBreakdown(TypedDict):
    activity_filtered: int  # 활동 점검 탈락(비공개/비활동/장기 미게시)
    budget_cut: int  # 예산 1차 컷(budget_outlier)
    hard_excluded: int  # 하드 필터(콘텐츠/평판 danger/경쟁사)
    safety_removed: int  # brand-safety 즉시제거(critical 논란/민감업종+과장광고) → tier2 운영자 검토
    final_unselected: int  # 평가는 통과했으나 최종 순위 밖(= 대기 tier1)


# 추천 결과 통계
class ResultMeta(TypedDict):
    total_candidates: int
    total_recommended: int
    total_removed: int
    removed_breakdown: RemovedBreakdown


# 추천 agent 최종 출력 = supervisor가 받는 계약.
# status(합격/불합격) 판정은 하지 않는다 — 결과가 충분한지/조건을 바꿀지는
# 상위(supervisor) 에이전트가 raw 결과를 보고 직접 판단한다.
class RecommendationResult(TypedDict):
    recommendations: list[FinalRecommendation]
    waitlist: Waitlist
    meta: ResultMeta
