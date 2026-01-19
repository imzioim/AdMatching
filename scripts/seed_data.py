#!/usr/bin/env python3
"""
샘플 데이터 생성 스크립트

실행 방법:
    python scripts/seed_data.py
"""
import sys
from pathlib import Path

# 프로젝트 루트를 Python 경로에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from infrastructure.container import Container
from application.dto.influencer_dto import CreateInfluencerDTO
from application.dto.advertiser_dto import CreateAdvertiserDTO
from application.dto.campaign_dto import CreateCampaignDTO


def seed_influencers(container: Container) -> None:
    """샘플 인플루언서 데이터 생성"""
    service = container.influencer_service()

    influencers_data = [
        CreateInfluencerDTO(
            name="김뷰티",
            email="beauty_kim@example.com",
            categories=["뷰티", "화장품", "스킨케어"],
            platforms={"instagram": 150000, "youtube": 80000},
            base_price=500000,
            engagement_rate=0.045,
            description="뷰티 전문 인플루언서. 화장품 리뷰와 메이크업 튜토리얼 전문.",
        ),
        CreateInfluencerDTO(
            name="이패션",
            email="fashion_lee@example.com",
            categories=["패션", "라이프스타일"],
            platforms={"instagram": 200000, "tiktok": 50000},
            base_price=700000,
            engagement_rate=0.038,
            description="패션 인플루언서. 데일리룩과 하이엔드 패션 콘텐츠.",
        ),
        CreateInfluencerDTO(
            name="박테크",
            email="tech_park@example.com",
            categories=["테크", "IT", "가전"],
            platforms={"youtube": 300000, "blog": 50000},
            base_price=1000000,
            engagement_rate=0.052,
            description="IT/테크 전문 리뷰어. 신제품 언박싱과 상세 리뷰.",
        ),
        CreateInfluencerDTO(
            name="최푸드",
            email="food_choi@example.com",
            categories=["푸드", "맛집", "요리"],
            platforms={"instagram": 80000, "youtube": 120000, "tiktok": 60000},
            base_price=400000,
            engagement_rate=0.062,
            description="푸드 크리에이터. 맛집 리뷰와 간단 레시피 콘텐츠.",
        ),
        CreateInfluencerDTO(
            name="정여행",
            email="travel_jung@example.com",
            categories=["여행", "라이프스타일"],
            platforms={"instagram": 250000, "youtube": 150000},
            base_price=800000,
            engagement_rate=0.041,
            description="여행 인플루언서. 국내외 여행지 소개와 여행 팁.",
        ),
    ]

    for dto in influencers_data:
        try:
            created = service.create_influencer(dto)
            print(f"✅ 인플루언서 생성: {created.name}")
        except Exception as e:
            print(f"❌ 인플루언서 생성 실패 ({dto.name}): {e}")


def seed_advertisers(container: Container) -> None:
    """샘플 광고주 데이터 생성"""
    service = container.advertiser_service()

    advertisers_data = [
        CreateAdvertiserDTO(
            company_name="뷰티코스메틱",
            contact_name="홍길동",
            email="contact@beautycos.com",
            industry="화장품",
            total_budget=50000000,
            website="https://beautycos.com",
            description="프리미엄 스킨케어 브랜드",
        ),
        CreateAdvertiserDTO(
            company_name="테크월드",
            contact_name="김철수",
            email="marketing@techworld.com",
            industry="IT/가전",
            total_budget=100000000,
            website="https://techworld.com",
            description="최신 전자제품 전문 기업",
        ),
        CreateAdvertiserDTO(
            company_name="패션하우스",
            contact_name="이영희",
            email="pr@fashionhouse.com",
            industry="패션",
            total_budget=30000000,
            website="https://fashionhouse.com",
            description="트렌디 패션 브랜드",
        ),
    ]

    for dto in advertisers_data:
        try:
            created = service.create_advertiser(dto)
            print(f"✅ 광고주 생성: {created.company_name}")
        except Exception as e:
            print(f"❌ 광고주 생성 실패 ({dto.company_name}): {e}")


def seed_campaigns(container: Container) -> None:
    """샘플 캠페인 데이터 생성"""
    advertiser_service = container.advertiser_service()
    campaign_service = container.campaign_service()

    advertisers = advertiser_service.get_all_advertisers()
    if not advertisers:
        print("❌ 광고주가 없습니다. 먼저 광고주를 생성하세요.")
        return

    # 첫 번째 광고주 (뷰티코스메틱)의 캠페인
    beauty_advertiser = next(
        (a for a in advertisers if a.company_name == "뷰티코스메틱"), None
    )
    if beauty_advertiser:
        try:
            campaign_dto = CreateCampaignDTO(
                advertiser_id=beauty_advertiser.id,
                name="신제품 스킨케어 런칭 캠페인",
                description="신제품 세럼 출시에 맞춘 인플루언서 마케팅 캠페인. 제품 리뷰 및 사용 후기 콘텐츠 제작.",
                target_categories=["뷰티", "스킨케어", "화장품"],
                target_platforms=["instagram", "youtube"],
                budget_per_influencer=600000,
                total_budget=5000000,
                min_followers=50000,
                max_followers=300000,
                min_engagement_rate=0.03,
                max_influencers=8,
            )
            created = campaign_service.create_campaign(campaign_dto)
            print(f"✅ 캠페인 생성: {created.name}")
        except Exception as e:
            print(f"❌ 캠페인 생성 실패: {e}")

    # 두 번째 광고주 (테크월드)의 캠페인
    tech_advertiser = next(
        (a for a in advertisers if a.company_name == "테크월드"), None
    )
    if tech_advertiser:
        try:
            campaign_dto = CreateCampaignDTO(
                advertiser_id=tech_advertiser.id,
                name="신형 스마트폰 리뷰 캠페인",
                description="최신 스마트폰 출시에 맞춘 상세 리뷰 및 언박싱 콘텐츠 캠페인.",
                target_categories=["테크", "IT", "가전"],
                target_platforms=["youtube", "blog"],
                budget_per_influencer=1200000,
                total_budget=10000000,
                min_followers=100000,
                max_followers=500000,
                min_engagement_rate=0.04,
                max_influencers=5,
            )
            created = campaign_service.create_campaign(campaign_dto)
            print(f"✅ 캠페인 생성: {created.name}")
        except Exception as e:
            print(f"❌ 캠페인 생성 실패: {e}")


def main():
    """메인 함수"""
    print("🌱 샘플 데이터 생성 시작...")
    print("-" * 50)

    container = Container.get_instance()

    print("\n📌 인플루언서 데이터 생성")
    seed_influencers(container)

    print("\n📌 광고주 데이터 생성")
    seed_advertisers(container)

    print("\n📌 캠페인 데이터 생성")
    seed_campaigns(container)

    print("\n" + "-" * 50)
    print("✅ 샘플 데이터 생성 완료!")


if __name__ == "__main__":
    main()
