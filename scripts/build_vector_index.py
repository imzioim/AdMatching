"""인플루언서 데이터를 LlamaIndex 벡터 인덱스로 빌드하는 스크립트

사용법:
    uv run python scripts/build_vector_index.py
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from infrastructure.container import Container


def main():
    container = Container.get_instance()

    # 0. is_active 없는 Influencer 노드 마이그레이션 (기존 임포트 데이터 호환)
    neo4j_db = container.neo4j_database
    migrated = neo4j_db.execute_write(
        "MATCH (i:Influencer) WHERE i.is_active IS NULL SET i.is_active = true RETURN count(i) as cnt",
        {},
    )
    if migrated:
        cnt = migrated[0].get("cnt", 0) if isinstance(migrated[0], dict) else 0
        if cnt:
            print(f"is_active 마이그레이션: {cnt}개 노드 업데이트")

    # 1. Neo4j에서 인플루언서 전체 로드
    repo = container.influencer_repository()
    influencers = repo.find_all(limit=1000)

    if not influencers:
        print("인플루언서 데이터가 없습니다. 먼저 seed_bulk_data.py를 실행하세요.")
        print("  uv run python scripts/seed_bulk_data.py")
        return

    print(f"인플루언서 {len(influencers)}명 로드 완료")

    # description 없는 인플루언서 제외 (임베딩 품질 보장)
    influencers = [i for i in influencers if i.description]
    print(f"description 있는 인플루언서 {len(influencers)}명만 인덱싱")

    # 2. 벡터 인덱스 빌드
    vector_index = container.influencer_vector_index()
    vector_index.reset()  # 기존 인덱스 초기화

    print("벡터 인덱스 빌드 중... (임베딩 생성)")
    vector_index.build_index(influencers)
    print("벡터 인덱스 빌드 완료! (Neo4j Vector Index에 저장됨)")

    # 3. 테스트 검색
    print("\n--- 테스트 검색 ---")

    test_queries = [
        "친환경 화장품 캠페인에 적합한 자연주의 뷰티 인플루언서",
        "MZ세대 타겟 테크 가젯 리뷰어",
        "건강한 라이프스타일 운동 콘텐츠 크리에이터",
        # 추가 테스트 쿼리
        "건강한 집밥 레시피와 식재료 리뷰 전문 푸드 크리에이터",           # 음식
        "코딩 입문자 타겟 프로그래밍 온라인 교육 플랫폼 홍보",             # 교육/테크
        "20대 여성을 위한 스킨케어 루틴과 데일리 코디 추천 크리에이터",    # 뷰티+패션 모호
        "국내외 맛집 탐방과 여행 브이로그를 함께 하는 크리에이터",         # 여행+음식 모호
    ]

    for query in test_queries:
        print(f"\n검색: \"{query}\"")

        print("[벡터 검색]")
        result = vector_index.retrieve(query, top_k=3)
        print(result)

        # print("[하이브리드 + LLM 재순위]")
        # result_rerank = vector_index.retrieve_with_rerank(query, top_k=3, candidate_k=10)
        # print(result_rerank)


if __name__ == "__main__":
    main()
