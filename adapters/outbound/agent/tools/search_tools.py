import json
from typing import Optional

from langchain_core.tools import tool

from application.ports.outbound.influencer_repository_port import InfluencerRepositoryPort


# DB 저장 카테고리는 영어(소문자). 한글 입력 시 자동 변환.
_KO_TO_EN: dict[str, str] = {
    "뷰티": "beauty",
    "패션": "fashion",
    "테크": "tech",
    "테크/가전": "tech",
    "가전": "tech",
    "푸드": "food",
    "음식": "food",
    "여행": "travel",
    "피트니스": "fitness",
    "운동": "fitness",
    "게임": "gaming",
    "음악": "music",
    "교육": "education",
    "라이프스타일": "lifestyle",
    "육아": "lifestyle",
}


def _normalize_category(cat: str) -> str:
    """한글 카테고리명을 DB 저장 영어명으로 변환"""
    stripped = cat.strip()
    return _KO_TO_EN.get(stripped, stripped.lower())


def create_search_by_category_tool(repo: InfluencerRepositoryPort):
    @tool
    def search_influencers_by_category(categories: str) -> str:
        """카테고리로 인플루언서를 검색합니다. 여러 카테고리를 쉼표로 구분하여 입력할 수 있습니다.

        Args:
            categories: 쉼표로 구분된 카테고리 목록
                        영어(beauty, fashion, tech, food, travel, fitness, gaming, music, education, lifestyle)
                        또는 한글(뷰티, 패션, 테크, 푸드, 여행, 피트니스, 게임, 음악, 교육, 라이프스타일) 모두 가능
        """
        category_list = [_normalize_category(c) for c in categories.split(",") if c.strip()]
        if not category_list:
            return "카테고리를 입력해주세요."

        influencers = repo.find_by_categories(category_list)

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
            })

        return json.dumps(results, ensure_ascii=False, indent=2)

    return search_influencers_by_category


def create_search_by_platform_tool(repo: InfluencerRepositoryPort):
    @tool
    def search_influencers_by_platform(platform: str) -> str:
        """특정 플랫폼에서 활동하는 인플루언서를 검색합니다.

        Args:
            platform: 플랫폼 이름 (instagram, youtube, tiktok, blog)
        """
        influencers = repo.find_by_platform(platform.lower().strip())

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
            })

        return json.dumps(results, ensure_ascii=False, indent=2)

    return search_influencers_by_platform


def create_search_by_followers_tool(repo: InfluencerRepositoryPort):
    @tool
    def search_influencers_by_followers(min_followers: int, max_followers: Optional[int] = None) -> str:
        """팔로워 수 범위로 인플루언서를 검색합니다.

        Args:
            min_followers: 최소 팔로워 수
            max_followers: 최대 팔로워 수 (입력하지 않으면 상한 없음)
        """
        influencers = repo.find_by_follower_range(min_followers, max_followers)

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
            })

        return json.dumps(results, ensure_ascii=False, indent=2)

    return search_influencers_by_followers
