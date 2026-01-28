import json
from uuid import UUID

from langchain_core.tools import tool

from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort


def create_get_influencer_details_tool(repo: InfluencerRepositoryPort):
    @tool
    def get_influencer_details(influencer_id: str) -> str:
        """인플루언서의 상세 프로필 정보를 조회합니다.

        Args:
            influencer_id: 인플루언서 UUID (검색 결과에서 얻은 id 값)
        """
        try:
            influencer = repo.find_by_id(UUID(influencer_id))
        except (ValueError, TypeError):
            return f"잘못된 인플루언서 ID 형식입니다: {influencer_id}"

        if not influencer:
            return f"인플루언서를 찾을 수 없습니다: {influencer_id}"

        primary_platform, primary_followers = influencer.primary_platform

        detail = {
            "id": str(influencer.id),
            "name": influencer.name,
            "description": influencer.description or "소개 없음",
            "categories": influencer.category_names,
            "platforms": {p.value: f for p, f in influencer.platforms.items()},
            "total_followers": influencer.total_followers,
            "engagement_rate": influencer.engagement_rate,
            "engagement_rate_pct": f"{influencer.engagement_rate * 100:.1f}%" if influencer.engagement_rate else "N/A",
            "base_price": int(influencer.base_price.amount),
            "base_price_formatted": f"{int(influencer.base_price.amount):,}원",
            "primary_platform": primary_platform.value,
            "primary_platform_followers": primary_followers,
        }

        return json.dumps(detail, ensure_ascii=False, indent=2)

    return get_influencer_details
