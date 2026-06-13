"""추천 sub-agent의 LangGraph State 스키마.

12주차 설계의 Step 2~7 파이프라인이 공유하는 State를 TypedDict로 정의한다.
각 노드는 이 State를 읽고 자기 스텝 결과를 덧붙이는 방식으로 동작한다.

설계 노트(13주차):
- 고정 선택지는 전부 Literal → 오타를 타입 체커/IDE가 즉시 잡는다.
- Step3~6 Candidate는 상속으로 필드를 누적한다(Step2Candidate가 베이스).
- Python 예약어 `pass`는 필드명으로 못 쓰므로 BrandFit/ BrandSafety는 `passed`로 명명.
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

ExcludeType = Literal[
    "광고 게시물 비율이 높은 계정",
    "최근 논란 또는 부정 이슈가 확인된 계정",
    "브랜드와 무관한 논쟁성 콘텐츠 비중이 높은 계정",
    "자극적이거나 선정적인 콘텐츠가 많은 계정",
    "브랜드 톤과 맞지 않는 유머/밈 중심 계정",
    "댓글 반응이 부정적인 계정",
    "팔로워 수 대비 참여율이 낮은 계정",
    "최근 게시 활동이 적은 계정",
    "최근 경쟁사 광고 이력이 있는 계정",
]


# ============================================================
# Step 1: 캠페인 브리프 (sub-agent 입력)
# supervisor가 검증을 마치고 넘겨주는 값. 이 형태가 곧 입출력 '계약'.
# ============================================================
class CampaignInput(TypedDict):
    # 1단계: 기본 입력 (필수)
    product: str
    brand: str
    budget: Literal[
        "10만원 미만",
        "10만~50만원",
        "50만~100만원",
        "100만~300만원",
        "300만~500만원",
        "500만~1000만원",
        "1000만원 이상",
        "아직 정해지지 않음",
    ]
    # 2단계: 추천 정확도 높이기 (필수)
    ad_goal: Literal[
        "많은 사람에게 브랜드를 알리고 싶어요",
        "신제품/서비스 출시를 알리고 싶어요",
        "구매나 예약으로 이어지게 하고 싶어요",
        "앱 다운로드/회원가입을 늘리고 싶어요",
        "이벤트 참여를 늘리고 싶어요",
        "브랜드 SNS 팔로워를 늘리고 싶어요",
        "잘 모르겠어요",
    ]
    priority_factors: list[PriorityFactor]  # 최대 3개
    # 3단계: 세부 조건 (선택)
    content_format: Optional[list[ContentFormat]]
    post_duration: Optional[Literal["1개월", "3개월 (90일)", "6개월 (180일)", "1년 이상"]]
    brand_tone: Optional[str]  # '기타 직접 입력'이 있으므로 str 유지
    exclude_types: Optional[list[ExcludeType]]  # 최대 3개


class SessionState(TypedDict):
    input: CampaignInput


# ============================================================
# Step 2: 후보 풀 생성
# ============================================================
class ScoreBreakdown(TypedDict):
    product_brand_fit_score: float  # 가중치 0.4 적용 전 원점수
    ad_goal_score: float  # 가중치 0.3 적용 전 원점수
    priority_factor_score: float  # 가중치 0.3 적용 전 원점수


class Step2Candidate(TypedDict):
    influencer_id: str
    screen_name: str
    step2_score: float  # score_breakdown 가중 합산 결과 (0~1)
    score_breakdown: ScoreBreakdown
    budget_status: BudgetStatus  # 사실상 budget_fit / budget_near_boundary 만 들어옴


class Step2Meta(TypedDict):
    total_db_candidates: int
    passed_activity_check: int
    passed_budget_cut: int
    extracted_top_n: int


class Step2State(TypedDict):
    candidates: list[Step2Candidate]  # step2_score 내림차순 정렬된 상위 n명
    meta: Step2Meta


# ============================================================
# Step 3: Hard Filter
# ============================================================
class Step3EstimatedCost(TypedDict):
    selected_format: ContentFormat
    is_default: bool  # 콘텐츠 형식 미선택 → 기본값(feed) 적용 여부
    base_cost: int  # 단위: 원
    reels_fallback: bool  # 릴스 조회수 없어 fallback 공식 사용 여부


class Step3Candidate(Step2Candidate):
    negotiation_flag: bool
    estimated_cost: Optional[Step3EstimatedCost]  # budget_near_boundary만 채워짐


class Step3RemovedCandidate(TypedDict):
    influencer_id: str
    screen_name: str
    step2_score: float
    removed_at_step: int
    removal_reason: str  # "reputation_flag = danger", "content_flag", "competitor_detected" 등
    removal_detail: Optional[str]
    is_operator_reviewed: bool
    restored: bool


class Step3State(TypedDict):
    candidates: list[Step3Candidate]
    removed: list[Step3RemovedCandidate]


# ============================================================
# Step 4: 정량 평가
# ============================================================
class QuantitativeMetrics(TypedDict):
    engagement_rate: float  # 참여율 (%)
    avg_engagement_count: float  # 평균 참여수
    post_frequency: int  # 최근 30일 게시물 수
    ad_post_ratio: float  # 광고 게시물 비율 (%)
    ad_engagement_rate: float  # 광고 게시물 참여율 (%)
    ad_fatigue_index: float  # 광고 피로도 지수 (0~1)
    performance_stability: float  # 성과 안정성 (중앙값 ÷ 평균값)
    performance_variance: float  # 성과 분산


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


class CompetitorInfo(TypedDict):
    competitor_detected: bool
    competitor_brand: Optional[str]
    confidence_score: Optional[float]
    detection_basis: Optional[str]


class RecentAdTrend(TypedDict):
    three_months_ago: int
    two_months_ago: int
    one_month_ago: int


class CollaborationByCategory(TypedDict):
    beauty: int
    fashion: int
    food: int
    fitness: int
    lifestyle: int
    tech: int
    etc: int


class CollaborationHistory(TypedDict):
    by_category: CollaborationByCategory
    similar_category_exists: bool
    competitor_info: CompetitorInfo
    recent_ad_trend: RecentAdTrend
    reference_links: list[str]  # 최대 5개


class Step4EstimatedCostBase(TypedDict):
    selected_format: ContentFormat
    is_default: bool
    base_cost: int
    reels_fallback: bool


class Step4EstimatedCostFinal(TypedDict):
    duration_coefficient: float  # 게시 유지 기간 조정 계수
    final_cost: int


class Step4EstimatedCostBudgetFit(TypedDict):
    status: BudgetStatus
    negotiation_flag: bool
    max_budget: int
    budget_gap: Optional[int]  # 예산 초과 금액 (budget_near_boundary만)
    budget_gap_ratio: Optional[float]  # 예산 초과 비율 (budget_near_boundary만)


class Step4EstimatedCost(TypedDict):
    base: Step4EstimatedCostBase
    final: Step4EstimatedCostFinal
    budget_fit: Step4EstimatedCostBudgetFit


class Step4Candidate(Step3Candidate):
    quantitative: QuantitativeMetrics
    warnings: list[WarningFlag]
    collaboration_history: CollaborationHistory
    # Step3의 Optional[Step3EstimatedCost]를 Full 버전으로 교체.
    # (TypedDict는 상속 필드 타입 변경을 타입 체커가 경고하므로 ignore 처리)
    estimated_cost: Step4EstimatedCost  # type: ignore[misc]


class Step4State(TypedDict):
    candidates: list[Step4Candidate]


# ============================================================
# Step 5: 브랜드 핏 평가
# ============================================================
class ContentDistribution(TypedDict):
    daily_life: float
    review: float
    information: float
    emotional: float


class ToneAnalysis(TypedDict):
    caption_style: str
    main_hashtag_categories: list[str]
    content_distribution: ContentDistribution
    self_positioning: str
    tone_match_score: float
    tone_match_reasoning: str
    low_confidence: bool


class CreativeAnalysis(TypedDict):
    ad_expression_style: Literal["일상 녹여내기형", "직접 소개형", "혼합형"]
    ad_caption_tone: Literal["진정성 후기형", "공식 홍보형", "혼합형"]
    engagement_method: Literal["댓글 유도", "링크 클릭 유도", "저장 유도", "혼합"]
    creative_fit_score: float
    creative_fit_reasoning: str
    data_insufficient: bool
    low_confidence: bool


class BrandFit(TypedDict):
    tone_match_score: float
    creative_fit_score: float
    score: float  # (tone × 0.5) + (creative × 0.5)
    low_confidence: bool
    judgment: Literal["적합", "보통", "부적합"]
    passed: bool  # pass는 Python 예약어 → passed
    summary: str
    caution: Optional[str]  # "보통" 판정 시에만 작성


class Step5Candidate(Step4Candidate):
    tone_analysis: ToneAnalysis
    creative_analysis: CreativeAnalysis
    brand_fit: BrandFit


class Step5RemovedCandidate(TypedDict):
    influencer_id: str
    screen_name: str
    removal_reason: str
    brand_fit_score: float


class Step5State(TypedDict):
    candidates: list[Step5Candidate]
    removed: list[Step5RemovedCandidate]


# ============================================================
# Step 6: 브랜드 세이프티 점검
# ============================================================
class ReputationRisk(TypedDict):
    search_conducted_at: str  # "YYYY-MM-DD"
    new_issue_found: bool
    issue_severity: Optional[Literal["minor", "critical"]]
    issue_summary: Optional[str]
    reputation_risk_score: float  # 낮을수록 안전 (0~1)
    reasoning: str
    db_flag_updated: bool
    operator_review_required: bool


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


class Step6Candidate(Step5Candidate):
    reputation_risk: ReputationRisk
    legal_risk: LegalRisk
    brand_safety: BrandSafety


class Step6RemovedCandidate(TypedDict):
    influencer_id: str
    screen_name: str
    removal_reason: str
    brand_safety_score: float


class Step6State(TypedDict):
    candidates: list[Step6Candidate]
    removed: list[Step6RemovedCandidate]


# ============================================================
# Step 7: 쇼트리스트 확정
# ============================================================
class FinalRecommendation(TypedDict):
    rank: int
    budget_group: Optional[BudgetGroup]  # 300만원 이상 선택 시에만 존재
    influencer_id: str
    screen_name: str
    final_score: float
    step2_score: float
    brand_fit_score: float
    brand_safety_score: float
    warning_count: int
    warning_deduction: float
    budget_status: BudgetStatus
    negotiation_flag: bool


class WaitlistTier1Item(TypedDict):
    """Step 6까지 통과했으나 순위에서 밀린 후보 (탈락 아님)."""

    influencer_id: str
    screen_name: str
    final_score: float
    budget_group: Optional[BudgetGroup]
    budget_status: BudgetStatus
    negotiation_flag: bool
    reason_not_selected: str
    warnings: list[str]  # WarningFlag의 flag 문자열만


class WaitlistTier2Item(TypedDict):
    """Step 3에서 경미한 사유로 제거된 후보 (운영자 검토 후 활용)."""

    influencer_id: str
    screen_name: str
    step2_score: float
    budget_status: BudgetStatus
    removal_reason: str
    removal_detail: Optional[str]
    operator_review_required: bool
    restored: bool


class Waitlist(TypedDict):
    tier1: list[WaitlistTier1Item]
    tier2: list[WaitlistTier2Item]


class Step7State(TypedDict):
    final_recommendations: list[FinalRecommendation]
    waitlist: Waitlist


# ============================================================
# 최상위 State (LangGraph 그래프의 공유 메모리)
# 그래프 시작 시 session만 채워져 있고, 각 노드가 step2~step7을 덧붙인다.
# ============================================================
class AgentState(TypedDict):
    session: SessionState
    step2: Optional[Step2State]
    step3: Optional[Step3State]
    step4: Optional[Step4State]
    step5: Optional[Step5State]
    step6: Optional[Step6State]
    step7: Optional[Step7State]


# ============================================================
# sub-agent 출력 계약 (supervisor / 리포트 생성 agent에게 반환)
# ============================================================
RecommendationStatus = Literal["success", "insufficient_results", "no_candidates"]


class ResultMeta(TypedDict):
    total_candidates_step2: int
    total_passed_step7: int
    total_removed: int


class RecommendationResult(TypedDict):
    status: RecommendationStatus
    recommendations: list[FinalRecommendation]
    waitlist: Waitlist
    meta: ResultMeta
    full_state: AgentState  # 리포트 생성 agent가 스텝별 리포트를 만들 때 사용
