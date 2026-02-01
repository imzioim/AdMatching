"""기존 SQLite 인플루언서 데이터를 Neo4j로 마이그레이션"""
import sys
from pathlib import Path

# 프로젝트 루트를 path에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from infrastructure.container import Container


def migrate_influencers():
    """인플루언서 데이터 마이그레이션"""
    container = Container.get_instance()
    sqlite_repo = container.influencer_repository()
    neo4j_repo = container.neo4j_repository()

    # 연결 확인
    if not container.neo4j_database.verify_connectivity():
        print("Neo4j 연결 실패!")
        return False

    print("인플루언서 마이그레이션 시작...\n")

    # SQLite에서 모든 인플루언서 조회
    influencers = sqlite_repo.find_all(limit=1000)
    print(f"마이그레이션 대상: {len(influencers)}명\n")

    if not influencers:
        print("마이그레이션할 인플루언서가 없습니다.")
        print("먼저 'uv run python scripts/seed_bulk_data.py'를 실행해주세요.")
        return False

    success = 0
    failed = 0

    for inf in influencers:
        try:
            # 1. 인플루언서 노드 생성
            neo4j_repo.create_influencer_node(inf)

            # 2. 카테고리 관계 연결
            neo4j_repo.connect_influencer_to_categories(
                inf.id, inf.category_names
            )

            # 3. 플랫폼 관계 연결
            neo4j_repo.connect_influencer_to_platforms(
                inf.id, inf.platform_dict
            )

            success += 1
            print(f"  [OK] {inf.name} (카테고리: {inf.category_names}, 플랫폼: {list(inf.platform_dict.keys())})")
        except Exception as e:
            failed += 1
            print(f"  [FAIL] {inf.name}: {e}")

    print(f"\n마이그레이션 완료!")
    print(f"  성공: {success}명")
    print(f"  실패: {failed}명")
    return True


if __name__ == "__main__":
    migrate_influencers()
