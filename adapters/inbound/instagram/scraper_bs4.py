"""Instagram 게시글 스크래퍼 (Playwright + BeautifulSoup 기반)

Instagram은 JavaScript SPA라 requests 단독 사용 불가.
Playwright로 브라우저를 실행해 JS 렌더링 후 BeautifulSoup으로 파싱합니다.

사전 설치:
    uv pip install playwright beautifulsoup4
    uv run playwright install chromium

사용법:
    # 비로그인 (공개 계정만 가능)
    scraper = InstagramScraperBS4()
    posts = scraper.fetch_posts("target_username", max_posts=20)

    # 로그인 (비공개 계정 또는 더 안정적인 수집)
    scraper = InstagramScraperBS4(login_username="id", login_password="pw")
    posts = scraper.fetch_posts("target_username", max_posts=50)
"""

import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)

SESSION_DIR = Path(__file__).parent.parent.parent.parent / ".instagram_sessions"


@dataclass
class RawPost:
    """스크래핑한 게시글 원본 데이터 (AI 분류 전 단계)"""

    shortcode: str          # 게시글 고유 코드 (URL의 /p/{shortcode}/)
    post_url: str           # 게시글 전체 URL
    caption: str            # 게시글 본문
    hashtags: List[str]     # 해시태그 리스트 (예: ["#광고", "#뷰티"])
    posted_at: datetime     # 게시글 작성 시각
    likes: int              # 좋아요 수
    username: str           # 계정명


