"""
과거 광고 데이터(CSV)를 Neo4j로 임포트하는 스크립트

CSV 컬럼:
- 인플루언서: category, influencer_name, instagram_handle, profile_url, follower_count
- 광고주: advertiser, industry
- 광고: product, product_category, concept_keywords, post_date, post_url, likes, comments, views

사용법:
1. CSV 파일 준비 (Notion 내보내기 또는 data_collection_helper.py로 생성)
2. data/collected_ads_history.csv 위치에 저장
3. uv run python scripts/import_collected_ad_data.py          # 임포트 + description 자동 생성
4. uv run python scripts/import_collected_ad_data.py --no-enrich  # 임포트만 (빠름)
"""

import argparse
import csv
import sys
import time
import uuid
from pathlib import Path

# 프로젝트 루트를 path에 추가
sys.path.insert(0, str(Path(__file__).parent.parent))

from infrastructure.container import Container


def load_csv_data(csv_path: str) -> list[dict]:
    """CSV 파일 로드"""
    data = []
    with open(csv_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            # 빈 행 스킵
            if row.get('instagram_handle', '').strip():
                data.append(row)
    print(f"CSV에서 {len(data)}개 레코드 로드됨")
    return data


def normalize_category(category: str) -> str:
    """카테고리 이름 정규화 (seed 데이터와 동일한 한국어 표기로 통일)"""
    category_map = {
        '뷰티': '뷰티',
        '패션': '패션',
        '피트니스': '피트니스',
        '푸드': '푸드',
        '테크/가전': '테크',
        '테크': '테크',
        '가전': '테크',
        '육아': '라이프스타일',
        '교육': '교육',
        '여행': '여행',
        '게임': '게임',
        '음악': '음악',
        '라이프스타일': '라이프스타일',
    }
    return category_map.get(category.strip(), '라이프스타일')


def parse_follower_count(value: str) -> int:
    """팔로워 수 파싱"""
    if not value or value == '확실하지 않음':
        return 0
    try:
        return int(str(value).replace(',', '').strip())
    except ValueError:
        return 0


def parse_engagement(value: str) -> int:
    """좋아요/댓글/조회수 파싱"""
    if not value or value == '확실하지 않음':
        return 0
    try:
        return int(str(value).replace(',', '').strip())
    except ValueError:
        return 0


def parse_date(date_str: str) -> str:
    """날짜 문자열 파싱 (예: '2026년 1월 18일' -> '2026-01-18')"""
    if not date_str or date_str == '확실하지 않음':
        return None
    try:
        # "2026년 1월 18일" 형식
        date_str = date_str.strip()
        parts = date_str.replace('년', '-').replace('월', '-').replace('일', '').split('-')
        if len(parts) >= 3:
            year = parts[0].strip()
            month = parts[1].strip().zfill(2)
            day = parts[2].strip().zfill(2)
            return f"{year}-{month}-{day}"
    except:
        pass
    return None


def run_query(neo4j_db, query: str, params: dict = None):
    """Neo4j 쿼리 실행 헬퍼"""
    return neo4j_db.execute_write(query, params or {})


def calc_engagement_rate(data: list[dict]) -> dict[str, float]:
    """인플루언서별 평균 engagement_rate 사전 계산 (소수 형식, 예: 0.045 = 4.5%)

    공식: avg((likes + comments) / follower_count) per influencer
    """
    from collections import defaultdict
    posts = defaultdict(list)  # handle -> [(likes+comments, followers), ...]

    for row in data:
        handle = row.get('instagram_handle', '').strip()
        if not handle:
            continue
        followers = parse_follower_count(row.get('follower_count', '0'))
        likes = parse_engagement(row.get('likes', '0'))
        comments = parse_engagement(row.get('comments', '0'))
        if followers > 0:
            posts[handle].append((likes + comments) / followers)

    result = {}
    for handle, rates in posts.items():
        result[handle] = round(sum(rates) / len(rates), 4) if rates else 0.035
    return result


def enrich_descriptions(neo4j_db, handles: list[str]) -> None:
    """임포트된 인플루언서들의 description을 DDGS 웹 검색으로 자동 생성"""
    from adapters.outbound.agent.tools.profile_generator import generate_profile_from_web

    print(f"\n{'='*50}")
    print(f"=== Description 자동 생성 ({len(handles)}명) ===")
    print(f"{'='*50}")
    print("(인플루언서당 약 15~30초 소요)")

    success, fail = 0, 0
    for handle in handles:
        # 이름 조회
        result = neo4j_db.execute_query(
            "MATCH (i:Influencer {instagram_handle: $handle}) RETURN i.name AS name, i.id AS id",
            {"handle": handle},
        )
        if not result:
            continue
        name = result[0].get("name") or handle
        influencer_id = result[0].get("id") or ""

        profile = generate_profile_from_web(name, instagram_username=handle)
        description = profile.get("description")
        categories = profile.get("categories", [])
        confidence = profile.get("confidence", "low")

        if description:
            # description 업데이트
            if influencer_id:
                neo4j_db.execute_write(
                    "MATCH (i:Influencer {id: $id}) SET i.description = $desc, i.updated_at = datetime()",
                    {"id": influencer_id, "desc": description},
                )
                key = {"id": influencer_id}
                match = "MATCH (i:Influencer {id: $id})"
            else:
                neo4j_db.execute_write(
                    "MATCH (i:Influencer {instagram_handle: $handle}) SET i.description = $desc, i.updated_at = datetime()",
                    {"handle": handle, "desc": description},
                )
                key = {"handle": handle}
                match = "MATCH (i:Influencer {instagram_handle: $handle})"

            # 새로운 카테고리 관계 추가
            for cat in categories:
                neo4j_db.execute_write(
                    f"{match} MERGE (c:Category {{name: $cat}}) MERGE (i)-[:SPECIALIZES_IN]->(c)",
                    {**key, "cat": cat},
                )

            success += 1
            print(f"  ✓ {name} ({confidence}): {description[:60]}...")
        else:
            fail += 1
            print(f"  ✗ {name}: 검색 결과 없음")

        time.sleep(1.0)  # LLM 과부하 방지

    print(f"\nDescription 생성 완료: 성공 {success}명 / 실패 {fail}명")


def import_collected_ad_data(csv_path: str, enrich: bool = True):
    """과거 광고 데이터 CSV에서 전체 데이터 임포트"""

    container = Container.get_instance()
    neo4j_repo = container.neo4j_repository()
    neo4j_db = neo4j_repo.db  # 직접 database 접근

    # CSV 데이터 로드
    data = load_csv_data(csv_path)

    # 1패스: 인플루언서별 engagement_rate 사전 계산
    engagement_rates = calc_engagement_rate(data)
    print(f"engagement_rate 계산 완료: {len(engagement_rates)}명")

    # 통계
    stats = {
        'influencers': 0,
        'advertisers': 0,
        'advertisements': 0,
        'relationships': 0
    }

    # 중복 방지용 세트
    processed_influencers = set()
    processed_advertisers = set()
    skipped_influencers = set()  # 팔로워 0으로 건너뛴 인플루언서 (광고 생성도 건너뜀)

    print("\n=== 데이터 임포트 시작 ===\n")

    for row in data:
        try:
            # 1. 인플루언서 데이터 추출
            instagram_handle = row.get('instagram_handle', '').strip()
            if not instagram_handle:
                continue

            influencer_name = row.get('influencer_name', '').strip()
            if not influencer_name or influencer_name == '확실하지 않음':
                influencer_name = instagram_handle.replace('@', '')

            category = row.get('category', '').strip()
            normalized_category = normalize_category(category) if category else 'Lifestyle'

            profile_url = row.get('profile_url', '').strip()
            follower_count = parse_follower_count(row.get('follower_count', '0'))

            # 플랫폼 추출 (seed 데이터와 동일한 소문자 표기로 통일)
            platform = 'youtube' if 'youtube' in profile_url.lower() else 'instagram'

            # 2. 광고주 데이터 추출
            advertiser_name = row.get('advertiser', '').strip()
            industry = row.get('industry', '').strip()

            # 3. 광고 데이터 추출
            product = row.get('product', '').strip()
            product_category = row.get('product_category', '').strip()
            concept_keywords = row.get('concept_keywords', '').strip()
            post_date = parse_date(row.get('post_date', ''))
            post_url = row.get('post_url', '').strip()
            post_format = row.get('format', 'feed').strip()
            likes = parse_engagement(row.get('likes', '0'))
            comments = parse_engagement(row.get('comments', '0'))
            views = parse_engagement(row.get('views', '0'))

            # === Neo4j에 데이터 생성 ===

            # 팔로워 0 검사 — 첫 등장 시에만 프롬프트
            if instagram_handle not in processed_influencers and instagram_handle not in skipped_influencers:
                if follower_count == 0:
                    print(f"\n⚠️  [{instagram_handle}] {influencer_name} 의 팔로워 수가 없습니다.")
                    raw = input("   팔로워 수를 입력하세요 (0 입력 시 건너뜀): ").strip()
                    try:
                        follower_count = int(raw)
                    except ValueError:
                        follower_count = 0
                    if follower_count == 0:
                        print(f"   → {instagram_handle} 건너뜀")
                        skipped_influencers.add(instagram_handle)
                        continue

            # 건너뛴 인플루언서의 이후 행(광고 등)도 스킵
            if instagram_handle in skipped_influencers:
                continue

            # 인플루언서 노드 생성 (중복 방지)
            if instagram_handle not in processed_influencers:
                eng_rate = engagement_rates.get(instagram_handle, 0.035)
                # handle 기반 결정론적 UUID — 재임포트 시 동일 노드로 MERGE됨
                influencer_id = str(uuid.uuid5(uuid.NAMESPACE_URL, instagram_handle))
                influencer_query = """
                MERGE (i:Influencer {instagram_handle: $instagram_handle})
                ON CREATE SET
                    i.id = $id,
                    i.name = $name,
                    i.platform = $platform,
                    i.profile_url = $profile_url,
                    i.follower_count = $follower_count,
                    i.engagement_rate = $engagement_rate,
                    i.categories = [$category],
                    i.average_views = $average_views,
                    i.is_active = true,
                    i.created_at = datetime()
                ON MATCH SET
                    i.follower_count = CASE WHEN $follower_count > 0 THEN $follower_count ELSE i.follower_count END,
                    i.engagement_rate = $engagement_rate,
                    i.is_active = true,
                    i.updated_at = datetime()
                SET i:Real,
                    i.data_source = 'collected_ad_history'
                RETURN i
                """
                run_query(neo4j_db, influencer_query, {
                    'id': influencer_id,
                    'instagram_handle': instagram_handle,
                    'name': influencer_name,
                    'platform': platform,
                    'profile_url': profile_url,
                    'follower_count': follower_count,
                    'engagement_rate': eng_rate,
                    'category': normalized_category,
                    'average_views': views if views > 0 else int(follower_count * 0.1)
                })

                # 카테고리 관계
                run_query(neo4j_db, """
                    MATCH (i:Influencer {instagram_handle: $handle})
                    MERGE (c:Category {name: $category})
                    MERGE (i)-[:SPECIALIZES_IN]->(c)
                """, {'handle': instagram_handle, 'category': normalized_category})

                # 플랫폼 관계 (seed와 동일하게 관계에 follower_count 저장)
                run_query(neo4j_db, """
                    MATCH (i:Influencer {instagram_handle: $handle})
                    MERGE (p:Platform {name: $platform})
                    MERGE (i)-[r:ACTIVE_ON]->(p)
                    SET r.follower_count = $follower_count
                """, {'handle': instagram_handle, 'platform': platform, 'follower_count': follower_count})

                processed_influencers.add(instagram_handle)
                stats['influencers'] += 1
                print(f"  [+] Influencer: {instagram_handle} ({influencer_name})")

            # 광고주 노드 생성
            if advertiser_name and advertiser_name not in processed_advertisers:
                advertiser_query = """
                MERGE (a:Advertiser {name: $name})
                ON CREATE SET
                    a.id = $id,
                    a.industry = $industry,
                    a.created_at = datetime(),
                    a.data_source = 'collected_ad_history'
                RETURN a
                """
                run_query(neo4j_db, advertiser_query, {
                    'id': str(uuid.uuid4()),
                    'name': advertiser_name,
                    'industry': industry if industry and industry != '확실하지 않음' else ''
                })
                processed_advertisers.add(advertiser_name)
                stats['advertisers'] += 1
                print(f"  [+] Advertiser: {advertiser_name} ({industry})")

            # 광고 캠페인 노드 생성 (post_url을 고유 키로 사용)
            if post_url and advertiser_name:
                ad_query = """
                MERGE (ad:Advertisement {post_url: $post_url})
                ON CREATE SET
                    ad.id = $id,
                    ad.product = $product,
                    ad.product_category = $product_category,
                    ad.concept_keywords = $concept_keywords,
                    ad.post_date = $post_date,
                    ad.format = $format,
                    ad.likes = $likes,
                    ad.comments = $comments,
                    ad.views = $views,
                    ad.created_at = datetime()
                RETURN ad
                """
                run_query(neo4j_db, ad_query, {
                    'id': str(uuid.uuid4()),
                    'post_url': post_url,
                    'product': product if product != '확실하지 않음' else '',
                    'product_category': product_category if product_category != '확실하지 않음' else '',
                    'concept_keywords': concept_keywords if concept_keywords != '확실하지 않음' else '',
                    'post_date': post_date,
                    'format': post_format,
                    'likes': likes,
                    'comments': comments,
                    'views': views
                })
                stats['advertisements'] += 1

                # 관계 생성: 광고주 -[CREATED_AD]-> 광고
                run_query(neo4j_db, """
                    MATCH (a:Advertiser {name: $advertiser})
                    MATCH (ad:Advertisement {post_url: $post_url})
                    MERGE (a)-[:CREATED_AD]->(ad)
                """, {'advertiser': advertiser_name, 'post_url': post_url})

                # 관계 생성: 인플루언서 -[PROMOTED]-> 광고
                run_query(neo4j_db, """
                    MATCH (i:Influencer {instagram_handle: $handle})
                    MATCH (ad:Advertisement {post_url: $post_url})
                    MERGE (i)-[:PROMOTED]->(ad)
                """, {
                    'handle': instagram_handle,
                    'post_url': post_url
                })

                # 관계 생성: 광고 -[TARGETS_CATEGORY]-> 카테고리
                if product_category and product_category != '확실하지 않음':
                    run_query(neo4j_db, """
                        MATCH (ad:Advertisement {post_url: $post_url})
                        MERGE (c:Category {name: $category})
                        MERGE (ad)-[:TARGETS_CATEGORY]->(c)
                    """, {'post_url': post_url, 'category': normalized_category})

                stats['relationships'] += 3
                product_display = product[:30] if product else 'Unknown'
                print(f"      -> Ad: {product_display} (by {advertiser_name})")

        except Exception as e:
            print(f"  [!] Error: {row.get('instagram_handle', 'unknown')} - {e}")

    # 최종 통계 출력
    print(f"\n{'='*50}")
    print(f"=== Import Complete ===")
    print(f"{'='*50}")
    print(f"Influencers: {stats['influencers']}")
    print(f"Advertisers: {stats['advertisers']}")
    print(f"Advertisements: {stats['advertisements']}")
    print(f"Relationships: {stats['relationships']}")

    # Neo4j 최종 통계
    print(f"\n=== Neo4j Total Stats ===")
    for label in ['Influencer', 'Advertiser', 'Advertisement', 'Category', 'Platform']:
        result = neo4j_db.execute_query(f"MATCH (n:{label}) RETURN count(n) as cnt")
        if result:
            print(f"{label}: {result[0]['cnt']}")

    # Description 자동 생성 (신규 임포트된 인플루언서만)
    if enrich and processed_influencers:
        new_handles = list(processed_influencers)
        enrich_descriptions(neo4j_db, new_handles)


def main():
    parser = argparse.ArgumentParser(description="과거 광고 데이터(CSV) -> Neo4j 임포트")
    parser.add_argument(
        "--no-enrich",
        action="store_true",
        help="description 자동 생성 건너뜀 (임포트만 빠르게)",
    )
    parser.add_argument(
        "--csv",
        type=str,
        default=None,
        help="CSV 파일 경로 (기본: data/collected_ads_history.csv)",
    )
    args = parser.parse_args()

    csv_path = Path(args.csv) if args.csv else (
        Path(__file__).parent.parent / "data" / "collected_ads_history.csv"
    )

    if not csv_path.exists():
        print(f"CSV file not found: {csv_path}")
        return

    print("=== 과거 광고 데이터(CSV) -> Neo4j Import ===")
    print(f"File: {csv_path}")
    if args.no_enrich:
        print("Description 자동 생성: 건너뜀 (--no-enrich)\n")
    else:
        print("Description 자동 생성: 활성화 (건너뛰려면 --no-enrich)\n")

    import_collected_ad_data(str(csv_path), enrich=not args.no_enrich)


if __name__ == "__main__":
    main()
