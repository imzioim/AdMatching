"""댓글 셀렉터 디버깅 스크립트

사용법:
    uv run python scripts/debug_comments.py
"""
import sys
import json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

SESSION_DIR = Path(__file__).parent.parent / ".instagram_sessions"
TEST_URL = "https://www.instagram.com/p/DJ_7GInybSg/"

from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)

    # 쿠키 로드
    context = browser.new_context(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        viewport={"width": 1280, "height": 800},
        locale="ko-KR",
    )
    chrome_cookies_path = SESSION_DIR / "chrome_cookies.json"
    if chrome_cookies_path.exists():
        with open(chrome_cookies_path, encoding="utf-8") as f:
            raw = json.load(f)
        cookies = []
        for c in raw:
            cookie = {
                "name": c["name"],
                "value": c["value"],
                "domain": c.get("domain", ".instagram.com"),
                "path": c.get("path", "/"),
                "httpOnly": c.get("httpOnly", False),
                "secure": c.get("secure", False),
            }
            if "expirationDate" in c:
                cookie["expires"] = int(c["expirationDate"])
            cookies.append(cookie)
        context.add_cookies(cookies)
        print(f"쿠키 {len(cookies)}개 주입 완료")

    page = context.new_page()
    page.goto(TEST_URL, wait_until="domcontentloaded", timeout=30_000)
    page.wait_for_timeout(5000)  # 댓글 로딩 대기

    print(f"\n현재 URL: {page.url}")

    print("\n=== 셀렉터 테스트 ===")
    selectors = [
        'article ul li span[dir="auto"]',
        'span[dir="auto"]',
        'ul li span[dir="auto"]',
        'div[role="dialog"] span[dir="auto"]',
        'div[role="dialog"] ul li span',
        'div[role="presentation"] span[dir="auto"]',
        'li div span[dir="auto"]',
        'article span[dir="auto"]',
        'div._a9zs',
        'div._a9zr span',
        'div[data-testid="comment"]',
        'div[role="dialog"]',
    ]

    for sel in selectors:
        count = page.locator(sel).count()
        if count > 0:
            print(f"  {sel!r:55s} → {count}개 ★")
        else:
            print(f"  {sel!r:55s} → {count}개")

    # 20자 이상 텍스트가 있는 span[dir=auto] 확인 (댓글 후보)
    print("\n=== 20자 이상 span[dir=auto] 텍스트 (댓글 후보) ===")
    spans = page.locator('span[dir="auto"]').all()
    found = 0
    for span in spans:
        try:
            text = span.inner_text().strip()
            if len(text) >= 20:
                print(f"  {text[:100]!r}")
                found += 1
                if found >= 10:
                    break
        except:
            pass
    if found == 0:
        print("  (없음)")

    print("\n브라우저 창을 닫으면 종료됩니다.")
    input("엔터 키를 누르면 종료...")
    browser.close()