class InstagramScraperBS4:
    """Playwright + BeautifulSoup을 사용해 Instagram 게시글을 수집하는 스크래퍼"""

    def __init__(
        self,
        request_delay: float = 2.0,
        login_username: Optional[str] = None,
        login_password: Optional[str] = None,
        headless: bool = True,          # False로 설정하면 브라우저 창이 보임 (디버깅용)
    ):
        self.request_delay = request_delay
        self._login_username = login_username
        self._login_password = login_password
        self._headless = headless

    def _session_file(self) -> Optional[Path]:
        if not self._login_username:
            return None
        return SESSION_DIR / f"{self._login_username}_playwright.json"

    # ------------------------------------------------------------------
    # 공개 API
    # ------------------------------------------------------------------

    def fetch_posts(self, username: str, max_posts: int = 50) -> List[RawPost]:
        """특정 계정의 게시글을 최신순으로 수집

        Args:
            username:  Instagram 계정명 (@ 없이)
            max_posts: 최대 수집 게시글 수 (기본 50개)

        Returns:
            RawPost 리스트 (최신순)
        """
        try:
            from playwright.sync_api import sync_playwright
            from bs4 import BeautifulSoup
        except ImportError as e:
            raise ImportError(
                f"필수 패키지가 없습니다: {e}\n"
                "설치 명령:\n"
                "  uv pip install playwright beautifulsoup4\n"
                "  uv run playwright install chromium"
            )

        raw_posts: List[RawPost] = []

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self._headless)
            context = self._build_context(browser)
            page = context.new_page()

            try:
                if self._login_username:
                    self._ensure_login(page)

                post_urls = self._collect_post_urls(page, username, max_posts)
                logger.info(f"게시글 URL 수집 완료: {len(post_urls)}개")

                for i, url in enumerate(post_urls):
                    try:
                        html = self._fetch_page(page, url)
                        soup = BeautifulSoup(html, "html.parser")
                        post = self._parse_post(soup, url, username)
                        if post:
                            raw_posts.append(post)
                    except Exception as e:
                        logger.warning(f"게시글 파싱 실패 (건너뜀): {url} - {e}")

                    if i < len(post_urls) - 1:
                        time.sleep(self.request_delay)

            finally:
                self._save_session(context)
                browser.close()

        logger.info(f"수집 완료: @{username} → {len(raw_posts)}개 게시글")
        return raw_posts

    # ------------------------------------------------------------------
    # 내부 메서드 - 브라우저 / 세션
    # ------------------------------------------------------------------

    def _build_context(self, browser):
        """브라우저 컨텍스트 생성. 저장된 세션이 있으면 로드."""
        session_file = self._session_file()
        storage_state = str(session_file) if (session_file and session_file.exists()) else None

        context = browser.new_context(
            storage_state=storage_state,
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
            locale="ko-KR",
        )
        if storage_state:
            logger.info(f"세션 파일로 로그인: {session_file}")
        return context

    def _save_session(self, context) -> None:
        """현재 세션을 파일로 저장 (다음 실행 시 재사용)"""
        session_file = self._session_file()
        if session_file is None:
            return
        try:
            SESSION_DIR.mkdir(exist_ok=True)
            context.storage_state(path=str(session_file))
            logger.info(f"세션 저장 완료: {session_file}")
        except Exception as e:
            logger.warning(f"세션 저장 실패: {e}")

    def _ensure_login(self, page) -> None:
        """로그인 상태 확인. 로그아웃 상태면 자격증명으로 로그인."""
        page.goto("https://www.instagram.com/", wait_until="networkidle", timeout=30_000)

        # 이미 로그인된 경우
        if (
            page.locator('[aria-label="홈"]').count() > 0
            or page.locator('[href="/direct/inbox/"]').count() > 0
        ):
            logger.info("이미 로그인 상태 (세션 유효)")
            return

        if not self._login_password:
            logger.warning("로그인 필요하지만 비밀번호 없음. 비로그인으로 진행합니다.")
            return

        logger.info(f"Instagram 로그인 시도: {self._login_username}")
        try:
            page.fill('input[name="username"]', self._login_username)
            page.fill('input[name="password"]', self._login_password)
            page.click('button[type="submit"]')
            page.wait_for_url("https://www.instagram.com/", timeout=15_000)
            logger.info("로그인 성공")
        except Exception as e:
            logger.warning(f"로그인 실패, 비로그인으로 계속: {e}")

    # ------------------------------------------------------------------
    # 내부 메서드 - 스크래핑
    # ------------------------------------------------------------------

    def _fetch_page(self, page, url: str) -> str:
        """URL 로드 후 HTML 반환"""
        page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        page.wait_for_timeout(1500)  # JS 렌더링 대기
        return page.content()

    def _collect_post_urls(self, page, username: str, max_posts: int) -> List[str]:
        """프로필 페이지에서 게시글 URL 목록 수집 (스크롤로 추가 로드)"""
        profile_url = f"https://www.instagram.com/{username}/"
        page.goto(profile_url, wait_until="domcontentloaded", timeout=30_000)
        page.wait_for_timeout(2000)

        urls: List[str] = []
        seen: set = set()
        scroll_attempts = 0
        max_scrolls = max_posts // 12 + 3  # 한 화면에 약 12개

        while len(urls) < max_posts and scroll_attempts < max_scrolls:
            links = page.locator('a[href*="/p/"]').all()
            for link in links:
                href = link.get_attribute("href")
                if href and "/p/" in href and href not in seen:
                    seen.add(href)
                    full_url = (
                        f"https://www.instagram.com{href}"
                        if href.startswith("/")
                        else href
                    )
                    urls.append(full_url)
                    if len(urls) >= max_posts:
                        break

            if len(urls) >= max_posts:
                break

            # 스크롤 다운으로 추가 게시글 로드
            page.keyboard.press("End")
            page.wait_for_timeout(int(self.request_delay * 1000))
            scroll_attempts += 1

        return urls[:max_posts]

    def _parse_post(self, soup, url: str, username: str) -> Optional[RawPost]:
        """BeautifulSoup으로 게시글 페이지 파싱

        우선순위:
          1. <script type="application/ld+json"> — 가장 안정적
          2. 페이지 내 인라인 JSON                — fallback
          3. <meta> 태그                           — 최후 수단 (좋아요 수 없음)
        """
        post = self._parse_from_json_ld(soup, url, username)
        if post:
            return post

        post = self._parse_from_inline_json(soup, url, username)
        if post:
            return post

        return self._parse_from_meta(soup, url, username)

    def _parse_from_json_ld(self, soup, url: str, username: str) -> Optional[RawPost]:
        """<script type="application/ld+json"> 태그에서 파싱"""
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or "")
                if isinstance(data, list):
                    data = data[0]

                caption = data.get("caption") or data.get("description") or ""
                hashtags = re.findall(r"#\w+", caption)
                date_str = data.get("uploadDate") or data.get("datePublished") or ""
                posted_at = _parse_datetime(date_str)

                interaction = data.get("interactionStatistic")
                if isinstance(interaction, list):
                    likes = _safe_int(interaction[0].get("userInteractionCount", 0))
                elif isinstance(interaction, dict):
                    likes = _safe_int(interaction.get("userInteractionCount", 0))
                else:
                    likes = 0

                return RawPost(
                    shortcode=_extract_shortcode(url),
                    post_url=url,
                    caption=caption,
                    hashtags=hashtags,
                    posted_at=posted_at,
                    likes=likes,
                    username=username,
                )
            except Exception:
                continue
        return None

    def _parse_from_inline_json(self, soup, url: str, username: str) -> Optional[RawPost]:
        """페이지 내 <script> 인라인 JSON에서 파싱"""
        for script in soup.find_all("script"):
            text = script.string or ""
            if "shortcode_media" not in text and "edge_media_to_caption" not in text:
                continue
            try:
                cap_match = re.search(r'"text":"(.*?)"', text)
                caption = cap_match.group(1).replace("\\n", "\n") if cap_match else ""

                ts_match = re.search(r'"taken_at_timestamp":(\d+)', text)
                posted_at = (
                    datetime.fromtimestamp(int(ts_match.group(1)), tz=timezone.utc)
                    if ts_match
                    else datetime.now(tz=timezone.utc)
                )

                likes_match = re.search(r'"edge_media_preview_like":\{"count":(\d+)', text)
                likes = int(likes_match.group(1)) if likes_match else 0

                return RawPost(
                    shortcode=_extract_shortcode(url),
                    post_url=url,
                    caption=caption,
                    hashtags=re.findall(r"#\w+", caption),
                    posted_at=posted_at,
                    likes=likes,
                    username=username,
                )
            except Exception:
                continue
        return None

    def _parse_from_meta(self, soup, url: str, username: str) -> Optional[RawPost]:
        """<meta> 태그에서 최소 정보 파싱 (좋아요 수 없음)"""
        try:
            desc_tag = soup.find("meta", property="og:description")
            caption = desc_tag["content"] if desc_tag and desc_tag.get("content") else ""
            return RawPost(
                shortcode=_extract_shortcode(url),
                post_url=url,
                caption=caption,
                hashtags=re.findall(r"#\w+", caption),
                posted_at=datetime.now(tz=timezone.utc),
                likes=0,
                username=username,
            )
        except Exception:
            return None


# ------------------------------------------------------------------
# 유틸 함수
# ------------------------------------------------------------------

def _extract_shortcode(url: str) -> str:
    """URL에서 shortcode 추출. 예: .../p/ABC123/ → ABC123"""
    match = re.search(r"/p/([A-Za-z0-9_-]+)/?", url)
    return match.group(1) if match else url


def _parse_datetime(date_str: str) -> datetime:
    """ISO 8601 문자열을 datetime으로 변환"""
    if not date_str:
        return datetime.now(tz=timezone.utc)
    try:
        return datetime.fromisoformat(date_str.replace("Z", "+00:00"))
    except Exception:
        return datetime.now(tz=timezone.utc)


def _safe_int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0
