"""인플루언서 description 자동 보완 스크립트

description이 없거나 비어있는 인플루언서 노드를 찾아
DuckDuckGo 웹 검색 + LLM으로 description을 자동 생성하고 Neo4j에 업데이트합니다.

사용법:
    # 모든 description 없는 노드 보완
    uv run python scripts/enrich_descriptions.py

    # 특정 인플루언서만
    uv run python scripts/enrich_descriptions.py --name 아이유

    # 스크래핑 결과가 있다면 함께 활용
    uv run python scripts/enrich_descriptions.py --from-posts
"""

import sys
import argparse
import time
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from infrastructure.container import Container
from adapters.outbound.agent.tools.profile_generator import (
    generate_profile_from_web,
    generate_profile_from_posts,
)


def fetch_influencers_without_description(neo4j_db) -> list[dict]:
    """description이 없거나 비어있는 인플루언서 목록 조회"""
    results = neo4j_db.execute_query("""
        MATCH (i:Influencer)
        WHERE i.description IS NULL OR trim(i.description) = ''
        RETURN i.id AS id,
               i.name AS name,
               i.instagram_handle AS instagram_handle,
               i.data_source AS data_source
        ORDER BY i.name
    """, {})
    return results


def update_description(neo4j_db, influencer_id: str, instagram_handle: str,
                       description: str, categories: list[str]):
    """Neo4j 노드에 description과 카테고리 관계 업데이트"""
    if influencer_id:
        # id 기반 (seed 데이터, Neo4jInfluencerRepository 방식)
        neo4j_db.execute_write("""
            MATCH (i:Influencer {id: $id})
            SET i.description = $description,
                i.updated_at = datetime()
        """, {"id": influencer_id, "description": description})
        key_params = {"id": influencer_id}
        match_clause = "MATCH (i:Influencer {id: $id})"
    else:
        # instagram_handle 기반 (notion import 방식)
        neo4j_db.execute_write("""
            MATCH (i:Influencer {instagram_handle: $handle})
            SET i.description = $description,
                i.updated_at = datetime()
        """, {"handle": instagram_handle, "description": description})
        key_params = {"handle": instagram_handle}
        match_clause = "MATCH (i:Influencer {instagram_handle: $handle})"

    # 카테고리 관계 추가 (기존 카테고리 유지하면서 신규 추가)
    for cat in categories:
        neo4j_db.execute_write(f"""
            {match_clause}
            MERGE (c:Category {{name: $cat}})
            MERGE (i)-[:SPECIALIZES_IN]->(c)
        """, {**key_params, "cat": cat})


_CLEAR = object()  # 설명 삭제를 나타내는 sentinel


def _clear_description(neo4j_db, influencer_id: str, instagram_handle: str):
    """Neo4j 노드에서 description을 null로 초기화"""
    if influencer_id:
        neo4j_db.execute_write("""
            MATCH (i:Influencer {id: $id})
            REMOVE i.description
            SET i.updated_at = datetime()
        """, {"id": influencer_id})
    else:
        neo4j_db.execute_write("""
            MATCH (i:Influencer {instagram_handle: $handle})
            REMOVE i.description
            SET i.updated_at = datetime()
        """, {"handle": instagram_handle})


def pick_description(name: str, old_desc: str, new_desc: str):
    """기존/신규 description을 출력하고 사용자가 선택하게 함.

    Returns:
        str        → 선택된 description (저장)
        _CLEAR     → 기존 설명 삭제 (null로 초기화)
        None       → 아무 것도 하지 않음 (기존 유지)
    """
    wrap = lambda s: textwrap.fill(s, width=70, initial_indent="      ", subsequent_indent="      ")
    print(f"\n  {'─' * 10} {name} {'─' * 10}")
    print(f"  [1] 신규:")
    print(wrap(new_desc))
    print(f"  [2] 기존 유지 (변경 없음)")
    print(wrap(old_desc))
    print(f"  [s] 기존 설명 삭제 (null로 초기화)")
    while True:
        choice = input("  선택 [1/2/s, 기본=1]: ").strip().lower()
        if choice in ("", "1"):
            return new_desc
        if choice == "2":
            return None       # 아무 것도 안 함
        if choice == "s":
            return _CLEAR     # 삭제
        print("  1, 2, s 중 하나를 입력하세요.")


