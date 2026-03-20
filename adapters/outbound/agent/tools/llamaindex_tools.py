"""LlamaIndex 기반 시맨틱 검색 및 Knowledge Graph Agent Tools"""

import json
from langchain_core.tools import tool


@tool
def semantic_search_influencers(query: str) -> str:
    """광고 컨셉을 자연어로 입력하면 의미적으로 가장 적합한 인플루언서를 검색합니다.

    카테고리명을 정확히 모르거나, 키워드 검색으로 적절한 결과를 찾기 어려울 때 사용하세요.
    예: "친환경 뷰티", "MZ세대 타겟 테크 리뷰", "건강한 라이프스타일" 등
    자연어 설명을 입력하면 의미적으로 가장 가까운 인플루언서를 추천합니다.

    Args:
        query: 광고 컨셉이나 원하는 인플루언서 특성을 자연어로 설명
               (예: "20대 여성 타겟 친환경 화장품 홍보에 적합한 인플루언서")

    Returns:
        유사도 점수와 함께 매칭된 인플루언서 목록 (JSON 형식)
    """
    from infrastructure.container import Container

    try:
        container = Container.get_instance()
        influencer_index = container.influencer_vector_index()
        results = influencer_index.retrieve(query, top_k=10)
        return results
    except Exception as e:
        return f"시맨틱 검색 오류: {str(e)}"


@tool
def query_kg_natural_language(query: str) -> str:
    """Knowledge Graph를 자연어로 탐색합니다. Cypher 쿼리를 작성할 필요 없이 자연어 질문을 입력하세요.

    인플루언서와 광고주, 광고 캠페인 간의 관계를 탐색할 때 사용합니다.
    예: "삼성전자가 과거에 협업했던 인플루언서는?",
        "뷰티 카테고리 인플루언서들의 과거 광고 캠페인 성과는?",
        "인스타그램에서 활동하는 인플루언서 중 패션 광고를 진행한 사람은?"

    Args:
        query: Knowledge Graph에서 탐색하고 싶은 내용을 자연어로 설명
               (예: "패션 카테고리 인플루언서들이 과거에 진행한 광고 캠페인의 성과는?")

    Returns:
        Knowledge Graph 탐색 결과 (자연어 요약)
    """
    from infrastructure.container import Container

    try:
        container = Container.get_instance()
        kg_index = container.kg_query_index()
        result = kg_index.query(query)
        return result
    except Exception as e:
        return f"Knowledge Graph 질의 오류: {str(e)}"


@tool
def analyze_match_history(query: str) -> str:
    """새로운 광고 캠페인과 유사한 과거 성공 사례를 검색하고 분석합니다.

    과거 인플루언서-광고 매칭 이력과 성과 데이터(좋아요, 댓글, 조회수, 평점)를 기반으로
    새 캠페인에 가장 적합한 인플루언서를 과거 실적 근거와 함께 추천합니다.
    예: "테크 가젯 리뷰 캠페인에서 높은 참여율을 보인 인플루언서",
        "뷰티 브랜드 광고에서 좋아요가 많았던 성공 사례",
        "패션 카테고리에서 조회수가 높았던 캠페인"

    Args:
        query: 새 캠페인 설명이나 찾고 싶은 과거 성공 사례를 자연어로 설명
               (예: "20대 여성 타겟 화장품 광고에서 성과가 좋았던 인플루언서")

    Returns:
        유사한 과거 매칭 이력과 성과 데이터 (JSON 형식)
    """
    from infrastructure.container import Container

    try:
        container = Container.get_instance()
        match_index = container.match_history_index()
        results = match_index.retrieve(query, top_k=5)
        return results
    except Exception as e:
        return f"매칭 이력 분석 오류: {str(e)}"


@tool
def search_similar_campaigns(ad_concept: str, ad_item: str) -> str:
    """과거 유사 캠페인의 성공 사례를 검색합니다.

    광고주가 기획 중인 캠페인의 컨셉과 아이템을 입력하면,
    과거에 비슷한 캠페인에서 좋은 성과를 냈던 인플루언서와 실적 데이터를 찾아줍니다.
    어떤 인플루언서가 비슷한 캠페인에서 좋은 성과를 냈는지 확인할 때 사용하세요.
    예: ad_concept="촉촉한 봄 피부 케어", ad_item="리뉴얼 크림"

    Args:
        ad_concept: 광고 캠페인의 컨셉 (예: "MZ세대 타겟 건강한 라이프스타일")
        ad_item: 광고할 제품/아이템 (예: "프로틴 쉐이크")

    Returns:
        유사한 과거 캠페인 성공 사례와 성과 데이터 (JSON 형식)
    """
    from infrastructure.container import Container

    try:
        container = Container.get_instance()
        match_index = container.match_history_index()
        results = match_index.retrieve(f"{ad_concept} - {ad_item}", top_k=5)
        return results
    except Exception as e:
        return f"유사 캠페인 검색 오류: {str(e)}"


@tool
def search_collected_ad_data(query: str) -> str:
    """수집한 과거 인플루언서 광고 캠페인 데이터를 검색합니다.

    실제 인스타그램/유튜브에서 수집한 광고 캠페인 원본 데이터를 기반으로 검색합니다.
    인플루언서, 광고주, 제품, 성과(좋아요/댓글/조회수), 콘텐츠 형식 등
    실제 집행된 광고 데이터를 자연어로 검색할 때 사용하세요.
    예: "뷰티 화장품 광고에 참여한 인플루언서",
        "피트니스 관련 단백질 제품 캠페인 사례",
        "팔로워 10만 이상 인플루언서의 광고 성과"

    Args:
        query: 찾고 싶은 광고 캠페인 데이터를 자연어로 설명
               (예: "패션 브랜드와 협업한 인플루언서 광고 성과")

    Returns:
        유사도 점수와 함께 매칭된 광고 캠페인 데이터 (JSON 형식)
    """
    from infrastructure.container import Container

    try:
        container = Container.get_instance()
        collected_ad_index = container.collected_ad_index()
        results = collected_ad_index.retrieve(query, top_k=5)
        return results
    except Exception as e:
        return f"과거 광고 데이터 검색 오류: {str(e)}"


LLAMAINDEX_TOOLS = [
    semantic_search_influencers,
    query_kg_natural_language,
    analyze_match_history,
    search_similar_campaigns,
    search_collected_ad_data,
]
