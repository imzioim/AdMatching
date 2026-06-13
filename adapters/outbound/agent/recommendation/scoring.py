"""순수 점수 계산 함수 (Step 2·3·7).

설계 노트:
- 원설계의 임베딩 코사인 유사도는 Phase 2에서 '카테고리/키워드 룰 매칭'으로 대체.
  (Phase 4에서 bge-m3 임베딩으로 교체 예정)
- 모든 지표는 '후보 풀 전체' 기준 min-max 정규화 후 가중 합산.
- 분모 0(후보가 1명이거나 전부 동일값)이면 정규화값 0.5 고정.
- 가중치/임계값은 12주차 초기 가설값 그대로.
"""

import statistics
from dataclasses import dataclass
from typing import Optional

from adapters.outbound.agent.recommendation.read_model import (
    InfluencerProfile,
    ReputationFlag,
)
from adapters.outbound.agent.recommendation.state import (
    BudgetStatus,
    CampaignInput,
    ContentFormat,
    ScoreBreakdown,
    Step2Candidate,
)

# ============================================================
# 예산 / 단가 상수 테이블
# ============================================================
# 예산 선택값 → budget_fit 팔로워 상한 (None = 상한 없음, 전체 budget_fit)
_BUDGET_FIT_UPPER: dict[str, Optional[int]] = {
    "10만원 미만": 10_000,
    "10만~50만원": 30_000,
    "50만~100만원": 100_000,
    "100만~300만원": 300_000,
    "300만~500만원": 500_000,
    "500만~1000만원": 1_000_000,
    "1000만원 이상": None,
    "아직 정해지지 않음": None,
}
# 예산 선택값 → 최대 예산 금액(원). Step 3 정밀 컷에서 추정 단가와 비교 (None = 금액 컷 없음)
_BUDGET_MAX_WON: dict[str, Optional[int]] = {
    "10만원 미만": 100_000,
    "10만~50만원": 500_000,
    "50만~100만원": 1_000_000,
    "100만~300만원": 3_000_000,
    "300만~500만원": 5_000_000,
    "500만~1000만원": 10_000_000,
    "1000만원 이상": None,
    "아직 정해지지 않음": None,
}
# 콘텐츠 형식별 상한선 조정 계수 (단가 높을수록 섭외 가능 상한 낮아짐)
_FORMAT_UPPER_COEF: dict[str, float] = {"feed": 1.0, "reels": 0.5, "story": 1.45, "live": 1.0}
# 복수 콘텐츠 형식 선택 시 단가가 가장 높은 형식 기준 (값 작을수록 비쌈)
_FORMAT_COST_RANK: dict[str, int] = {"reels": 0, "live": 1, "feed": 2, "story": 3}
# 게시 유지 기간별 상한선 조정 계수
_DURATION_UPPER_COEF: dict[str, float] = {
    "1개월": 1.0, "3개월 (90일)": 0.9, "6개월 (180일)": 0.85, "1년 이상": 0.8,
}
# 게시 유지 기간별 추정 단가 가산 계수 (Step 3·4 단가 계산용)
_DURATION_COST_COEF: dict[str, float] = {
    "1개월": 1.0, "3개월 (90일)": 1.1, "6개월 (180일)": 1.15, "1년 이상": 1.2,
}
NEAR_BOUNDARY_BUFFER = 1.5  # budget_fit 상한 × 1.5 = near_boundary 상한
NEGOTIABLE_RATIO = 1.2  # 최대 예산 × 1.2 까지는 협상 가능 후보로 유지
_FEED_RATE = 10_000  # 피드 단가: (팔로워 ÷ 1,000) × 1만원
_REELS_RATE = 20_000  # 릴스 단가: (조회수 ÷ 1,000) × 2만원
_STORY_COEF = 0.55  # 스토리 단가 = 피드 × 0.55 (가설값)


def budget_max_won(budget: str) -> Optional[int]:
    return _BUDGET_MAX_WON.get(budget)


def highest_cost_format(formats: Optional[list[str]]) -> ContentFormat:
    """복수 선택 시 단가가 가장 높은 형식을 반환. 미선택 시 'feed'."""
    if not formats:
        return "feed"
    return min(formats, key=lambda f: _FORMAT_COST_RANK.get(f, 99))  # type: ignore[return-value]