def enrich_single(neo4j_db, name: str, instagram_handle: str,
                  influencer_id: str, posts: list = None,
                  existing_description: str = None,
                  hint: str = None) -> bool:
    """인플루언서 1명의 description 생성 및 저장

    existing_description이 있으면 신규 생성 후 사용자에게 선택권을 줍니다.
    hint가 있으면 웹 검색 쿼리에 포함해 동명이인 오염을 방지합니다.
    """

    # 게시물 있으면 먼저 시도
    if posts:
        result = generate_profile_from_posts(posts)
        if result.get("description") and result.get("confidence") != "low":
            new_desc = result["description"]
            if existing_description:
                new_desc = pick_description(name, existing_description, new_desc)
                if new_desc is None:
                    print(f"  [건너뜀] {name}")
                    return False
            print(f"  [포스트 기반] {name}: {new_desc[:60]}...")
            update_description(neo4j_db, influencer_id, instagram_handle,
                               new_desc, result.get("categories", []))
            return True

    # 웹 검색 기반 생성
    result = generate_profile_from_web(name, instagram_handle, hint=hint)
    if result.get("description"):
        new_desc = result["description"]
        if existing_description:
            chosen = pick_description(name, existing_description, new_desc)
            if chosen is None:
                print(f"  [유지] {name}: 기존 설명 변경 없음")
                return False
            if chosen is _CLEAR:
                _clear_description(neo4j_db, influencer_id, instagram_handle)
                print(f"  [삭제] {name}: description null로 초기화")
                return False
            new_desc = chosen
        else:
            print(f"  [웹 검색] {name} ({result['confidence']}): {new_desc[:60]}...")
        update_description(neo4j_db, influencer_id, instagram_handle,
                           new_desc, result.get("categories", []))
        return True
    else:
        print(f"  [실패] {name}: 검색 결과 부족 (confidence={result.get('confidence')})")
        return False


def main():
    parser = argparse.ArgumentParser(description="인플루언서 description 자동 보완")
    parser.add_argument("--name", type=str, help="특정 인플루언서 이름만 처리")
    parser.add_argument("--all", action="store_true", help="description 있어도 모두 재생성")
    parser.add_argument(
        "--source",
        type=str,
        choices=["notion", "seed", "all"],
        default="all",
        help="처리할 데이터 소스 (기본: all)",
    )
    parser.add_argument(
        "--hint",
        type=str,
        default=None,
        help="동명이인 구별용 검색 키워드 (예: '솔로지옥 5'). --name과 함께 사용",
    )
    args = parser.parse_args()

    container = Container.get_instance()
    neo4j_db = container.neo4j_database

    # 대상 목록 조회
    if args.all:
        targets = neo4j_db.execute_query("""
            MATCH (i:Influencer)
            RETURN i.id AS id, i.name AS name,
                   i.instagram_handle AS instagram_handle,
                   i.data_source AS data_source,
                   i.description AS description
            ORDER BY i.name
        """, {})
    else:
        targets = fetch_influencers_without_description(neo4j_db)

    # 소스 필터
    if args.source != "all":
        targets = [t for t in targets if t.get("data_source") == args.source]

    if args.name:
        targets = [t for t in targets if args.name in (t.get("name") or "")]

    if not targets:
        print("보완이 필요한 인플루언서가 없습니다.")
        return

    print(f"\n총 {len(targets)}명의 description 생성 시작...\n")

    success, fail = 0, 0
    for t in targets:
        name = t.get("name") or t.get("instagram_handle") or "unknown"
        instagram_handle = t.get("instagram_handle") or ""
        influencer_id = t.get("id") or ""
        existing_desc = (t.get("description") or "").strip() or None  # 빈 문자열은 None으로

        ok = enrich_single(
            neo4j_db, name, instagram_handle, influencer_id,
            existing_description=existing_desc,
            hint=args.hint,
        )
        if ok:
            success += 1
        else:
            fail += 1

        # LLM 과부하 방지 딜레이
        time.sleep(1.0)

    print(f"\n완료: 성공 {success}명 / 실패 {fail}명")

    # 벡터 인덱스 재빌드 여부 확인
    if success > 0:
        print("\n벡터 인덱스를 재빌드하시겠습니까? (description이 바뀌었으므로 권장)")
        answer = input("재빌드 [y/n]: ").strip().lower()
        if answer == "y":
            print("벡터 인덱스 재빌드 중...")
            repo = container.influencer_repository()
            influencers = repo.find_all()
            influencers = [i for i in influencers if i.description]
            index = container.influencer_vector_index()
            index.reset()
            index.build_index(influencers)
            print(f"완료! ({len(influencers)}명 인덱싱)")


if __name__ == "__main__":
    main()
