"""Neo4j 기반 Agent Tools"""

import json
from typing import Optional
from langchain_core.tools import tool


# 특정 인플루언서와 같은 카테고리/플랫폼의 유사 인플루언서를 찾아 JSON으로 반환
@tool
def find_similar_influencers(influencer_id: str, limit: int = 5) -> str:
    """특정 인플루언서와 유사한 인플루언서를 찾습니다.

    같은 카테고리, 비슷한 플랫폼에서 활동하는 인플루언서를 추천합니다.
    Knowledge Graph 기반으로 관계를 분석하여 유사도를 계산합니다.

    Args:
        influencer_id: 기준 인플루언서의 UUID
        limit: 반환할 최대 인플루언서 수 (기본: 5)

    Returns:
        유사한 인플루언서 목록 (JSON 형식)
    """
    from uuid import UUID
    from infrastructure.container import Container
    try:
        container = Container.get_instance()
        repo = container.neo4j_repository()
        results = repo.find_similar_influencers(UUID(influencer_id), limit)
        if not results:
            return "유사한 인플루언서를 찾을 수 없습니다."
        return json.dumps(results, ensure_ascii=False, indent=2)
    except Exception as e:
        return f"오류 발생: {str(e)}"


# 인플루언서의 과거 광고 매칭 이력(광고주, 계약금, 평점 등)을 JSON으로 반환
@tool
def get_influencer_ad_history(influencer_id: str) -> str:
    """인플루언서의 과거 광고 매칭 이력을 조회합니다.

    어떤 광고주의 어떤 광고에 매칭되었는지, 성과와 평점 등을 확인할 수 있습니다.

    Args:
        influencer_id: 인플루언서의 UUID

    Returns:
        광고 이력 목록 (JSON 형식)
    """
    from uuid import UUID
    from infrastructure.container import Container
    try:
        container = Container.get_instance()
        repo = container.neo4j_repository()
        results = repo.get_influencer_ad_history(UUID(influencer_id))
        if not results:
            return "광고 이력이 없습니다."
        return json.dumps(results, ensure_ascii=False, indent=2, default=str)
    except Exception as e:
        return f"오류 발생: {str(e)}"


# 광고의 카테고리/플랫폼/예산 조건에 맞는 최적의 인플루언서를 JSON으로 반환
@tool
def find_best_match_for_ad(advertisement_id: str, limit: int = 10) -> str:
    """특정 광고 캠페인에 가장 적합한 인플루언서를 찾습니다.

    광고의 타겟 카테고리, 플랫폼, 팔로워 조건, 예산을 모두 고려하여
    Knowledge Graph 기반으로 최적의 인플루언서를 추천합니다.

    Args:
        advertisement_id: 광고 캠페인의 UUID
        limit: 반환할 최대 인플루언서 수 (기본: 10)

    Returns:
        적합한 인플루언서 목록 (JSON 형식)
    """
    from uuid import UUID
    from infrastructure.container import Container
    try:
        container = Container.get_instance()
        repo = container.neo4j_repository()
        results = repo.find_matching_influencers_for_ad(UUID(advertisement_id), limit)
        if not results:
            return "조건에 맞는 인플루언서를 찾을 수 없습니다."
        return json.dumps(results, ensure_ascii=False, indent=2)
    except Exception as e:
        return f"오류 발생: {str(e)}"


# 광고주가 높은 평점을 준 인플루언서들의 선호 패턴(카테고리, 플랫폼 등)을 분석
@tool
def analyze_advertiser_pattern(advertiser_id: str) -> str:
    """광고주의 인플루언서 선호 패턴을 분석합니다.

    과거 성공적인 매칭 데이터를 기반으로 해당 광고주가 선호하는
    인플루언서 유형(카테고리, 플랫폼, 팔로워 규모 등)을 분석합니다.

    Args:
        advertiser_id: 광고주의 UUID

    Returns:
        선호 패턴 분석 결과 (JSON 형식)
    """
    from uuid import UUID
    from infrastructure.container import Container
    try:
        container = Container.get_instance()
        repo = container.neo4j_repository()
        result = repo.get_advertiser_preference_pattern(UUID(advertiser_id))
        if not result:
            return "분석할 매칭 이력이 부족합니다."
        return json.dumps(result, ensure_ascii=False, indent=2)
    except Exception as e:
        return f"오류 발생: {str(e)}"