def budget_follower_threshold(
    budget: str, content_format: Optional[list[str]], post_duration: Optional[str]
) -> Optional[float]:
    """budget_fit 팔로워 상한 (콘텐츠 형식·게시 유지 기간 조정 반영). None = 무제한."""
    base = _BUDGET_FIT_UPPER.get(budget)
    if base is None:
        return None
    coef = _FORMAT_UPPER_COEF[highest_cost_format(content_format)]
    if post_duration:
        coef *= _DURATION_UPPER_COEF.get(post_duration, 1.0)
    return base * coef


def classify_budget_status(
    followers: int, budget: str, content_format: Optional[list[str]], post_duration: Optional[str]
) -> BudgetStatus:
    upper = budget_follower_threshold(budget, content_format, post_duration)
    if upper is None:
        return "budget_fit"
    if followers <= upper:
        return "budget_fit"
    if followers <= upper * NEAR_BOUNDARY_BUFFER:
        return "budget_near_boundary"
    return "budget_outlier"


def min_max_normalize(values: list[float]) -> list[float]:
    """후보 풀 전체 기준 0~1 정규화. 분모 0이면 전부 0.5."""
    if not values:
        return []
    lo, hi = min(values), max(values)
    if hi == lo:
        return [0.5] * len(values)
    return [(v - lo) / (hi - lo) for v in values]


@dataclass(frozen=True)
class CostEstimate:
    selected_format: str
    is_default: bool
    base_cost: int
    reels_fallback: bool
    duration_coefficient: float
    final_cost: int


def estimate_cost(
    profile: InfluencerProfile, content_format: Optional[list[str]], post_duration: Optional[str]
) -> CostEstimate:
    """태그바이 공식 기준 추정 단가. 복수 형식은 최고가 형식 기준."""
    selected = highest_cost_format(content_format)
    is_default = not content_format
    reels_fallback = False
    if selected == "reels":
        if profile.reels_views_available and profile.reels_avg_views:
            base = round(profile.reels_avg_views / 1000 * _REELS_RATE)
        else:  # 조회수 없음 → 팔로워 기반 fallback
            base = round(profile.follower_count / 1000 * _REELS_RATE)
            reels_fallback = True
    elif selected == "story":
        base = round(profile.follower_count / 1000 * _FEED_RATE * _STORY_COEF)
    else:  # feed, live(협의 기준 → 피드 공식 대체)
        base = round(profile.follower_count / 1000 * _FEED_RATE)
    dcoef = _DURATION_COST_COEF.get(post_duration, 1.0) if post_duration else 1.0
    return CostEstimate(selected, is_default, base, reels_fallback, dcoef, round(base * dcoef))


# ============================================================
# 카테고리/평판 룰 매칭 (임베딩 대체 — Phase 4에서 교체)
# ============================================================
_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "beauty": ("화장품", "스킨케어", "뷰티", "선크림", "메이크업", "코스메틱", "향수", "헤어", "비건"),
    "fashion": ("패션", "의류", "옷", "신발", "액세서리", "코디", "룩"),
    "food": ("음식", "식품", "음료", "맛집", "요리", "간식", "건강식품", "다이어트"),
    "fitness": ("운동", "헬스", "피트니스", "요가", "홈트", "단백질", "보충제"),
    "lifestyle": ("일상", "라이프", "여행", "인테리어", "생활"),
    "tech": ("테크", "전자", "가전", "앱", "it", "디지털", "스마트"),
}


def infer_target_category(product: str, brand: str) -> Optional[str]:
    """제품/브랜드 설명에서 키워드로 타겟 카테고리 추론. 실패 시 None."""
    text = f"{product} {brand}".lower()
    best, best_hits = None, 0
    for cat, kws in _CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in kws if kw.lower() in text)
        if hits > best_hits:
            best, best_hits = cat, hits
    return best


def category_fit_score(profile: InfluencerProfile, target_category: Optional[str]) -> float:
    """카테고리 일치도 (0~1). 임베딩 유사도의 룰 기반 대체."""
    if target_category is None:
        return 0.5  # 추론 실패 → 중립
    if profile.category == target_category:
        return 1.0
    kws = _CATEGORY_KEYWORDS.get(target_category, ())
    tags = " ".join(profile.top_hashtags).lower()
    if any(kw.lower() in tags for kw in kws):
        return 0.6  # 해시태그로 부분 일치
    return 0.2


