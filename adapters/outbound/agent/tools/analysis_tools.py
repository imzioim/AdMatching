import json

from langchain_core.tools import tool

from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort


# 팔로워 구간별 업계 평균 참여율 벤치마크
_ENGAGEMENT_BENCHMARKS = {
    "nano":  (0,        10_000,   0.06),   # 나노: 6%
    "micro": (10_000,   100_000,  0.04),   # 마이크로: 4%
    "macro": (100_000,  1_000_000, 0.02),  # 매크로: 2%
    "mega":  (1_000_000, None,    0.01),   # 메가: 1%
}


def _engagement_benchmark(followers: int) -> float:
    for _, (lo, hi, bench) in _ENGAGEMENT_BENCHMARKS.items():
        if followers >= lo and (hi is None or followers < hi):
            return bench
    return 0.02


def calculate_match_score_raw(influencer, target_categories: list[str], preferred_platforms: list[str]) -> dict:
    """인플루언서 매칭 점수를 계산합니다. (LLM 호출 없는 순수 Python 계산)

    Args:
        influencer: Influencer 도메인 엔티티
        target_categories: 타겟 카테고리 리스트 (예: ["beauty", "fitness"])
        preferred_platforms: 선호 플랫폼 리스트 (예: ["instagram", "youtube"])

    Returns:
        overall_grade, evaluation, raw_data 를 포함하는 dict
    """
    # ── [1] 카테고리 적합도 ──────────────────────────────────────────────
    inf_cats    = set(c.lower() for c in influencer.category_names)
    target_cats = set(target_categories)
    overlap     = inf_cats & target_cats

    if not target_cats:
        cat_grade  = "중"
        cat_reason = "카테고리 미지정"
    else:
        jaccard = len(overlap) / len(inf_cats | target_cats)
        if jaccard >= 0.5 or overlap == target_cats:
            cat_grade  = "상"
            cat_reason = f"카테고리 완전 일치: {list(overlap)}"
        elif overlap:
            cat_grade  = "중"
            cat_reason = f"부분 일치: {list(overlap)} / 요청: {list(target_cats)}"
        else:
            cat_grade  = "하"
            cat_reason = f"카테고리 불일치 (보유: {list(inf_cats)} / 요청: {list(target_cats)})"

    # ── [2] 팔로워 영향력 ────────────────────────────────────────────────
    followers = influencer.total_followers
    if 100_000 <= followers <= 500_000:
        flw_grade  = "상"
        flw_reason = f"{followers:,}명 — 마이크로/매크로 최적 구간"
    elif (50_000 <= followers < 100_000) or (500_000 < followers <= 1_000_000):
        flw_grade  = "중"
        flw_reason = f"{followers:,}명 — 준최적 구간"
    elif 10_000 <= followers < 50_000:
        flw_grade  = "중"
        flw_reason = f"{followers:,}명 — 나노 인플루언서 (틈새 타겟 적합)"
    elif followers > 1_000_000:
        flw_grade  = "중"
        flw_reason = f"{followers:,}명 — 메가 인플루언서 (높은 노출, 단가 비쌈)"
    else:
        flw_grade  = "하"
        flw_reason = f"{followers:,}명 — 팔로워 부족"

    # ── [3] 참여율 (참여율 품질 × 절대 참여량 복합 평가) ─────────────────
    engagement_rate     = influencer.engagement_rate or 0.0
    benchmark           = _engagement_benchmark(followers)
    absolute_engagement = followers * engagement_rate

    if engagement_rate == 0:
        eng_grade  = "하"
        eng_reason = "참여율 데이터 없음"
    else:
        ratio = engagement_rate / benchmark
        if ratio >= 1.3:
            rate_grade = "상"
            rate_label = f"참여율 {engagement_rate*100:.2f}% (벤치마크 {ratio:.1f}배)"
        elif ratio >= 0.7:
            rate_grade = "중"
            rate_label = f"참여율 {engagement_rate*100:.2f}% (벤치마크 수준)"
        else:
            rate_grade = "하"
            rate_label = f"참여율 {engagement_rate*100:.2f}% (벤치마크 미달)"

        if absolute_engagement >= 10_000:
            scale_grade = "상"
            scale_label = f"절대 참여 {int(absolute_engagement):,}명 (대규모 도달)"
        elif absolute_engagement >= 1_000:
            scale_grade = "중"
            scale_label = f"절대 참여 {int(absolute_engagement):,}명 (중규모 도달)"
        else:
            scale_grade = "하"
            scale_label = f"절대 참여 {int(absolute_engagement):,}명 (소규모 도달)"

        _G = {"상": 3, "중": 2, "하": 1}
        eng_score = _G[rate_grade] * 0.4 + _G[scale_grade] * 0.6
        if eng_score >= 2.5:
            eng_grade = "상"
        elif eng_score >= 1.5:
            eng_grade = "중"
        else:
            eng_grade = "하"

        eng_reason = f"{rate_label} / {scale_label}"

    # ── [4] 플랫폼 적합도 ────────────────────────────────────────────────
    if not preferred_platforms:
        plt_grade  = "중"
        plt_reason = "플랫폼 미지정"
    else:
        inf_plts    = set(p.lower() for p in influencer.platform_dict.keys())
        plt_overlap = inf_plts & set(preferred_platforms)
        if plt_overlap == set(preferred_platforms):
            plt_grade  = "상"
            plt_reason = f"플랫폼 완전 일치: {list(plt_overlap)}"
        elif plt_overlap:
            plt_grade  = "중"
            plt_reason = f"부분 일치: {list(plt_overlap)}"
        else:
            plt_grade  = "하"
            plt_reason = f"플랫폼 불일치 (보유: {list(inf_plts)} / 요청: {preferred_platforms})"

    # ── 종합 등급 ────────────────────────────────────────────────────────
    _G     = {"상": 3, "중": 2, "하": 1}
    grades = [cat_grade, flw_grade, eng_grade, plt_grade]
    total  = sum(_G[g] for g in grades)

    if total >= 11:
        overall = "S"
    elif total >= 9:
        overall = "A"
    elif total >= 7:
        overall = "B"
    elif total >= 5:
        overall = "C"
    else:
        overall = "D"

    return {
        "influencer_name": influencer.name,
        "overall_grade": overall,
        "evaluation": {
            "category_fit":   {"grade": cat_grade,  "reason": cat_reason},
            "follower_power": {"grade": flw_grade,  "reason": flw_reason},
            "engagement":     {"grade": eng_grade,  "reason": eng_reason},
            "platform_fit":   {"grade": plt_grade,  "reason": plt_reason},
        },
        "raw_data": {
            "categories":          influencer.category_names,
            "total_followers":     followers,
            "engagement_rate":     f"{engagement_rate*100:.2f}%",
            "absolute_engagement": int(followers * engagement_rate),
            "platforms":           influencer.platform_dict,
        },
    }


