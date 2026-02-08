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


def cypher_query(neo4j_db, query: str):
    """기존 방식: Cypher 쿼리 직접 실행"""
    results = neo4j_db.execute_query(query)
    return results if results else []


def main():
    container = Container.get_instance()

    # 1. KG 인덱스 생성
    print("Knowledge Graph 인덱스 생성 중... (Neo4j 연결)")
    kg_index = container.kg_query_index()
    kg_index.build_index()
    print("KG 인덱스 생성 완료!\n")

    # Neo4j DB 직접 접근 (기존 방식용)
    neo4j_db = container.neo4j_database

    # 2. 전/후 비교 테스트
    print("=" * 70)
    print("  기존 Cypher 직접 질의 vs LlamaIndex 자연어 질의 비교")
    print("=" * 70)

    comparisons = [
        {
            "question": "뷰티 카테고리 인플루언서는 누가 있나?",
            "cypher": """
                MATCH (i:Influencer)-[:SPECIALIZES_IN]->(c:Category {name: 'Beauty'})
                RETURN i.name as name, i.instagram_handle as handle,
                       i.follower_count as follower_count
            """,
            "natural": "뷰티 카테고리 인플루언서는 누가 있나?",
        },
        {
            "question": "패션 인플루언서가 참여한 광고의 성과는?",
            "cypher": """
                MATCH (i:Influencer)-[:SPECIALIZES_IN]->(c:Category {name: 'Fashion'})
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
            cypher_result = cypher_query(neo4j_db, comp["cypher"])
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
            print(f"  오류: {e}")

    print(f"\n{'=' * 70}")
    print("  비교 완료")
    print(f"{'=' * 70}")


if __name__ == "__main__":
    main()
