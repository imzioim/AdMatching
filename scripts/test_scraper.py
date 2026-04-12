"""스크래퍼 빠른 테스트 스크립트"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from adapters.inbound.instagram.scraper import InstagramScraper

scraper = InstagramScraper()  # 비로그인 - IP 차단 여부 확인용
posts = scraper.fetch_posts("__haeppy", max_posts=5)

print(f"\n=== 수집 결과: {len(posts)}개 ===")
for i, p in enumerate(posts, 1):
    print(f"\n[{i}] {p.posted_at.strftime('%Y-%m-%d')}")
    print(f"  URL: {p.post_url}")
    print(f"  해시태그: {p.hashtags}")
    print(f"  캡션: {p.caption[:100]}...")
