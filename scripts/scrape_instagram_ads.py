"""Instagram 광고 게시글 스크래핑 & DB 저장 스크립트

사용법:
    # DB에 등록된 인플루언서 이름으로 실행
    uv run python scripts/scrape_instagram_ads.py --username 인스타계정명 --influencer-name 김소영

    # 인플루언서 UUID로 실행
    uv run python scripts/scrape_instagram_ads.py --username 인스타계정명 --influencer-id xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx

    # 수집 개수 / 확신도 조정
    uv run python scripts/scrape_instagram_ads.py --username 인스타계정명 --influencer-name 김소영 --max-posts 100 --min-confidence 0.8
"""

import sys
import argparse
import logging
from pathlib import Path
from uuid import UUID

# 프로젝트 루트를 Python 경로에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def parse_args():
    parser = argparse.ArgumentParser(description="Instagram 광고 게시글 스크래핑")

    parser.add_argument(
        "--username", required=True,
        help="Instagram 계정명 (@ 없이). 예: soyoung_beauty"
    )

    # 인플루언서 식별: 이름 또는 UUID 중 하나 필수
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--influencer-name",
        help="DB에 등록된 인플루언서 이름. 예: 김소영"
    )
    group.add_argument(
        "--influencer-id",
        help="DB에 등록된 인플루언서 UUID"
    )

    parser.add_argument(
        "--max-posts", type=int, default=50,
        help="최대 수집 게시글 수 (기본: 50)"
    )
    parser.add_argument(
        "--min-confidence", type=float, default=0.7,
        help="광고 판단 최소 확신도 0.0~1.0 (기본: 0.7)"
    )
    parser.add_argument(
        "--ig-login", default=None,
        help="Instagram 로그인 계정 (선택). 더 많은 게시글 접근 가능"
    )
    parser.add_argument(
        "--ig-password", default=None,
        help="Instagram 로그인 비밀번호 (선택)"
    )

    return parser.parse_args()


def find_influencer(container, args):
    """DB에서 인플루언서를 찾아 반환. 없으면 종료."""
    repo = container.influencer_repository()

    if args.influencer_id:
        influencer = repo.find_by_id(UUID(args.influencer_id))
        if not influencer:
            logger.error(f"인플루언서를 찾을 수 없습니다: ID={args.influencer_id}")
            sys.exit(1)
        return influencer

    # 이름으로 검색
    results = repo.search(args.influencer_name)
    if not results:
        logger.error(f"인플루언서를 찾을 수 없습니다: 이름={args.influencer_name}")
        sys.exit(1)
    if len(results) > 1:
        logger.warning(f"동일 이름 {len(results)}명 발견 → 첫 번째 사용: {results[0].name} ({results[0].id})")

    return results[0]


def print_summary(influencer, ad_posts):
    """수집 결과 요약 출력"""
    print("\n" + "=" * 50)
    print(f"  수집 완료: {influencer.name} (@{influencer.name})")
    print(f"  광고 게시글: {len(ad_posts)}개")
    print("=" * 50)

    if not ad_posts:
        print("  광고 게시글이 발견되지 않았습니다.")
        return

    # 브랜드별 집계
    brand_counts: dict = {}
    for p in ad_posts:
        brand = p.brand or "브랜드 미확인"
        brand_counts[brand] = brand_counts.get(brand, 0) + 1

    print("\n  [브랜드별 광고 수]")
    for brand, count in sorted(brand_counts.items(), key=lambda x: -x[1]):
        print(f"    {brand}: {count}건")

    print("\n  [최근 광고 3건]")
    for p in ad_posts[:3]:
        print(f"    {p.posted_at.strftime('%Y-%m-%d')} | {p.brand or '?'} | {p.caption_preview}")

    print()


def main():
    args = parse_args()

    # 1. 설정 & 컨테이너 초기화
    from config.settings import Settings
    from infrastructure.container import Container
    from adapters.inbound.instagram.scraper import InstagramScraper
    from adapters.inbound.instagram.ad_classifier import AdClassifier
    from adapters.outbound.persistence.neo4j.ad_post_repository import AdPostRepository

    settings = Settings()
    container = Container(settings)

    # 2. DB에서 인플루언서 조회
    logger.info(f"인플루언서 조회 중...")
    influencer = find_influencer(container, args)
    logger.info(f"대상 인플루언서: {influencer.name} (ID: {influencer.id})")

    # 3. 스크래퍼 실행
    logger.info(f"Instagram 피드 수집 시작: @{args.username} (최대 {args.max_posts}개)")
    scraper = InstagramScraper(
        login_username=args.ig_login,
        login_password=args.ig_password,
    )
    raw_posts = scraper.fetch_posts(args.username, max_posts=args.max_posts)
    logger.info(f"수집된 게시글: {len(raw_posts)}개")

    if not raw_posts:
        logger.warning("수집된 게시글이 없습니다. 계정명을 확인해주세요.")
        sys.exit(0)

    # 4. AI 광고 분류
    logger.info(f"광고 분류 시작 (확신도 기준: {args.min_confidence})")
    classifier = AdClassifier.from_settings(settings)
    ad_posts = classifier.classify_bulk(
        raw_posts,
        influencer_id=influencer.id,
        min_confidence=args.min_confidence,
    )

    if not ad_posts:
        logger.info("광고 게시글이 발견되지 않았습니다.")
        print_summary(influencer, ad_posts)
        sys.exit(0)

    # 5. Neo4j 저장
    logger.info(f"Neo4j 저장 중: {len(ad_posts)}개 광고 게시글")
    ad_repo = AdPostRepository(container.neo4j_database)
    saved = ad_repo.save_bulk(ad_posts)
    logger.info(f"저장 완료: {len(saved)}개")

    # 6. 결과 요약 출력
    print_summary(influencer, saved)


if __name__ == "__main__":
    main()
