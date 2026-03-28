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
            # Cypher: 임의 threshold(0.5%)로 계산 → 기준이 주관적
            # RAG: "폭발적"이라는 상대적 패턴을 의미적으로 이해
            "question": "팔로워 대비 댓글 반응이 폭발적이었던 광고 사례는?",
            "cypher": """
                MATCH (i:Influencer)-[:PROMOTED]->(ad:Advertisement)
                WHERE ad.comments IS NOT NULL AND i.follower_count > 0
                WITH i, ad,
                     toFloat(ad.comments) / i.follower_count * 100 AS ratio
                WHERE ratio > 0.5
                RETURN i.name AS influencer, i.follower_count AS followers,
                       ad.product AS product, ad.comments AS comments,
                       round(ratio * 100) / 100 AS comment_ratio_pct
                ORDER BY ratio DESC LIMIT 5
            """,
            "natural": "팔로워 대비 댓글 반응이 폭발적이었던 광고 사례",
        },
        {
            # Cypher: engagement_rate > 0.05 임의 threshold → 기준이 주관적
            # RAG: "참여율이 높다"는 맥락 + 실제 성과 패턴을 의미적으로 이해
            "question": "참여율이 높은 인플루언서의 광고 캠페인 사례는?",
            "cypher": """
                MATCH (i:Influencer)-[:PROMOTED]->(ad:Advertisement)
                WHERE i.engagement_rate IS NOT NULL AND i.engagement_rate > 0.05
                RETURN i.name AS influencer,
                       i.engagement_rate AS engagement_rate,
                       ad.product AS product,
                       ad.likes AS likes, ad.comments AS comments
                ORDER BY i.engagement_rate DESC LIMIT 5
            """,
            "natural": "참여율이 높은 인플루언서의 광고 캠페인 사례",
        },
        {
            # Cypher: 팔로워 20만 이하 + 좋아요 5000 이상으로 임의 분류
            # RAG: "소규모인데 바이럴"이라는 맥락을 통합적으로 이해
            "question": "구독자 규모가 작아도 높은 바이럴 효과를 낸 광고 사례는?",
            "cypher": """
                MATCH (i:Influencer)-[:PROMOTED]->(ad:Advertisement)
                WHERE i.follower_count < 200000 AND ad.likes > 5000
                WITH i, ad,
                     toFloat(ad.likes) / i.follower_count * 100 AS like_ratio
                RETURN i.name AS influencer, i.follower_count AS followers,
                       ad.product AS product, ad.likes AS likes,
                       round(like_ratio * 100) / 100 AS like_ratio_pct
                ORDER BY like_ratio DESC LIMIT 5
            """,
            "natural": "구독자 규모가 작아도 높은 바이럴 효과를 낸 광고 사례",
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
