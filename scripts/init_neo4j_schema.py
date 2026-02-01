"""Neo4j 스키마 초기화 스크립트"""
import sys
from pathlib import Path

# 프로젝트 루트를 path에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from infrastructure.container import Container


def init_schema():
    """Neo4j 스키마 및 인덱스 생성"""
    container = Container.get_instance()
    db = container.neo4j_database

    # 연결 확인
    if not db.verify_connectivity():
        print("Neo4j 연결 실패!")
        return False

    print("Neo4j 스키마 초기화 시작...\n")

    # 1. Constraints (유니크 제약조건)
    constraints = [
        ("Influencer", "CREATE CONSTRAINT influencer_id IF NOT EXISTS FOR (i:Influencer) REQUIRE i.id IS UNIQUE"),
        ("Advertiser", "CREATE CONSTRAINT advertiser_id IF NOT EXISTS FOR (a:Advertiser) REQUIRE a.id IS UNIQUE"),
        ("Advertisement", "CREATE CONSTRAINT advertisement_id IF NOT EXISTS FOR (ad:Advertisement) REQUIRE ad.id IS UNIQUE"),
        ("Category", "CREATE CONSTRAINT category_name IF NOT EXISTS FOR (c:Category) REQUIRE c.name IS UNIQUE"),
        ("Platform", "CREATE CONSTRAINT platform_name IF NOT EXISTS FOR (p:Platform) REQUIRE p.name IS UNIQUE"),
    ]

    print("=== 제약조건 생성 ===")
    for name, constraint in constraints:
        try:
            db.execute_query(constraint)
            print(f"  [OK] {name}")
        except Exception as e:
            print(f"  [SKIP] {name}: {e}")

    # 2. Indexes (검색 성능 향상)
    indexes = [
        ("influencer_name", "CREATE INDEX influencer_name IF NOT EXISTS FOR (i:Influencer) ON (i.name)"),
        ("influencer_active", "CREATE INDEX influencer_active IF NOT EXISTS FOR (i:Influencer) ON (i.is_active)"),
        ("advertiser_name", "CREATE INDEX advertiser_name IF NOT EXISTS FOR (a:Advertiser) ON (a.name)"),
        ("advertisement_status", "CREATE INDEX advertisement_status IF NOT EXISTS FOR (ad:Advertisement) ON (ad.status)"),
    ]

    print("\n=== 인덱스 생성 ===")
    for name, index in indexes:
        try:
            db.execute_query(index)
            print(f"  [OK] {name}")
        except Exception as e:
            print(f"  [SKIP] {name}: {e}")

    # 3. 기본 카테고리 노드 생성
    categories = ["뷰티", "패션", "테크", "푸드", "여행", "피트니스", "게임", "음악", "교육", "라이프스타일"]

    print("\n=== 카테고리 노드 생성 ===")
    for cat in categories:
        db.execute_write(
            "MERGE (c:Category {name: $name})",
            {"name": cat}
        )
    print(f"  [OK] {len(categories)}개 카테고리 생성")

    # 4. 기본 플랫폼 노드 생성
    platforms = ["instagram", "youtube", "tiktok", "blog", "twitter"]

    print("\n=== 플랫폼 노드 생성 ===")
    for plat in platforms:
        db.execute_write(
            "MERGE (p:Platform {name: $name}) SET p.display_name = $display_name",
            {"name": plat, "display_name": plat.title()}
        )
    print(f"  [OK] {len(platforms)}개 플랫폼 생성")

    print("\n스키마 초기화 완료!")
    return True


if __name__ == "__main__":
    init_schema()