def reputation_score(flag: ReputationFlag) -> float:
    return {"clean": 1.0, "caution": 0.3, "unknown": 0.5, "danger": 0.0}.get(flag, 0.5)


def detect_competitor(profile: InfluencerProfile, brand: str) -> bool:
    """경쟁사 협업 탐지. Phase 4에서 LLM 기반으로 구현 — 현재는 항상 False."""
    return False


# ============================================================
# Step 2 후보 선발 점수
# ============================================================
def _ad_goal_score(goal: str, i: int, norm: dict[str, list[float]]) -> float:
    f, ae, pf = norm["followers"][i], norm["avg_eng"][i], norm["post_freq"][i]
    er, aer, ac = norm["eng_rate"][i], norm["ad_eng_rate"][i], norm["avg_comment"][i]
    if goal == "많은 사람에게 브랜드를 알리고 싶어요":
        return f * 0.6 + ae * 0.4
    if goal == "신제품/서비스 출시를 알리고 싶어요":
        return f * 0.5 + pf * 0.3 + er * 0.2
    if goal == "구매나 예약으로 이어지게 하고 싶어요":
        return er * 0.6 + aer * 0.3 + f * 0.1
    if goal == "앱 다운로드/회원가입을 늘리고 싶어요":
        return er * 0.5 + pf * 0.3 + f * 0.2
    if goal == "이벤트 참여를 늘리고 싶어요":
        return er * 0.5 + ac * 0.3 + pf * 0.2
    if goal == "브랜드 SNS 팔로워를 늘리고 싶어요":
        return er * 0.5 + pf * 0.3 + f * 0.2
    return (f + ae + pf + er + aer + ac) / 6  # "잘 모르겠어요" → 균형 점수


def _priority_factor_score(
    factors: list[str], i: int, norm: dict[str, list[float]],
    profile: InfluencerProfile, target_cat: Optional[str],
) -> float:
    subs = {
        "팔로워 수": norm["followers"][i] * 0.7 + norm["eng_rate"][i] * 0.3,
        "참여율 (Engagement Rate)": norm["eng_rate"][i],
        "광고 단가 (비용 효율)": norm["cost_eff"][i],
        "인플루언서 이미지/평판": reputation_score(profile.reputation_flag),
        "과거 광고 협업 이력": norm["collab"][i],
        "낮은 광고 게시물 비율": norm["low_ad"][i],
        "높은 게시 빈도": norm["post_freq"][i],
        "광고 아이템과의 높은 적합도": category_fit_score(profile, target_cat),
    }
    # '균형 있게 추천받기'이거나 선택이 비면 전체 평균
    if not factors or "균형 있게 추천받기" in factors:
        return sum(subs.values()) / len(subs)
    selected = [subs[f] for f in factors if f in subs]
    return sum(selected) / len(selected) if selected else sum(subs.values()) / len(subs)


