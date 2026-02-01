"""광고주 및 광고 캠페인 샘플 데이터 시딩"""
import sys
from pathlib import Path
from datetime import date, timedelta

# 프로젝트 루트를 path에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from domain.entities.advertiser import Advertiser
from domain.entities.advertisement import Advertisement, AdStatus
from infrastructure.container import Container

# 광고주 샘플 데이터
ADVERTISER_DATA = [
    {
        "name": "삼성전자",
        "industry": "전자제품",
        "company_size": "대기업",
        "contact_email": "marketing@samsung.com",
        "total_budget": 500000000,
        "description": "글로벌 전자제품 기업. 스마트폰, 가전제품 등.",
    },
    {
        "name": "아모레퍼시픽",
        "industry": "화장품",
        "company_size": "대기업",
        "contact_email": "ads@amorepacific.com",
        "total_budget": 200000000,
        "description": "K-뷰티 대표 기업. 설화수, 라네즈 등.",
    },
    {
        "name": "배달의민족",
        "industry": "IT/플랫폼",
        "company_size": "대기업",
        "contact_email": "marketing@baemin.com",
        "total_budget": 150000000,
        "description": "국내 1위 배달 플랫폼.",
    },
    {
        "name": "무신사",
        "industry": "패션/이커머스",
        "company_size": "중소기업",
        "contact_email": "brand@musinsa.com",
        "total_budget": 80000000,
        "description": "MZ세대 패션 플랫폼.",
    },
    {
        "name": "클래스101",
        "industry": "교육/IT",
        "company_size": "스타트업",
        "contact_email": "partnership@class101.net",
        "total_budget": 30000000,
        "description": "온라인 클래스 플랫폼.",
    },
]

# 광고 캠페인 샘플 데이터 (광고주별)
ADVERTISEMENT_DATA = {
    "삼성전자": [
        {
            "title": "갤럭시 S25 런칭 캠페인",
            "concept": "AI가 바꾸는 일상",
            "item": "갤럭시 S25",
            "target_categories": ["테크", "라이프스타일"],
            "target_platforms": ["youtube", "instagram"],
            "budget": 50000000,
            "target_follower_min": 100000,
            "target_follower_max": 500000,
            "description": "갤럭시 S25의 AI 기능을 소개하는 인플루언서 마케팅 캠페인",
        },
        {
            "title": "비스포크 가전 캠페인",
            "concept": "나만의 주방 인테리어",
            "item": "비스포크 냉장고",
            "target_categories": ["라이프스타일", "푸드"],
            "target_platforms": ["youtube", "blog"],
            "budget": 30000000,
            "target_follower_min": 50000,
            "target_follower_max": 300000,
            "description": "비스포크 가전의 커스터마이징 특징을 알리는 캠페인",
        },
    ],
    "아모레퍼시픽": [
        {
            "title": "설화수 윤조에센스 리뉴얼",
            "concept": "K-뷰티의 정수",
            "item": "윤조에센스 6세대",
            "target_categories": ["뷰티"],
            "target_platforms": ["instagram", "youtube"],
            "budget": 40000000,
            "target_follower_min": 50000,
            "target_follower_max": 300000,
            "description": "윤조에센스 6세대 출시 기념 뷰티 인플루언서 캠페인",
        },
    ],
    "배달의민족": [
        {
            "title": "배민1 런칭 캠페인",
            "concept": "1시간 내 도착",
            "item": "배민1 서비스",
            "target_categories": ["푸드", "라이프스타일"],
            "target_platforms": ["tiktok", "instagram"],
            "budget": 25000000,
            "target_follower_min": 30000,
            "target_follower_max": 200000,
            "description": "배민1 퀵커머스 서비스 홍보 캠페인",
        },
    ],
    "무신사": [
        {
            "title": "무신사 스탠다드 S/S 컬렉션",
            "concept": "데일리 패션의 정석",
            "item": "무신사 스탠다드",
            "target_categories": ["패션"],
            "target_platforms": ["instagram", "tiktok"],
            "budget": 20000000,
            "target_follower_min": 20000,
            "target_follower_max": 150000,
            "description": "무신사 스탠다드 S/S 시즌 패션 인플루언서 협업",
        },
    ],
    "클래스101": [
        {
            "title": "신규 크리에이터 클래스 홍보",
            "concept": "누구나 크리에이터가 될 수 있다",
            "item": "클래스101 구독",
            "target_categories": ["교육", "라이프스타일"],
            "target_platforms": ["youtube", "blog"],
            "budget": 10000000,
            "target_follower_min": 10000,
            "target_follower_max": 100000,
            "description": "클래스101 구독 서비스 홍보 캠페인",
        },
    ],
}


def seed_data():
    """광고주 및 광고 데이터 시딩"""
    container = Container.get_instance()
    neo4j_repo = container.neo4j_repository()

    # 연결 확인
    if not container.neo4j_database.verify_connectivity():
        print("Neo4j 연결 실패!")
        return False

    print("광고주 및 광고 데이터 시딩 시작...\n")

    # 광고주 저장 (id 매핑용)
    advertiser_map = {}

    # 1. 광고주 생성
    print("=== 광고주 생성 ===")
    for data in ADVERTISER_DATA:
        advertiser = Advertiser.create(**data)
        neo4j_repo.create_advertiser_node(advertiser)
        advertiser_map[data["name"]] = advertiser
        print(f"  [OK] {data['name']} ({data['industry']})")

    # 2. 광고 캠페인 생성
    print("\n=== 광고 캠페인 생성 ===")
    ad_count = 0
    for advertiser_name, ads in ADVERTISEMENT_DATA.items():
        advertiser = advertiser_map[advertiser_name]

        for ad_data in ads:
            start_date = date.today()
            end_date = start_date + timedelta(days=30)

            ad = Advertisement.create(
                advertiser_id=advertiser.id,
                start_date=start_date,
                end_date=end_date,
                **ad_data
            )
            ad.status = AdStatus.ACTIVE

            # 광고 노드 생성
            neo4j_repo.create_advertisement_node(ad)

            # 광고 -> 카테고리 관계
            neo4j_repo.connect_ad_to_categories(ad.id, ad_data["target_categories"])

            # 광고 -> 플랫폼 관계
            neo4j_repo.connect_ad_to_platforms(ad.id, ad_data["target_platforms"])

            ad_count += 1
            print(f"  [OK] {advertiser_name} - {ad_data['title']}")

    print(f"\n시딩 완료!")
    print(f"  광고주: {len(ADVERTISER_DATA)}개")
    print(f"  광고: {ad_count}개")
    return True


if __name__ == "__main__":
    seed_data()