# 활동 중인 모든 광고주 목록(이름, 업종, 예산 등)을 JSON으로 반환
@tool
def get_all_advertisers() -> str:
    """등록된 모든 광고주 목록을 조회합니다.

    Returns:
        광고주 목록 (JSON 형식)
    """
    from infrastructure.container import Container
    try:
        container = Container.get_instance()
        db = container.neo4j_database
        results = db.execute_query("""
            MATCH (a:Advertiser)
            WHERE a.is_active = true
            RETURN a.id as id, a.name as name, a.industry as industry,
                   a.company_size as company_size, a.total_budget as total_budget
            ORDER BY a.name
        """)
        if not results:
            return "등록된 광고주가 없습니다."
        return json.dumps(results, ensure_ascii=False, indent=2)
    except Exception as e:
        return f"오류 발생: {str(e)}"


# 현재 진행 중인 광고 캠페인 목록(제목, 예산, 광고주 등)을 JSON으로 반환
@tool
def get_active_advertisements() -> str:
    """현재 진행 중인 광고 캠페인 목록을 조회합니다.

    Returns:
        진행 중인 광고 목록 (JSON 형식)
    """
    from infrastructure.container import Container
    try:
        container = Container.get_instance()
        db = container.neo4j_database
        results = db.execute_query("""
            MATCH (adv:Advertiser)-[:CREATED_AD]->(ad:Advertisement)
            WHERE ad.status = '진행중'
            RETURN ad.id as id, ad.title as title, ad.concept as concept,
                   ad.item as item, ad.budget as budget,
                   adv.name as advertiser_name
            ORDER BY ad.created_at DESC
        """)
        if not results:
            return "진행 중인 광고가 없습니다."
        return json.dumps(results, ensure_ascii=False, indent=2)
    except Exception as e:
        return f"오류 발생: {str(e)}"


# AI Agent가 자유 Cypher 쿼리를 실행하는 만능 도구 (읽기 전용, 쓰기 차단)
@tool
def query_knowledge_graph(cypher_query: str) -> str:
    """Knowledge Graph에 직접 Cypher 쿼리를 실행합니다.

    복잡한 관계 탐색이나 분석이 필요할 때 사용합니다.
    주의: 읽기 전용 쿼리만 사용해야 합니다 (MATCH, RETURN만 사용).

    Args:
        cypher_query: 실행할 Cypher 쿼리

    Returns:
        쿼리 결과 (JSON 형식)

    예시 쿼리:
    - "MATCH (i:Influencer)-[:SPECIALIZES_IN]->(c:Category {name: '뷰티'}) RETURN i.name, i.engagement_rate"
    - "MATCH (a:Advertiser)-[:CREATED_AD]->(ad:Advertisement) RETURN a.name, count(ad)"
    """
    # 안전성 검사 (쓰기 쿼리 방지)
    forbidden = ["CREATE", "DELETE", "SET", "REMOVE", "MERGE", "DROP"]
    query_upper = cypher_query.upper()
    for word in forbidden:
        if word in query_upper:
            return f"오류: 쓰기 쿼리는 허용되지 않습니다. ({word} 감지됨)"

    from infrastructure.container import Container
    try:
        container = Container.get_instance()
        db = container.neo4j_database
        results = db.execute_query(cypher_query)
        if not results:
            return "결과가 없습니다."
        return json.dumps(results, ensure_ascii=False, indent=2, default=str)
    except Exception as e:
        return f"Cypher 쿼리 오류: {str(e)}"


# Tool 목록 export
NEO4J_TOOLS = [
    find_similar_influencers,
    get_influencer_ad_history,
    find_best_match_for_ad,
    analyze_advertiser_pattern,
    get_all_advertisers,
    get_active_advertisements,
    query_knowledge_graph,
]