def compute_step2_scores(
    pool: list[tuple[InfluencerProfile, BudgetStatus]], campaign: CampaignInput
) -> list[Step2Candidate]:
    """후보 풀(활동·예산 컷 통과)에 Step 2 후보 선발 점수를 부여한다."""
    if not pool:
        return []
    profiles = [p for p, _ in pool]
    target_cat = infer_target_category(campaign["product"], campaign["brand"])
    content_format = campaign.get("content_format")
    post_duration = campaign.get("post_duration")
    max_won = budget_max_won(campaign["budget"])

    if max_won:
        cost_eff_raw = [
            (max_won - estimate_cost(p, content_format, post_duration).final_cost) / max_won
            for p in profiles
        ]
    else:
        cost_eff_raw = [0.5] * len(profiles)  # 예산 미정 → 중립

    norm = {
        "followers": min_max_normalize([float(p.follower_count) for p in profiles]),
        "avg_eng": min_max_normalize([p.avg_engagement_count for p in profiles]),
        "post_freq": min_max_normalize([float(p.post_frequency) for p in profiles]),
        "eng_rate": min_max_normalize([p.engagement_rate for p in profiles]),
        "ad_eng_rate": min_max_normalize([p.ad_engagement_rate for p in profiles]),
        "avg_comment": min_max_normalize([p.avg_comment_count for p in profiles]),
        "low_ad": min_max_normalize([1 - p.ad_post_ratio / 100 for p in profiles]),
        "collab": min_max_normalize([float(len(p.collaborated_brands)) for p in profiles]),
        "cost_eff": min_max_normalize(cost_eff_raw) if max_won else cost_eff_raw,
    }

    goal = campaign["ad_goal"]
    factors = campaign["priority_factors"]
    results: list[Step2Candidate] = []
    for i, (profile, bs) in enumerate(pool):
        product_brand_fit = category_fit_score(profile, target_cat)
        ad_goal_s = _ad_goal_score(goal, i, norm)
        priority_s = _priority_factor_score(factors, i, norm, profile, target_cat)
        step2 = product_brand_fit * 0.4 + ad_goal_s * 0.3 + priority_s * 0.3
        results.append(
            {
                "influencer_id": profile.influencer_id,
                "screen_name": profile.screen_name,
                "step2_score": round(step2, 4),
                "score_breakdown": {
                    "product_brand_fit_score": round(product_brand_fit, 4),
                    "ad_goal_score": round(ad_goal_s, 4),
                    "priority_factor_score": round(priority_s, 4),
                },
                "budget_status": bs,
            }
        )
    return results


# ============================================================
# Step 4: 정량 평가 (Phase 3)
# ============================================================
# Warning 임계값 (12주차 초기 가설값)
_AD_RATIO_HIGH = 40.0
_AD_FATIGUE_HIGH = 0.5
_PERF_UNSTABLE = 0.5
_MIN_AD_POSTS = 3
_BY_CATEGORY_KEYS = ("beauty", "fashion", "food", "fitness", "lifestyle", "tech", "etc")


def compute_quantitative_metrics(profile: InfluencerProfile) -> dict:
    """DB 저장 크롤링 데이터로 정량 지표 산출 (실시간 크롤링 없음)."""
    eng = profile.engagement_rate
    ad_eng = profile.ad_engagement_rate
    fatigue = max(0.0, 1 - ad_eng / eng) if eng > 0 else 0.0
    samples = list(profile.recent_post_engagements)
    if samples:
        mean = statistics.mean(samples)
        median = statistics.median(samples)
        stability = median / mean if mean > 0 else 0.0
        variance = statistics.pvariance(samples) if len(samples) > 1 else 0.0
    else:
        stability, variance = 0.0, 0.0
    return {
        "engagement_rate": round(eng, 2),
        "avg_engagement_count": round(profile.avg_engagement_count, 1),
        "post_frequency": profile.post_frequency,
        "ad_post_ratio": round(profile.ad_post_ratio, 2),
        "ad_engagement_rate": round(ad_eng, 2),
        "ad_fatigue_index": round(fatigue, 3),
        "performance_stability": round(stability, 3),
        "performance_variance": round(variance, 1),
    }


def detect_warnings(
    profile: InfluencerProfile, metrics: dict, content_format: Optional[list[str]]
) -> list[dict]:
    """정량 지표 기반 Warning 탐지 (제거 사유 아님, 광고주 참고용)."""
    reels_selected = bool(content_format) and "reels" in content_format
    warnings: list[dict] = []
    if reels_selected and profile.reels_post_count_6m == 0:
        warnings.append({
            "flag": "reels_no_history",
            "message": "최근 6개월 릴스 업로드 이력이 없어요. 릴스 제작 가능 여부를 사전에 확인하세요.",
        })
    if profile.ad_post_ratio >= _AD_RATIO_HIGH:
        warnings.append({
            "flag": "ad_ratio_high",
            "message": f"최근 게시물 중 광고 비율이 {profile.ad_post_ratio:.0f}%예요. 팔로워의 광고 피로도가 높을 수 있어요.",
        })
    if metrics["ad_fatigue_index"] >= _AD_FATIGUE_HIGH:
        warnings.append({
            "flag": "ad_fatigue_high",
            "message": f"광고 게시물 반응이 일반 게시물 대비 {round(metrics['ad_fatigue_index'] * 100)}% 낮아요. 광고 효과가 제한적일 수 있어요.",
        })
    if profile.recent_post_engagements and metrics["performance_stability"] < _PERF_UNSTABLE:
        warnings.append({
            "flag": "performance_unstable",
            "message": "게시물별 성과 편차가 커요. 특정 게시물에 의존하는 경향이 있을 수 있어요.",
        })
    if reels_selected and (profile.reels_post_count_6m == 0 or not profile.reels_views_available):
        warnings.append({
            "flag": "cost_estimate_low_confidence",
            "message": "릴스 조회수 데이터가 없어 피드 기준으로 단가를 추정했어요. 실제 단가와 차이가 있을 수 있어요.",
        })
    if profile.ad_post_count < _MIN_AD_POSTS:
        warnings.append({
            "flag": "ad_fatigue_low_confidence",
            "message": "광고 게시물 수가 적어 광고 피로도 지수의 신뢰도가 낮아요. 참고용으로만 활용하세요.",
        })
    return warnings


