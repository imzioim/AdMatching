"""인플루언서 광고 이력 조회 에이전트 툴

에이전트가 매칭 근거를 제시할 때 사용하는 툴.
예: "김소영은 뷰티 카테고리 광고를 5건 진행한 이력이 있습니다."

주의: AgentService에서 ad_post_repo를 전달하지 않으므로 현재 비활성화 상태.
활성화하려면 AgentService와 AgentFactory에 ad_post_repo를 주입해야 한다.
"""

import json
from uuid import UUID

from langchain_core.tools import tool

from adapters.outbound.persistence.neo4j.ad_post_repository import AdPostRepository


def create_ad_history_tools(ad_post_repo: AdPostRepository) -> list:
    """AdPostRepository를 주입받아 광고 이력 관련 툴 2개를 반환"""

    @tool
    def get_ad_history(influencer_id: str, limit: int = 10) -> str:
        """인플루언서의 실제 광고 게시글 이력을 조회합니다.

        매칭 근거로 활용: 해당 인플루언서가 실제로 어떤 광고를 진행했는지
        구체적인 게시글 목록을 확인할 때 사용하세요.

        Args:
            influencer_id: 인플루언서 UUID
            limit:         조회할 최대 게시글 수 (기본 10)
        """
        try:
            uid = UUID(influencer_id)
        except (ValueError, TypeError):
            return f"잘못된 인플루언서 ID 형식입니다: {influencer_id}"

        posts = ad_post_repo.find_by_influencer(uid, limit=limit)

        if not posts:
            return json.dumps({
                "influencer_id": influencer_id,
                "ad_count": 0,
                "message": "수집된 광고 이력이 없습니다.",
                "posts": [],
            }, ensure_ascii=False)

        return json.dumps({
            "influencer_id": influencer_id,
            "ad_count": len(posts),
            "posts": [
                {
                    "posted_at": p.posted_at.strftime("%Y-%m-%d"),
                    "brand": p.brand or "미확인",
                    "ad_category": p.ad_category or "미확인",
                    "caption_preview": p.caption_preview,
                    "post_url": p.post_url,
                    "confidence": p.confidence,
                    "ai_reason": p.ai_reason,
                }
                for p in posts
            ],
        }, ensure_ascii=False, indent=2)

    @tool
    def get_ad_brand_summary(influencer_id: str) -> str:
        """인플루언서가 광고한 브랜드 목록과 광고 횟수를 요약합니다.

        매칭 근거로 활용: 이 인플루언서가 어떤 브랜드와 협업한 경험이 있는지,
        특정 카테고리 광고 경험이 있는지 확인할 때 사용하세요.

        Args:
            influencer_id: 인플루언서 UUID
        """
        try:
            uid = UUID(influencer_id)
        except (ValueError, TypeError):
            return f"잘못된 인플루언서 ID 형식입니다: {influencer_id}"

        total_count = ad_post_repo.count_by_influencer(uid)
        brand_summary = ad_post_repo.get_brand_summary(uid)

        if total_count == 0:
            return json.dumps({
                "influencer_id": influencer_id,
                "total_ad_count": 0,
                "message": "수집된 광고 이력이 없습니다.",
                "brands": [],
            }, ensure_ascii=False)

        return json.dumps({
            "influencer_id": influencer_id,
            "total_ad_count": total_count,
            "brands": [
                {"brand": row["brand"], "count": row["count"]}
                for row in brand_summary
            ],
        }, ensure_ascii=False, indent=2)

    return [get_ad_history, get_ad_brand_summary]
