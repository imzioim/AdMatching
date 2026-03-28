"""과거 광고 데이터(CSV)를 직접 벡터 인덱스로 빌드하는 스크립트

Neo4j를 거치지 않고 CSV에서 바로 벡터 인덱스를 생성합니다.

사용법:
    uv run python scripts/build_collected_ad_index.py
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from infrastructure.container import Container


def main():
    container = Container.get_instance()

    # 1. 기존 인덱스 초기화 후 재빌드 (데이터 중복 방지)
    print("과거 광고 데이터 벡터 인덱스 생성 중...")
    collected_ad_index = container.collected_ad_index()
    collected_ad_index.reset()
    collected_ad_index.build_index()

    # 2. 테스트 검색
    print("\n--- 테스트 검색 ---")

    test_queries = [
        "뷰티 화장품 광고에 참여한 인플루언서",
        "피트니스 단백질 쉐이크 캠페인 성과",
        "테크 가전 리뷰 광고 사례",
    ]

    for query in test_queries:
        print(f"\n검색: \"{query}\"")
        result = collected_ad_index.retrieve(query, top_k=3)
        print(result)


if __name__ == "__main__":
    main()
