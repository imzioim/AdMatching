"""Neo4j Knowledge Graph를 LlamaIndex KG 인덱스로 연결하고 테스트하는 스크립트

기존 Cypher 직접 질의 vs LlamaIndex 자연어 질의를 비교합니다.

사용법:
    uv run python scripts/build_kg_index.py
"""

import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from infrastructure.container import Container
from neo4j import GraphDatabase


def cypher_query(uri: str, username: str, password: str, query: str):
    """기존 방식: Cypher 쿼리 직접 실행 (매 호출마다 새 연결 사용)"""
    driver = GraphDatabase.driver(uri, auth=(username, password))
    try:
        records, _, _ = driver.execute_query(query)
        return [dict(r) for r in records]
    finally:
        driver.close()


def main():
    container = Container.get_instance()
    settings = container.settings

    # 1. KG 인덱스 생성 (Entity 노드가 있으면 기존 트리플 재사용)
    kg_index = container.kg_query_index()

    entity_result = cypher_query(
        settings.neo4j_uri, settings.neo4j_username, settings.neo4j_password,
        "MATCH (n:Entity) RETURN count(n) as cnt"
    )
    entity_count = entity_result[0]["cnt"] if entity_result else 0

    if entity_count > 0:
        print(f"기존 Entity 노드 {entity_count}개 발견 → 기존 인덱스 로드 (재빌드 생략)")
        kg_index.load_existing()
    else:
        print("Knowledge Graph 인덱스 생성 중... (Neo4j 연결)")
        kg_index.build_index()
    print("KG 인덱스 준비 완료!\n")

    # 2. 전/후 비교 테스트
    print("=" * 70)
    print("  기존 Cypher 직접 질의 vs LlamaIndex 자연어 질의 비교")
    print("=" * 70)

    comparisons = [
        {
            "question": "뷰티 카테고리 인플루언서는 누가 있나?",
            "cypher": """
                MATCH (i:Influencer)-[:SPECIALIZES_IN]->(c:Category)
                WHERE toLower(c.name) IN ['뷰티', 'beauty']
                RETURN i.name as name, i.instagram_handle as handle,
                       i.follower_count as follower_count
            """,
            "natural": "뷰티 카테고리 인플루언서는 누가 있나?",
        },
        {
            "question": "패션 인플루언서가 참여한 광고의 성과는?",
            "cypher": """
                MATCH (i:Influencer)-[:SPECIALIZES_IN]->(c:Category)
                WHERE toLower(c.name) IN ['패션', 'fashion']
                MATCH (i)-[:PROMOTED]->(ad:Advertisement)
                RETURN i.name as influencer, ad.product as product,
                       ad.likes as likes, ad.comments as comments,
                       ad.views as views
            """,
            "natural": "패션 카테고리 인플루언서들이 참여한 광고의 성과는?",
        },
        {
            "question": "가장 많은 광고에 참여한 인플루언서는?",
            "cypher": """
                MATCH (i:Influencer)-[:PROMOTED]->(ad:Advertisement)
                RETURN i.name as name, count(ad) as ad_count
                ORDER BY ad_count DESC LIMIT 3
            """,
            "natural": "가장 많은 광고 캠페인에 참여한 인플루언서는?",
        },
        {
            "question": "삼성전자가 진행한 광고는?",
            "cypher": """
                MATCH (adv:Advertiser {name: '삼성전자'})-[:CREATED_AD]->(ad:Advertisement)
                OPTIONAL MATCH (i:Influencer)-[:PROMOTED]->(ad)
                RETURN ad.product as product, ad.concept_keywords as concept,
                       ad.likes as likes, i.name as influencer
            """,
            "natural": "삼성전자가 진행한 광고 캠페인은 어떤 것들이 있나?",
        },
    ]

    for i, comp in enumerate(comparisons, 1):
        print(f"\n{'─' * 70}")
        print(f"  비교 {i}: {comp['question']}")
        print(f"{'─' * 70}")

        # 기존 방식: Cypher 직접 질의
        print("\n[기존] Cypher 직접 질의:")
        print(f"  쿼리: {comp['cypher'].strip()}")
        try:
            cypher_result = cypher_query(
                settings.neo4j_uri, settings.neo4j_username, settings.neo4j_password,
                comp["cypher"]
            )
            print(f"  결과: {json.dumps(cypher_result, ensure_ascii=False, indent=4)}")
        except Exception as e:
            print(f"  오류: {e}")

        # LlamaIndex: 자연어 질의
        print(f"\n[LlamaIndex] 자연어 질의:")
        print(f"  질문: \"{comp['natural']}\"")
        try:
            llama_result = kg_index.query(comp["natural"])
            print(f"  답변: {llama_result}")
        except Exception as e:
            import traceback
            print(f"  오류: {e}")
            traceback.print_exc()

    print(f"\n{'=' * 70}")
    print("  비교 완료")
    print(f"{'=' * 70}")


if __name__ == "__main__":
    main()
