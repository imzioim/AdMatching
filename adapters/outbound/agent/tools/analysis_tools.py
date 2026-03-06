import json
from uuid import UUID

from langchain_core.tools import tool

from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort


def calculate_match_score_raw(
    influencer,
    categories: list[str],
    platforms: list[str],
) -> dict:
    """인플루언서의 매칭 점수를 계산하여 등급과 차원별 평가를 반환합니다.

    Args:
        influencer: Influencer 도메인 객체
        categories: 타겟 카테고리 목록 (소문자, 예: ["beauty", "lifestyle"])
        platforms: 선호 플랫폼 목록 (소문자, 예: ["instagram"])

    Returns:
        {
            "overall_grade": "A",          # S > A > B > C > D
            "evaluation": {
                "category_fit":   {"grade": "상"},  # 상/중/하
                "follower_power": {"grade": "중"},
                "engagement":     {"grade": "상"},
                "platform_fit":   {"grade": "중"},
            },
            "raw_data": {
                "total_followers": 150000,
                "engagement_rate": 0.045,
            },
        }
    """
    # 1. Category score (40%)
    inf_cats = {c.lower() for c in influencer.category_names}
    target_cats = set(categories)
    overlap = inf_cats & target_cats
    category_score = (len(overlap) / len(target_cats) * 100) if target_cats else 50.0

    # 2. Follower score (25%)
    followers = influencer.total_followers
    if 50_000 <= followers <= 500_000:
        follower_score = 90.0
    elif 10_000 <= followers < 50_000:
        follower_score = 75.0
    elif 500_000 < followers <= 1_000_000:
        follower_score = 85.0
    elif followers > 1_000_000:
        follower_score = 75.0
    else:
        follower_score = 60.0

    # 3. Engagement score (20%)
    if influencer.engagement_rate:
        engagement_score = min(100.0, influencer.engagement_rate * 2000)
    else:
        engagement_score = 50.0

    # 4. Platform score (15%)
    if platforms:
        inf_platforms = {p.lower() for p in influencer.platform_dict.keys()}
        platform_score = len(inf_platforms & set(platforms)) / len(platforms) * 100
    else:
        platform_score = 70.0

    total = (
        category_score  * 0.40
        + follower_score   * 0.25
        + engagement_score * 0.20
        + platform_score   * 0.15
    )

    def _dim_grade(score: float) -> str:
        if score >= 70:
            return "상"
        if score >= 40:
            return "중"
        return "하"

    def _overall_grade(t: float) -> str:
        if t >= 85:
            return "S"
        if t >= 70:
            return "A"
        if t >= 55:
            return "B"
        if t >= 40:
            return "C"
        return "D"

    return {
        "overall_grade": _overall_grade(total),
        "evaluation": {
            "category_fit":   {"grade": _dim_grade(category_score)},
            "follower_power": {"grade": _dim_grade(follower_score)},
            "engagement":     {"grade": _dim_grade(engagement_score)},
            "platform_fit":   {"grade": _dim_grade(platform_score)},
        },
        "raw_data": {
            "total_followers": followers,
            "engagement_rate": influencer.engagement_rate,
        },
    }


def create_calculate_match_score_tool(repo: InfluencerRepositoryPort):
    @tool
    def calculate_match_score(
        influencer_id: str,
        ad_concept: str,
        ad_item: str,
        target_categories: str,
        preferred_platforms: str = "",
        budget_range: str = "",
    ) -> str:
        """인플루언서의 광고 매칭 점수를 5가지 차원으로 계산합니다.

        Args:
            influencer_id: 인플루언서 UUID
            ad_concept: 광고 컨셉 설명
            ad_item: 광고 아이템/제품명
            target_categories: 타겟 카테고리 (쉼표 구분, 예: "뷰티,패션")
            preferred_platforms: 선호 플랫폼 (쉼표 구분, 예: "instagram,youtube")
            budget_range: 인플루언서당 예산 (원 단위, 예: "500000")
        """
        try:
            influencer = repo.find_by_id(UUID(influencer_id))
        except (ValueError, TypeError):
            return f"잘못된 인플루언서 ID: {influencer_id}"

        if not influencer:
            return f"인플루언서를 찾을 수 없습니다: {influencer_id}"

        categories = [c.strip().lower() for c in target_categories.split(",") if c.strip()]
        platforms = [p.strip().lower() for p in preferred_platforms.split(",") if p.strip()]

        # 1. Category score (30%)
        inf_categories = set(c.lower() for c in influencer.category_names)
        target_cats = set(categories)
        overlap = inf_categories.intersection(target_cats)
        category_score = (len(overlap) / len(target_cats) * 100) if target_cats else 50

        # 2. Platform score (15%)
        if platforms:
            inf_platforms = set(p.lower() for p in influencer.platform_dict.keys())
            platform_overlap = inf_platforms.intersection(set(platforms))
            platform_score = (len(platform_overlap) / len(platforms) * 100)
        else:
            platform_score = 70

        # 3. Engagement score (15%)
        if influencer.engagement_rate:
            engagement_score = min(100, influencer.engagement_rate * 2000)
        else:
            engagement_score = 50

        # 4. Follower score (20%)
        followers = influencer.total_followers
        if 50000 <= followers <= 500000:
            follower_score = 90
        elif 10000 <= followers < 50000:
            follower_score = 75
        elif 500000 < followers <= 1000000:
            follower_score = 85
        elif followers > 1000000:
            follower_score = 75
        else:
            follower_score = 60

        # 5. Budget score (20%)
        if budget_range:
            try:
                budget = float(budget_range)
                price = float(influencer.base_price.amount)
                if price <= budget:
                    usage = price / budget
                    budget_score = 100 if usage >= 0.7 else 70 + (usage / 0.7) * 30
                else:
                    over = (price - budget) / budget
                    budget_score = max(0, 100 - over * 100)
            except ValueError:
                budget_score = 70
        else:
            budget_score = 70

        # Weighted total
        total = (
            category_score * 0.30
            + budget_score * 0.20
            + follower_score * 0.20
            + engagement_score * 0.15
            + platform_score * 0.15
        )

        result = {
            "influencer_name": influencer.name,
            "influencer_id": str(influencer.id),
            "scores": {
                "category_score": round(category_score, 1),
                "budget_score": round(budget_score, 1),
                "follower_score": round(follower_score, 1),
                "engagement_score": round(engagement_score, 1),
                "platform_score": round(platform_score, 1),
                "total_score": round(total, 1),
            },
            "details": {
                "matched_categories": list(overlap),
                "total_followers": followers,
                "engagement_rate": influencer.engagement_rate,
                "base_price": int(influencer.base_price.amount),
                "platforms": influencer.platform_dict,
            },
        }

        return json.dumps(result, ensure_ascii=False, indent=2)

    return calculate_match_score