def classify_brand_category(brand_name: str) -> str:
    """협업 브랜드명 → 카테고리 (룰 키워드). Phase 4에서 LLM 분류로 교체 예정."""
    low = brand_name.lower()
    for cat, kws in _CATEGORY_KEYWORDS.items():
        if any(kw.lower() in low for kw in kws):
            return cat
    return "etc"


def build_collaboration_history(profile: InfluencerProfile, target_category: Optional[str]) -> dict:
    by_category = {c: 0 for c in _BY_CATEGORY_KEYS}
    for brand in profile.collaborated_brands:
        by_category[classify_brand_category(brand)] += 1
    similar = target_category is not None and by_category.get(target_category, 0) > 0
    return {
        "by_category": by_category,
        "similar_category_exists": similar,
        # 경쟁사 탐지는 Phase 4 LLM에서 (현재 stub)
        "competitor_info": {
            "competitor_detected": False, "competitor_brand": None,
            "confidence_score": None, "detection_basis": None,
        },
        # 월별 광고 빈도 추이는 크롤링 데이터 미수집 → Phase 4/데이터 보강에서 채움
        "recent_ad_trend": {"three_months_ago": 0, "two_months_ago": 0, "one_month_ago": 0},
        "reference_links": [],
    }


def build_estimated_cost(
    profile: InfluencerProfile, content_format: Optional[list[str]], post_duration: Optional[str],
    budget_status: str, negotiation_flag: bool, max_won: Optional[int],
) -> dict:
    """전체 통과 후보 대상 추정 단가 (base + 게시 유지 기간 반영 final + 예산 적합도)."""
    est = estimate_cost(profile, content_format, post_duration)
    budget_gap = None
    budget_gap_ratio = None
    if max_won is not None and est.final_cost > max_won:
        budget_gap = est.final_cost - max_won
        budget_gap_ratio = round(budget_gap / max_won, 2)
    return {
        "base": {
            "selected_format": est.selected_format, "is_default": est.is_default,
            "base_cost": est.base_cost, "reels_fallback": est.reels_fallback,
        },
        "final": {"duration_coefficient": est.duration_coefficient, "final_cost": est.final_cost},
        "budget_fit": {
            "status": budget_status, "negotiation_flag": negotiation_flag,
            "max_budget": max_won or 0, "budget_gap": budget_gap, "budget_gap_ratio": budget_gap_ratio,
        },
    }


# ============================================================
# Step 5·6 종합 판단 (Phase 4)
# ============================================================
def aggregate_brand_fit(tone: dict, creative: dict) -> dict:
    """ToneAnalysis + CreativeAnalysis → BrandFit. Step 5에서 후보 제거의 유일한 기준."""
    tms = tone["tone_match_score"]
    cfs = creative["creative_fit_score"]
    score = round(tms * 0.5 + cfs * 0.5, 4)
    low_conf = bool(tone.get("low_confidence")) or bool(creative.get("low_confidence"))
    if score >= 0.7:
        judgment, passed, caution = "적합", True, None
    elif score >= 0.4:
        judgment, passed, caution = "보통", True, "톤·표현이 부분적으로 맞아 일부 조율이 필요해요."
    else:
        judgment, passed, caution = "부적합", False, None
    summary = {
        "적합": "콘텐츠 톤과 광고 표현 방식이 브랜드와 잘 어울려요.",
        "보통": "콘텐츠 톤과 광고 표현 방식이 브랜드와 부분적으로 맞아요.",
        "부적합": "콘텐츠 톤·광고 표현 방식이 브랜드와 맞지 않아요.",
    }[judgment]
    return {
        "tone_match_score": tms, "creative_fit_score": cfs, "score": score,
        "low_confidence": low_conf, "judgment": judgment, "passed": passed,
        "summary": summary, "caution": caution,
    }


