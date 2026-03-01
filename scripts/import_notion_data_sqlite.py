#!/usr/bin/env python3
"""
Notion CSV 데이터를 SQLite로 임포트하는 스크립트

CSV 컬럼:
- category, influencer_name, instagram_handle, profile_url, follower_count
- advertiser, industry, product, likes, comments, views

사용법:
1. Notion에서 CSV 내보내기
2. data/influencer_ads_collected_notion.csv 위치에 저장
3. uv run python scripts/import_notion_data_sqlite.py 실행
"""

import csv
import sys
from pathlib import Path
from decimal import Decimal
from uuid import uuid4

# 프로젝트 루트를 path에 추가
sys.path.insert(0, str(Path(__file__).parent.parent))

from infrastructure.container import Container
from domain.entities.influencer import Influencer
from domain.value_objects.category import Category
from domain.value_objects.money import Money
from domain.enums.platform_type import PlatformType


def load_csv_data(csv_path: str) -> list[dict]:
    """CSV 파일 로드"""
    data = []
    with open(csv_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            # 빈 행 스킵
            if row.get('instagram_handle', '').strip():
                data.append(row)
    print(f"✅ CSV에서 {len(data)}개 레코드 로드됨\n")
    return data


def normalize_category(category: str) -> str:
    """카테고리 이름 정규화 (영문 소문자)"""
    category_map = {
        '뷰티': 'beauty',
        '패션': 'fashion',
        '피트니스': 'fitness',
        '푸드': 'food',
        '테크/가전': 'tech',
        '테크': 'tech',
        '가전': 'tech',
        '육아': 'lifestyle',
        '교육': 'education',
        '여행': 'travel',
        '게임': 'gaming',
        '음악': 'music',
        '라이프스타일': 'lifestyle',
    }
    return category_map.get(category.strip(), 'lifestyle')


def parse_follower_count(value: str) -> int:
    """팔로워 수 파싱"""
    if not value or value == '확실하지 않음':
        return 50000  # 기본값
    try:
        return int(str(value).replace(',', '').strip())
    except ValueError:
        return 50000


def parse_engagement(value: str) -> int:
    """좋아요/댓글/조회수 파싱"""
    if not value or value == '확실하지 않음':
        return 0
    try:
        return int(str(value).replace(',', '').strip())
    except ValueError:
        return 0


def calculate_engagement_rate(likes: int, comments: int, follower_count: int) -> float:
    """참여율 계산"""
    if follower_count == 0:
        return 0.03  # 기본값 3%

    total_engagement = likes + (comments * 10)  # 댓글 가중치 10배
    rate = total_engagement / follower_count

    # 0.5% ~ 15% 범위로 제한
    return max(0.005, min(0.15, rate))


def estimate_base_price(follower_count: int) -> Decimal:
    """팔로워 수 기반 예상 단가 계산"""
    # 팔로워당 단가
    if follower_count < 10000:
        price_per_follower = 30
    elif follower_count < 50000:
        price_per_follower = 20
    elif follower_count < 100000:
        price_per_follower = 15
    elif follower_count < 500000:
        price_per_follower = 10
    else:
        price_per_follower = 5

    base = follower_count * price_per_follower
    # 50만 ~ 1000만 범위로 제한
    return Decimal(max(500000, min(10000000, base)))


def create_influencer_from_row(row: dict) -> Influencer:
    """CSV 행에서 Influencer 엔티티 생성"""

    # 기본 정보
    instagram_handle = row.get('instagram_handle', '').strip()
    influencer_name = row.get('influencer_name', '').strip()

    if not influencer_name or influencer_name == '확실하지 않음':
        influencer_name = instagram_handle.replace('@', '')

    # 카테고리
    category = row.get('category', '').strip()
    normalized_category = normalize_category(category) if category else 'lifestyle'

    # 팔로워 수
    follower_count = parse_follower_count(row.get('follower_count', '0'))

    # 참여율 계산
    likes = parse_engagement(row.get('likes', '0'))
    comments = parse_engagement(row.get('comments', '0'))
    engagement_rate = calculate_engagement_rate(likes, comments, follower_count)

    # 단가 추정
    base_price = estimate_base_price(follower_count)

    # 이메일 생성 (가짜)
    email = f"{instagram_handle.replace('@', '')}@instagram.com"

    # Profile URL
    profile_url = row.get('profile_url', '').strip()

    # Description 생성
    advertiser = row.get('advertiser', '').strip()
    product = row.get('product', '').strip()
    description_parts = []

    if profile_url:
        description_parts.append(f"Instagram: {profile_url}")
    if advertiser and advertiser != '확실하지 않음':
        description_parts.append(f"최근 광고주: {advertiser}")
    if product and product != '확실하지 않음':
        description_parts.append(f"광고 제품: {product}")

    description = " | ".join(description_parts) if description_parts else None

    # Influencer 엔티티 생성
    return Influencer(
        id=uuid4(),
        name=influencer_name,
        email=email,
        categories=Category.from_list([normalized_category]),
        platforms={PlatformType.INSTAGRAM: follower_count},
        base_price=Money(amount=base_price, currency="KRW"),
        description=description,
        engagement_rate=engagement_rate,
        is_active=True,
    )


def import_data_to_sqlite(csv_path: str):
    """CSV 데이터를 SQLite로 임포트"""

    # Container 초기화
    container = Container.get_instance()
    repo = container.influencer_repository()

    # CSV 로드
    data = load_csv_data(csv_path)

    # 통계
    stats = {
        'total': len(data),
        'success': 0,
        'skipped': 0,
        'errors': 0,
    }

    # 중복 방지
    processed_handles = set()

    print("=" * 80)
    print("📥 SQLite로 데이터 임포트 시작")
    print("=" * 80)
    print()

    for i, row in enumerate(data, 1):
        try:
            instagram_handle = row.get('instagram_handle', '').strip()

            if not instagram_handle:
                stats['skipped'] += 1
                continue

            # 중복 체크
            if instagram_handle in processed_handles:
                print(f"  [{i}/{stats['total']}] ⏭️  중복 스킵: {instagram_handle}")
                stats['skipped'] += 1
                continue

            # Influencer 엔티티 생성
            influencer = create_influencer_from_row(row)

            # DB에 저장
            repo.save(influencer)

            processed_handles.add(instagram_handle)
            stats['success'] += 1

            follower_count = parse_follower_count(row.get('follower_count', '0'))
            category = normalize_category(row.get('category', ''))

            print(f"  [{i}/{stats['total']}] ✅ {influencer.name}")
            print(f"           {instagram_handle} | {category} | {follower_count:,}명")

        except Exception as e:
            stats['errors'] += 1
            handle = row.get('instagram_handle', 'unknown')
            print(f"  [{i}/{stats['total']}] ❌ 오류: {handle} - {e}")

    # 최종 통계
    print()
    print("=" * 80)
    print("📊 임포트 완료")
    print("=" * 80)
    print(f"전체: {stats['total']}개")
    print(f"✅ 성공: {stats['success']}개")
    print(f"⏭️  중복 스킵: {stats['skipped']}개")
    print(f"❌ 오류: {stats['errors']}개")
    print()

    # DB 전체 통계
    total_count = repo.count()
    print(f"💾 DB 전체 인플루언서: {total_count}명")

    # 카테고리별 통계
    print(f"\n📂 카테고리별 분포:")
    categories = ['beauty', 'fashion', 'fitness', 'food', 'tech', 'lifestyle', 'education', 'travel']
    for cat in categories:
        influencers = repo.find_by_categories([cat])
        if influencers:
            print(f"  - {cat.capitalize()}: {len(influencers)}명")


def main():
    """메인 함수"""
    csv_path = Path(__file__).parent.parent / "data" / "influencer_ads_collected_notion.csv"

    if not csv_path.exists():
        print(f"❌ CSV 파일을 찾을 수 없습니다: {csv_path}")
        return

    print("=" * 80)
    print("🚀 Notion CSV → SQLite Import")
    print("=" * 80)
    print(f"📁 File: {csv_path}")
    print()

    import_data_to_sqlite(str(csv_path))

    print()
    print("✅ 모든 작업 완료!")


if __name__ == "__main__":
    main()
