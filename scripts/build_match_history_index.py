"""과거 매칭 이력 벡터 인덱스를 빌드하고, 기존 방식과 비교 테스트하는 스크립트

기존: Neo4j Cypher로 특정 조건의 매칭 이력을 직접 조회
RAG: 자연어로 유사한 과거 성공 사례를 시맨틱 검색

사용법:
    uv run python scripts/build_match_history_index.py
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

    # 1. 기존 인덱스 초기화 후 재빌드 (데이터 중복 방지)
    print("매칭 이력 벡터 인덱스 생성 중... (Neo4j 연결)")
    match_index = container.match_history_index()
    match_index.reset()
    match_index.build_index()

    # 2. 전/후 비교 테스트
    print("\n" + "=" * 70)
    print("  기존 Cypher 직접 질의 vs RAG 매칭 분석 비교")
    print("=" * 70)

    comparisons = [
        {
            "question": "뷰티 관련 광고에서 성과가 좋았던 사례는?",
            "cypher": """
                MATCH (i:Influencer)-[:PROMOTED]->(ad:Advertisement)
                MATCH (i)-[:SPECIALIZES_IN]->(c:Category)
                WHERE toLower(c.name) IN ['beauty', '뷰티']
                RETURN i.name as influencer, ad.product as product,
                       ad.likes as likes, ad.comments as comments,
                       ad.views as views
                ORDER BY ad.likes DESC LIMIT 5
            """,
            "natural": "뷰티 관련 광고에서 좋아요가 많았던 성공 사례",
        },
        {
            "question": "테크/가전 리뷰 캠페인에 적합한 인플루언서 실적은?",
            "cypher": """
                MATCH (i:Influencer)-[:PROMOTED]->(ad:Advertisement)
                MATCH (i)-[:SPECIALIZES_IN]->(c:Category)
                WHERE toLower(c.name) IN ['tech', '테크']
                RETURN i.name as influencer, ad.product as product,
                       ad.concept_keywords as concept,
                       ad.likes as likes, ad.views as views
                ORDER BY ad.views DESC LIMIT 5
            """,
            "natural": "테크 가젯 리뷰 캠페인에서 높은 조회수를 기록한 인플루언서",
        },
        {
            "question": "패션 브랜드와 협업한 인플루언서 실적은?",
            "cypher": """
                MATCH (i:Influencer)-[:PROMOTED]->(ad:Advertisement)
                MATCH (adv:Advertiser)-[:CREATED_AD]->(ad)
                MATCH (i)-[:SPECIALIZES_IN]->(c:Category)
                WHERE toLower(c.name) IN ['fashion', '패션']
                RETURN i.name as influencer, adv.name as advertiser,
                       ad.product as product, ad.likes as likes,
                       ad.comments as comments
                ORDER BY ad.likes DESC LIMIT 5
            """,
            "natural": "패션 브랜드 광고에서 참여율이 높았던 인플루언서 사례",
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

        # RAG: 자연어 매칭 이력 검색
        print(f"\n[RAG] 자연어 매칭 분석:")
        print(f"  질문: \"{comp['natural']}\"")
        try:
            rag_result = match_index.retrieve(comp["natural"], top_k=3)
            print(f"  결과: {rag_result}")
        except Exception as e:
            print(f"  오류: {e}")

    print(f"\n{'=' * 70}")
    print("  비교 완료")
    print(f"{'=' * 70}")


if __name__ == "__main__":
    main()