def aggregate_brand_safety(reputation_risk: dict, legal_risk: dict) -> dict:
    """ReputationRisk + LegalRisk → BrandSafety. Step 6에서 후보 제거의 유일한 기준.

    점수와 무관하게 즉시 제거: critical 논란 / (민감 업종 + 과장 광고 이력).
    """
    rrs = reputation_risk["reputation_risk_score"]
    lrs = legal_risk["legal_risk_score"]
    score = round(rrs * 0.7 + lrs * 0.3, 4)
    immediate_reason = None
    if reputation_risk["issue_severity"] == "critical":
        immediate_reason = "심각한 논란(critical)"
    elif legal_risk["sensitive_category"] and legal_risk["exaggeration_history"]:
        immediate_reason = "민감 업종 + 과장 광고 이력"
    immediate = immediate_reason is not None

    if immediate or score >= 0.6:
        judgment, passed = "위험", False
    elif score >= 0.3:
        judgment, passed = "주의", True
    else:
        judgment, passed = "안전", True
    warning = "리스크 점수가 주의 수준이에요. 진행 시 모니터링을 권장해요." if judgment == "주의" else None
    operator_review = bool(reputation_risk.get("operator_review_required")) or immediate
    return {
        "reputation_risk_score": rrs, "legal_risk_score": lrs, "score": score,
        "judgment": judgment, "passed": passed,
        "immediate_removal": immediate, "immediate_removal_reason": immediate_reason,
        "warning": warning, "operator_review_required": operator_review,
        "summary": f"평판 리스크 {rrs}, 법규 리스크 {lrs} → 종합 {score} ({judgment}).",
    }


# ============================================================
# Step 5·6 LLM 실패 시 중립 fallback (Phase 5)
# 점수 0.5 → 브랜드 핏 '보통'/세이프티 '주의'로 통과 유지 + low_confidence 표시.
# 즉시 제거가 아니라 '검토 필요'로 남겨 일시적 실패에 좋은 후보를 잃지 않는다.
# ============================================================
def neutral_tone_analysis() -> dict:
    return {
        "caption_style": "분석 실패(중립값)",
        "main_hashtag_categories": [],
        "content_distribution": {"daily_life": 0.0, "review": 0.0, "information": 0.0, "emotional": 0.0},
        "self_positioning": "분석 실패(중립값)",
        "tone_match_score": 0.5,
        "tone_match_reasoning": "LLM 분석 실패로 중립값 적용",
        "low_confidence": True,
    }


def neutral_creative_analysis() -> dict:
    return {
        "ad_expression_style": "혼합형",
        "ad_caption_tone": "혼합형",
        "engagement_method": "혼합",
        "creative_fit_score": 0.5,
        "creative_fit_reasoning": "LLM 분석 실패로 중립값 적용",
        "data_insufficient": True,
        "low_confidence": True,
    }


def neutral_reputation_raw() -> dict:
    """analyze_reputation 실패 시 fallback (노드가 search_conducted_at 등 보강)."""
    return {
        "new_issue_found": False,
        "issue_severity": None,
        "issue_summary": None,
        "reputation_risk_score": 0.5,
        "reasoning": "LLM 분석 실패로 중립값 적용",
    }


def neutral_legal_risk() -> dict:
    return {
        "sensitive_category": False,
        "sensitive_category_reason": None,
        "ad_disclosure_compliant": True,
        "ad_disclosure_note": None,
        "exaggeration_history": False,
        "exaggeration_note": None,
        "legal_risk_score": 0.5,
        "reasoning": "LLM 분석 실패로 중립값 적용",
        "legal_note": None,
    }