def create_calculate_match_score_tool(repo: InfluencerRepositoryPort):
    @tool
    def calculate_match_score(
        influencer_name: str,
        ad_concept: str,
        ad_item: str,
        target_categories: str,
        preferred_platforms: str = "",
    ) -> str:
        """인플루언서의 광고 적합성을 4개 차원에서 상/중/하로 평가하고 종합 등급을 반환합니다.

        Args:
            influencer_name: 인플루언서 이름 (search 도구 결과의 name 값)
            ad_concept: 광고 컨셉 설명
            ad_item: 광고 아이템/제품명
            target_categories: 타겟 카테고리 (쉼표 구분, 예: "beauty,fitness")
            preferred_platforms: 선호 플랫폼 (쉼표 구분, 예: "instagram,youtube")
        """
        # 인플루언서 조회 (이름 부분 일치)
        influencer = None
        name_lower = influencer_name.strip().lower()
        for inf in repo.find_all():
            if inf.name.lower() == name_lower or name_lower in inf.name.lower():
                influencer = inf
                break

        if not influencer:
            return f"인플루언서를 찾을 수 없습니다: {influencer_name}"

        categories = [c.strip().lower() for c in target_categories.split(",") if c.strip()]
        platforms  = [p.strip().lower() for p in preferred_platforms.split(",") if p.strip()]

        result = calculate_match_score_raw(influencer, categories, platforms)
        return json.dumps(result, ensure_ascii=False, indent=2)

    return calculate_match_score
