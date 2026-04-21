import json
from typing import Optional

from langchain_core.tools import tool

from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort


def _normalize_category(cat: str) -> str:
    """카테고리 문자열을 소문자로 정규화합니다."""
    return cat.strip().lower()


def create_search_by_category_tool(repo: InfluencerRepositoryPort):
    @tool
    def search_influencers_by_category(categories: str, max_budget: Optional[int] = None) -> str:
        """카테고리로 인플루언서를 검색합니다. 여러 카테고리를 쉼표로 구분하여 입력할 수 있습니다.

        Args:
            categories: 쉼표로 구분된 카테고리 목록 (예: "뷰티,패션" 또는 "테크")
            max_budget: 인플루언서당 최대 예산 (원 단위, 미입력 시 예산 필터 없음)
        """
        category_list = [c.strip() for c in categories.split(",") if c.strip()]
        if not category_list:
            return "카테고리를 입력해주세요."

        influencers = repo.find_by_categories(category_list)

        if max_budget:
            influencers = [i for i in influencers if i.base_price.amount <= max_budget]

        if not influencers:
            return f"카테고리 '{categories}'에 해당하는 인플루언서가 없습니다."

        results = []
        for inf in influencers:
            results.append({
                "id": str(inf.id),
                "name": inf.name,
                "categories": inf.category_names,
                "total_followers": inf.total_followers,
                "engagement_rate": inf.engagement_rate,
                "platforms": inf.platform_dict,
                "base_price": int(inf.base_price.amount),
            })

        return json.dumps(results, ensure_ascii=False, indent=2)

    return search_influencers_by_category


def create_search_by_platform_tool(repo: InfluencerRepositoryPort):
    @tool
    def search_influencers_by_platform(platform: str, max_budget: Optional[int] = None) -> str:
        """특정 플랫폼에서 활동하는 인플루언서를 검색합니다.

        Args:
            platform: 플랫폼 이름 (instagram, youtube, tiktok, blog)
            max_budget: 인플루언서당 최대 예산 (원 단위, 미입력 시 예산 필터 없음)
        """
        influencers = repo.find_by_platform(platform.lower().strip())

        if max_budget:
            influencers = [i for i in influencers if i.base_price.amount <= max_budget]

        if not influencers:
            return f"플랫폼 '{platform}'에 활동하는 인플루언서가 없습니다."

        results = []
        for inf in influencers:
            results.append({
                "id": str(inf.id),
                "name": inf.name,
                "categories": inf.category_names,
                "total_followers": inf.total_followers,
                "engagement_rate": inf.engagement_rate,
                "platforms": inf.platform_dict,
                "base_price": int(inf.base_price.amount),
            })

        return json.dumps(results, ensure_ascii=False, indent=2)

    return search_influencers_by_platform


def create_search_by_followers_tool(repo: InfluencerRepositoryPort):
    @tool
    def search_influencers_by_followers(min_followers: int, max_followers: Optional[int] = None, max_budget: Optional[int] = None) -> str:
        """팔로워 수 범위로 인플루언서를 검색합니다.

        Args:
            min_followers: 최소 팔로워 수
            max_followers: 최대 팔로워 수 (입력하지 않으면 상한 없음)
            max_budget: 인플루언서당 최대 예산 (원 단위, 미입력 시 예산 필터 없음)
        """
        influencers = repo.find_by_follower_range(min_followers, max_followers)

        if max_budget:
            influencers = [i for i in influencers if i.base_price.amount <= max_budget]

        if not influencers:
            range_text = f"{min_followers:,}~{max_followers:,}" if max_followers else f"{min_followers:,}+"
            return f"팔로워 {range_text} 범위의 인플루언서가 없습니다."

        results = []
        for inf in influencers:
            results.append({
                "id": str(inf.id),
                "name": inf.name,
                "categories": inf.category_names,
                "total_followers": inf.total_followers,
                "engagement_rate": inf.engagement_rate,
                "platforms": inf.platform_dict,
                "base_price": int(inf.base_price.amount),
            })

        return json.dumps(results, ensure_ascii=False, indent=2)

    return search_influencers_by_followers
