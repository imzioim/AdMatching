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

    # 1. SQLite에서 인플루언서 전체 로드
    repo = container.influencer_repository()
    influencers = repo.find_all(limit=1000)

    if not influencers:
        print("인플루언서 데이터가 없습니다. 먼저 seed_bulk_data.py를 실행하세요.")
        print("  uv run python scripts/seed_bulk_data.py")
        return

    print(f"인플루언서 {len(influencers)}명 로드 완료")

    # 2. 벡터 인덱스 빌드
    vector_index = container.influencer_vector_index()
    vector_index.reset()  # 기존 인덱스 초기화

    print("벡터 인덱스 빌드 중... (임베딩 생성)")
    vector_index.build_index(influencers)
    print("벡터 인덱스 빌드 완료! (ChromaDB에 저장됨: ./chroma_db/)")

    # 3. 테스트 검색
    print("\n--- 테스트 검색 ---")

    test_queries = [
        "친환경 화장품 캠페인에 적합한 자연주의 뷰티 인플루언서",
        "MZ세대 타겟 테크 가젯 리뷰어",
        "건강한 라이프스타일 운동 콘텐츠 크리에이터",
    ]

    for query in test_queries:
        print(f"\n검색: \"{query}\"")
        result = vector_index.retrieve(query, top_k=3)
        print(result)


if __name__ == "__main__":
    main()
